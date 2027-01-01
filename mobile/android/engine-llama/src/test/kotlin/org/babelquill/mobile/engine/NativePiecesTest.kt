package org.babelquill.mobile.engine

import org.junit.Assert.assertEquals
import org.junit.Test

class NativePiecesTest {
    @Test fun streamsOnlyCompleteUnicodeScalars() {
        val parts = mutableListOf<String>()
        val stream = NativePieces { parts += it }
        val input = "Привет 👋 été".encodeToByteArray()
        input.forEach { stream.emit(byteArrayOf(it)) }
        stream.finish()
        assertEquals("Привет 👋 été", parts.joinToString(""))
        assertEquals(false, parts.any { '\uFFFD' in it })
    }

    @Test fun replacesIncompleteFinalBytes() {
        val parts = mutableListOf<String>()
        val stream = NativePieces { parts += it }
        stream.emit(byteArrayOf(0xf0.toByte(), 0x9f.toByte()))
        assertEquals(emptyList<String>(), parts)
        stream.finish()
        assertEquals(listOf("\uFFFD"), parts)
    }
}
