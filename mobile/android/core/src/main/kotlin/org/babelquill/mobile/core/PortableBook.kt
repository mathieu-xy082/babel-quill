package org.babelquill.mobile.core

import java.security.MessageDigest
import java.text.Normalizer
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive

internal fun sha256(bytes: ByteArray): String =
    MessageDigest.getInstance("SHA-256").digest(bytes).joinToString("") { "%02x".format(it) }

internal fun cleanText(raw: String): String {
    var index = 0
    while (index < raw.length) {
        val cp = raw.codePointAt(index)
        require(cp !in 0..8 && cp !in 11..12 && cp !in 14..31 && cp !in 0xd800..0xdfff && cp !in 0xfffe..0xffff) {
            "Forbidden XML character"
        }
        index += Character.charCount(cp)
    }
    return Normalizer.normalize(raw, Normalizer.Form.NFC)
}

internal fun xmlText(text: String): String = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

private val identifierPattern = Regex("[a-zA-Z][a-zA-Z0-9_-]*")
private val hashPattern = Regex("[a-f0-9]{64}")
private val txtKinds = setOf("paragraph", "dialogue", "chapter", "section", "separator", "verse", "note", "quote")
private val validationStates = setOf("pending", "valid", "warning", "invalid")
private val revisionStages = setOf("faithful", "literary", "verify", "harmonize", "manual")
private val revisionStates = setOf("translated", "revised", "verified", "approved", "failed")

// Match Python str.strip(), including non-breaking spaces and C0 separators.
private fun String.desktopTrim() = trim { it.isWhitespace() || it == '\u0085' }

private fun JsonObject.expect(vararg names: String) {
    require(keys == names.toSet()) { "Unexpected or missing fields: expected ${names.toList()}" }
}

private fun JsonObject.identifier(key: String): String = string(key).also {
    require(identifierPattern.matches(it)) { "Invalid identifier: $key" }
}

private fun JsonObject.hash(key: String): String = string(key).also {
    require(hashPattern.matches(it)) { "Invalid $key" }
}

private fun JsonObject.nonBlank(key: String): String = cleanText(string(key)).desktopTrim().also {
    require(it.isNotEmpty()) { "Blank metadata: $key" }
}

private fun jsonObject(value: Any?): JsonObject = requireNotNull(value as? JsonObject) { "Expected JSON object" }

internal data class PortableMetadata(
    val bookId: String, val sourceTitle: String, val targetTitle: String, val author: String,
    val sourceLanguage: String, val targetLanguage: String,
)

internal data class TxtLocation(val page: Int, val order: Int, val method: String)
internal data class PortableRevision(val stage: String, val status: String, val text: String?)
internal data class PortableUnit(
    val paragraphId: String, val sequenceIndex: Int, val paragraphType: String, val sourceText: String,
    val sourceHash: String, val sourceLocations: List<TxtLocation>, val revisions: List<PortableRevision>,
    val validationStatus: String,
) {
    val translationStatus: String get() = revisions.lastOrNull()?.status ?: "pending"
    val translationText: String? get() = revisions.lastOrNull { it.text != null }?.text
}

internal data class PortableBook(val metadata: PortableMetadata, val sourceId: String, val units: List<PortableUnit>) {
    companion object {
        fun decode(json: String): PortableBook {
            val book = jsonObject(Json.parseToJsonElement(json))
            book.expect("format", "version", "metadata", "source_id", "units")
            require(book.string("format") == contractProfile.string("book_format") &&
                book.integer("version") == contractProfile.integer("book_version")) {
                "Unsupported portable format/version"
            }
            val meta = book.obj("metadata")
            meta.expect("book_id", "source_title", "target_title", "author", "source_language", "target_language")
            val metadata = PortableMetadata(
                meta.identifier("book_id"), meta.nonBlank("source_title"), meta.nonBlank("target_title"), meta.nonBlank("author"),
                canonicalLanguageTag(meta.string("source_language")), canonicalLanguageTag(meta.string("target_language")),
            )
            val counts = mutableMapOf<String, Int>()
            val units = book.array("units").mapIndexed { index, value ->
                decodeUnit(jsonObject(value), metadata.bookId, index, counts)
            }
            require(units.isNotEmpty()) { "Expected at least one unit" }
            return PortableBook(metadata, book.hash("source_id"), units)
        }
    }
}

private fun decodeUnit(unit: JsonObject, bookId: String, index: Int, counts: MutableMap<String, Int>): PortableUnit {
    unit.expect("paragraph_id", "sequence_index", "paragraph_type", "source_text", "source_hash", "source_locations", "translation_revision", "validation_status")
    require(unit.integer("sequence_index") == index) { "Invalid unit order" }
    val kind = unit.string("paragraph_type")
    val text = cleanText(unit.string("source_text"))
    require(kind in txtKinds && text.isNotEmpty() && text == text.desktopTrim()) { "Expected a TXT unit" }
    val hash = unit.hash("source_hash")
    require(sha256(text.toByteArray(Charsets.UTF_8)) == hash) { "Invalid source_hash" }
    val key = sha256("$bookId\u0000$kind\u0000$text".toByteArray(Charsets.UTF_8))
    val occurrence = (counts[key] ?: 0) + 1
    counts[key] = occurrence
    val id = unit.identifier("paragraph_id")
    require(id == "p-${key.take(24)}-$occurrence") { "Invalid paragraph_id" }
    val locations = unit.array("source_locations").map { value ->
        val loc = jsonObject(value)
        loc.expect("page", "order", "method")
        val order = loc.integer("order")
        require(loc.integer("page") == 1 && order > 0 && loc.string("method") == "txt") { "Expected txt provenance (page 1)" }
        TxtLocation(1, order, "txt")
    }
    require(locations.isNotEmpty()) { "Missing txt provenance" }
    val state = unit.string("validation_status")
    require(state in validationStates) { "Invalid validation_status" }
    val revisions = unit.array("translation_revision").map { decodeRevision(jsonObject(it)) }
    require(revisions.zipWithNext().none { (first, next) -> first.status == "approved" && next.status != "approved" }) {
        "Cannot overwrite approval"
    }
    return PortableUnit(id, index, kind, text, hash, locations, revisions, state)
}

private fun decodeRevision(revision: JsonObject): PortableRevision {
    revision.expect("stage", "status", "text")
    val stage = revision.string("stage")
    val status = revision.string("status")
    require(stage in revisionStages && status in revisionStates && (status != "approved" || stage == "manual")) {
        "Invalid revision state"
    }
    val text = if (revision["text"] == JsonNull) null else cleanText(revision.string("text"))
    require(if (status == "failed") text == null else text != null && text.desktopTrim().isNotEmpty()) { "Invalid revision text" }
    return PortableRevision(stage, status, text)
}
