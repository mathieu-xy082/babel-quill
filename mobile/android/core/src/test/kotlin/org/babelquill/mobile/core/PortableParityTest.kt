package org.babelquill.mobile.core

import kotlinx.serialization.json.*
import org.junit.Assert.*
import org.junit.Test

class PortableParityTest {
    private val vectors = Json.parseToJsonElement(
        checkNotNull(javaClass.getResourceAsStream("/vectors.json")).bufferedReader(Charsets.UTF_8).use { it.readText() },
    ).jsonObject

    @Test
    fun portableBooksMatchSharedGoldenVectors() {
        for (case in vectors.getValue("cases").jsonArray.map { it.jsonObject }) {
            val expected = case.getValue("book").jsonObject
            val book = PortableBook.decode(expected.toString())
            val source = case.getValue("raw_source").jsonPrimitive.content
            assertEquals(book.sourceId, sha256(source.toByteArray(Charsets.UTF_8)))
            assertEquals(expected.getValue("units").jsonArray.size, book.units.size)
            val unit = book.units[case.getValue("sample_index").jsonPrimitive.int]
            assertEquals(case.getValue("sample_translation_status").jsonPrimitive.content, unit.translationStatus)
            assertEquals(case.getValue("sample_translation_text").jsonPrimitive.contentOrNull, unit.translationText)
            val sample = unit.sourceText
            assertEquals(case.getValue("xml_text").jsonPrimitive.content, xmlText(sample))
            val sourceLanguage = book.metadata.sourceLanguage
            val targetLanguage = book.metadata.targetLanguage
            val glossary = case.getValue("glossary").jsonArray.associate { pair ->
                pair.jsonArray[0].jsonPrimitive.content to pair.jsonArray[1].jsonPrimitive.content
            }
            assertEquals(case.getValue("source_word_spaces").jsonPrimitive.boolean, usesWordSpaces(sourceLanguage))
            assertEquals(case.getValue("prompt_version").jsonPrimitive.content, promptVersionFor(sourceLanguage, targetLanguage))
            assertEquals(case.getValue("payload"), completionPayload("fixture-model", 64, sample, glossary, sourceLanguage, targetLanguage))
        }
    }

    @Test
    fun canonicalLanguageAndPromptResolutionMatchesGoldenVectors() {
        for (case in vectors.getValue("languages").jsonArray.map { it.jsonObject }) {
            val source = canonicalLanguageTag(case.getValue("source").jsonPrimitive.content)
            val target = canonicalLanguageTag(case.getValue("target").jsonPrimitive.content)
            assertEquals(case.getValue("canonical").jsonArray, listOf(JsonPrimitive(source), JsonPrimitive(target)))
            val message = case.getValue("message")
            if (message == JsonNull) {
                assertThrows(IllegalArgumentException::class.java) {
                    completionPayload("fixture-model", 64, "x", emptyMap(), source, target)
                }
            } else {
                val payload = completionPayload("fixture-model", 64, "x", emptyMap(), source, target)
                val singleMessage = payload.getValue("messages").jsonArray.single().jsonObject
                assertEquals(setOf("role", "content"), singleMessage.keys)
                assertEquals(JsonPrimitive("user"), singleMessage.getValue("role"))
                assertEquals(message, singleMessage.getValue("content"))
            }
        }
    }

    @Test
    fun rejectsSharedIncompatibleBooks() {
        val valid = vectors.getValue("cases").jsonArray[0].jsonObject.getValue("book")
        for (case in vectors.getValue("invalid").jsonArray.map { it.jsonObject }) {
            val path = case.getValue("path").jsonArray
            val mutated = change(valid, path, case.getValue("value"))
            val error = assertThrows(case.getValue("name").jsonPrimitive.content, IllegalArgumentException::class.java) {
                PortableBook.decode(mutated.toString())
            }
            assertTrue(error.message, error.message.orEmpty().contains(case.getValue("error").jsonPrimitive.content))
        }
    }

    @Test
    fun nfcAndXmlEscapingPreserveOpaqueUnicodeText() {
        for (case in vectors.getValue("text").jsonArray.map { it.jsonObject }) {
            val nfc = cleanText(case.getValue("raw").jsonPrimitive.content)
            assertEquals(case.getValue("nfc").jsonPrimitive.content, nfc)
            assertEquals(case.getValue("xml").jsonPrimitive.content, xmlText(nfc))
        }
    }

    @Test
    fun sourceProfilesMatchSharedVectors() {
        for (case in vectors.array("source_profiles").map { it.jsonObject }) {
            val profile = sourceTextProfile(case.string("tag"))
            val text = case.string("text")
            assertEquals(case.getValue("chapter").jsonPrimitive.boolean, sourceTextPattern(profile.string("chapter_pattern")).matches(text))
            assertEquals(case.getValue("dialogue").jsonPrimitive.boolean, sourceTextPattern(profile.string("dialogue_pattern")).find(text) != null)
            assertEquals(case.string("separator"), profile.string("word_separator"))
        }
    }

    @Test
    fun sourceAndGlossaryStayOpaqueData() {
        val case = vectors.obj("opaque_prompt")
        val glossary = case.array("glossary").associate { pair ->
            pair.jsonArray[0].jsonPrimitive.content to pair.jsonArray[1].jsonPrimitive.content
        }
        val payload = completionPayload("fixture-model", 64, case.string("source"), glossary, "de", "en")
        assertEquals(
            listOf(JsonObject(mapOf("role" to JsonPrimitive("user"), "content" to case.getValue("message")))),
            payload.array("messages"),
        )
        assertFalse("tools" in payload)
        assertFalse("system" in payload)
    }

    private fun change(node: JsonElement, path: List<JsonElement>, value: JsonElement): JsonElement {
        if (path.isEmpty()) return value
        return if (node is JsonArray) {
            val index = path.first().jsonPrimitive.int
            JsonArray(node.toMutableList().apply { this[index] = change(this[index], path.drop(1), value) })
        } else {
            val key = path.first().jsonPrimitive.content
            JsonObject(node.jsonObject + (key to change(node.jsonObject[key] ?: JsonNull, path.drop(1), value)))
        }
    }
}
