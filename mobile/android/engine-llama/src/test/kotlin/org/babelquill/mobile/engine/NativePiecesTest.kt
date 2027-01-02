package org.babelquill.mobile.engine

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class NativePiecesTest {
    @Test fun countsTokensEvenWhenTheyDoNotEmitText() {
        val tokens = mutableListOf<Int>()
        val text = mutableListOf<String>()
        val stream = NativePieces({ tokens += it.tokens }) { text += it }
        stream.emit(byteArrayOf(), 1, 200, 0)
        stream.emit(byteArrayOf(0xc3.toByte()), 2, 200, 100)
        assertTrue(text.isEmpty())
        stream.emit(byteArrayOf(0xa9.toByte()), 3, 200, 200)
        stream.finish()
        assertEquals(listOf(1, 2, 3), tokens)
        assertEquals(listOf("é"), text)
    }

    @Test fun streamsOnlyCompleteUnicodeScalars() {
        val parts = mutableListOf<String>()
        val stream = NativePieces { parts += it }
        val input = "Привет 👋 été".encodeToByteArray()
        input.forEachIndexed { index, byte -> stream.emit(byteArrayOf(byte), index + 1, 200, index.toLong()) }
        stream.finish()
        assertEquals("Привет 👋 été", parts.joinToString(""))
        assertEquals(false, parts.any { '\uFFFD' in it })
    }

    @Test fun replacesIncompleteFinalBytes() {
        val parts = mutableListOf<String>()
        val stream = NativePieces { parts += it }
        stream.emit(byteArrayOf(0xf0.toByte(), 0x9f.toByte()), 1, 200, 0)
        assertEquals(emptyList<String>(), parts)
        stream.finish()
        assertEquals(listOf("\uFFFD"), parts)
    }
}
