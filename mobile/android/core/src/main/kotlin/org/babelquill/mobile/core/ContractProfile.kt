package org.babelquill.mobile.core

import java.util.Locale
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.intOrNull
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject

private object SharedProfile {
    val data = Json.parseToJsonElement(
        checkNotNull(SharedProfile::class.java.getResourceAsStream("/m03-v1.json"))
            .bufferedReader(Charsets.UTF_8).use { it.readText() },
    ).jsonObject.also { require(it.integer("profile_version") == 1) { "Unsupported M03 profile version" } }
}

internal val contractProfile: JsonObject get() = SharedProfile.data

internal fun JsonObject.string(key: String): String {
    val value = this[key]
    require(value is JsonPrimitive && value.isString) { "$key must be a string" }
    return value.content
}

internal fun JsonObject.integer(key: String): Int {
    val value = this[key] as? JsonPrimitive
    require(value != null && !value.isString) { "$key must be an integer" }
    return requireNotNull(value.intOrNull) { "$key must be an integer" }
}

internal fun JsonObject.obj(key: String): JsonObject =
    requireNotNull(this[key] as? JsonObject) { "$key must be an object" }

internal fun JsonObject.array(key: String): JsonArray =
    requireNotNull(this[key] as? JsonArray) { "$key must be an array" }

// Python and Java give named groups different syntax; the rest of this pattern is shared.
private val langtag by lazy { Regex(contractProfile.string("language_tag_regex").replace("(?P<", "(?<")) }
private val privateUse by lazy { Regex(contractProfile.string("private_use_regex")) }
private val grandfathered by lazy { contractProfile.array("grandfathered").map { (it as JsonPrimitive).content }.toSet() }

internal fun canonicalLanguageTag(value: String): String {
    require(value.all { it.code < 128 }) { "Invalid BCP 47 tag: $value" }
    var tag = value.lowercase(Locale.ROOT)
    if (tag in grandfathered || privateUse.matches(tag)) return tag
    val match = requireNotNull(langtag.matchEntire(tag)) { "Invalid BCP 47 tag: $value" }
    val variants = match.groups["variants"]!!.value.split('-').drop(1)
    val extensions = match.groups["extensions"]!!.value.split('-').filter { it.length == 1 }
    require(variants.size == variants.toSet().size && extensions.size == extensions.toSet().size) {
        "Duplicate BCP 47 subtag: $value"
    }
    match.groups["script"]?.let { tag = tag.replaceRange(it.range, it.value.replaceFirstChar(Char::uppercaseChar)) }
    match.groups["region"]?.let { tag = tag.replaceRange(it.range, it.value.uppercase(Locale.ROOT)) }
    return tag
}

internal fun sourceTextProfile(tag: String): JsonObject {
    val canonical = canonicalLanguageTag(tag)
    val profiles = contractProfile.obj("source_profiles")
    val candidate = profiles[canonical.substringBefore('-')] as? JsonObject
    val script = langtag.matchEntire(canonical.lowercase(Locale.ROOT))?.groups?.get("script")?.value
    if (candidate != null && (script == null || candidate.string("script").equals(script, ignoreCase = true))) {
        return candidate
    }
    return contractProfile.obj("generic_text")
}

// Python re treats only LF as a line ending for dots and anchors, independently of \s.
internal fun sourceTextPattern(pattern: String): Regex {
    val unicodeSpace = pattern.replace("\\s", "[\\x09-\\x0d\\x1c-\\x20\\x85\\p{Z}]")
    val lineMode = RegexOption.UNIX_LINES
    return if (unicodeSpace.startsWith("(?i)")) {
        Regex(unicodeSpace.removePrefix("(?i)"), setOf(lineMode, RegexOption.IGNORE_CASE))
    } else Regex(unicodeSpace, lineMode)
}

private fun promptLanguage(tag: String): String {
    val folded = tag.lowercase(Locale.ROOT)
    val match = requireNotNull(langtag.matchEntire(folded)) { "Unsupported Hy-MT3 language: $tag" }
    val parts = folded.split('-')
    var base = parts.first()
    val second = parts.getOrNull(1)
    if (second != null && second.length == 3 && second.all { it in 'a'..'z' }) {
        base = if (base == "zh" && second in setOf("cmn", "yue")) second else ""
    }
    base = when (base) { "cmn" -> "zh"; "tl" -> "fil"; else -> base }
    val script = match.groups["script"]?.value
    val defaults = contractProfile.obj("script_defaults")
    val scripts = contractProfile.obj("profile_scripts")
    val key = if (base in defaults) {
        val default = if (base == "zh" && match.groups["region"]?.value in setOf("tw", "hk", "mo")) {
            "Hant"
        } else defaults.string(base)
        "$base-${script?.replaceFirstChar(Char::uppercaseChar) ?: default}"
    } else if (script == null || base !in scripts || script == scripts.string(base)) base else ""
    val name = contractProfile.obj("language_names")[key] as? JsonPrimitive
    return requireNotNull(name) { "Unsupported Hy-MT3 language: $tag" }.content
}

internal fun usesWordSpaces(tag: String): Boolean = JsonPrimitive(tag.substringBefore('-').lowercase(Locale.ROOT)) !in
    contractProfile.array("unspaced_languages")

internal fun promptVersionFor(source: String, target: String): String {
    val profile = contractProfile.obj("generation")
    val pair = listOf(JsonPrimitive(canonicalLanguageTag(source)), JsonPrimitive(canonicalLanguageTag(target)))
    return profile.string(if (pair == profile.array("legacy_pair")) "legacy_prompt_version" else "multilingual_prompt_version")
}

// Substitute trusted template fields once. Inserted source/glossary text is never parsed as a template.
private val placeholder = Regex("\\{([a-z]+)\\}")
private fun render(template: String, fields: Map<String, String>): String =
    placeholder.replace(template) { fields.getValue(it.groupValues[1]) }

internal fun completionPayload(
    model: String, maxTokens: Int, sourceText: String, glossary: Map<String, String>, source: String, target: String,
): JsonObject {
    val sourceName = promptLanguage(canonicalLanguageTag(source))
    val targetName = promptLanguage(canonicalLanguageTag(target))
    require(sourceName != targetName) { "Hy-MT3 requires distinct languages or scripts" }
    val profile = contractProfile.obj("generation")
    val instruction = render(profile.string("translation"), mapOf("source" to sourceName, "target" to targetName))
    val prefix = if (glossary.isEmpty()) "" else {
        val terms = glossary.entries.joinToString("\n") { (term, translation) ->
            render(profile.string("glossary_entry"), mapOf("term" to term, "translation" to translation))
        }
        "${profile.string("glossary_header")}\n$terms\n\n"
    }
    val message = JsonObject(mapOf("role" to JsonPrimitive(profile.string("role")), "content" to JsonPrimitive("$prefix$instruction\n\n$sourceText")))
    return JsonObject(
        mapOf("model" to JsonPrimitive(model), "messages" to JsonArray(listOf(message)), "max_tokens" to JsonPrimitive(maxTokens)) +
            profile.obj("sampling") + ("cache_prompt" to profile.getValue("cache_prompt")),
    )
}
