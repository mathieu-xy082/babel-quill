package org.babelquill.mobile.core

import java.io.IOException
import java.nio.file.Files
import java.util.ArrayDeque
import java.util.concurrent.Executor
import kotlinx.coroutines.CoroutineStart
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.cancelAndJoin
import kotlinx.coroutines.launch
import kotlinx.coroutines.runBlocking
import org.junit.Assert.*
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder

class ModelSlotTest {
    @get:Rule val folder = TemporaryFolder()

    private val payload = "GGUF synthetic weights".encodeToByteArray()
    private val spec = ModelSpec("synthetic.gguf", payload.size.toLong(),
        "3534d8b8bdc3e3ed15d2ae484f673029db829a07632b31c15d1c7b8d6a0b5fed")
    private val root get() = folder.root.toPath()
    private val active get() = root.resolve("${spec.sha256}.gguf")
    private val work = StepExecutor()
    private val ui = StepExecutor()

    @Test
    fun bothClientsSeeRemovalAndLaterImportFailureCannotRestoreVerified() = runBlocking {
        val storage = installedStore()
        val slot = newSlot(storage)
        drain()
        val first = mutableListOf<ModelSlotState>()
        val second = mutableListOf<ModelSlotState>()
        val a = launch(Dispatchers.Unconfined, start = CoroutineStart.UNDISPATCHED) { slot.state.collect { first += it } }
        val b = launch(Dispatchers.Unconfined, start = CoroutineStart.UNDISPATCHED) { slot.state.collect { second += it } }
        try {
            assertEquals(ModelPresence.VERIFIED, first.last().presence)
            assertEquals(ModelPresence.VERIFIED, second.last().presence)
            slot.removeModel()
            assertEquals(ModelOperation.Removing, first.last().operation)
            assertNotEquals(ModelPresence.VERIFIED, first.last().presence)
            assertEquals(first.last(), second.last())
            // No other client can enqueue another mutation while removal is pending.
            slot.importModel(Any(), { error("Import must be blocked during removal") })
            drain()
            assertEquals(ModelPresence.MISSING, first.last().presence)
            assertEquals(first.last(), second.last())
            assertFalse(Files.exists(active))

            slot.importModel(Any(), { byteArrayOf(1).inputStream() })
            drain()
            assertEquals(ModelPresence.MISSING, first.last().presence)
            assertEquals(ModelImportError.WRONG_SIZE, first.last().error)
            assertEquals(first, second)
            assertFalse(first.drop(1).any { it.presence == ModelPresence.VERIFIED })
        } finally {
            a.cancelAndJoin()
            b.cancelAndJoin()
        }
    }

    @Test
    fun failedVerificationCanBeRetriedWithoutReplacingThePrivateFile() {
        val storage = installedStore()
        var fail = true
        val slot = newSlot(object : ModelStorage by storage {
            override fun recover(): ModelPresence {
                if (fail) throw IOException("Synthetic private file read error")
                return storage.recover()
            }
        })
        drain()
        assertUnknown(slot.state.value)
        assertArrayEquals(payload, Files.readAllBytes(active))

        fail = false
        slot.verifyModel()
        assertEquals(ModelOperation.Checking, slot.state.value.operation)
        assertFalse(slot.state.value.canRemove)
        drain()
        assertEquals(ModelPresence.VERIFIED, slot.state.value.presence)
        assertNull(slot.state.value.error)
        assertArrayEquals(payload, Files.readAllBytes(active))
    }

    @Test
    fun privateCopyCanBeRemovedEvenIfVerificationKeepsFailing() {
        val original = Files.write(root.resolve("original.gguf"), payload)
        val storage = installedStore()
        val slot = newSlot(object : ModelStorage by storage {
            override fun recover(): ModelPresence = throw IOException("Synthetic verification I/O error")
        })
        drain()
        assertUnknown(slot.state.value)
        slot.removeModel()
        drain()
        assertEquals(ModelPresence.MISSING, slot.state.value.presence)
        assertNull(slot.state.value.error)
        assertFalse(slot.state.value.canRemove)
        assertFalse(Files.exists(active))
        assertArrayEquals(payload, Files.readAllBytes(original))
    }

    @Test
    fun failedRemovalInvalidatesVerifiedStatusAndAllowsRecovery() {
        val storage = installedStore()
        val slot = newSlot(object : ModelStorage by storage {
            override fun remove() { throw IOException("Synthetic private file removal error") }
        })
        drain()
        assertEquals(ModelPresence.VERIFIED, slot.state.value.presence)
        slot.removeModel()
        drain()
        assertUnknown(slot.state.value)
        slot.verifyModel()
        drain()
        assertEquals(ModelPresence.VERIFIED, slot.state.value.presence)
    }

    @Test
    fun failureCleaningStagingDoesNotPreventExplicitRemovalOfTheActiveCopy() {
        val storage = installedStore()
        val staging = Files.createDirectory(root.resolve("incoming.part"))
        val obstacle = Files.write(staging.resolve("unexpected"), byteArrayOf(1))
        val slot = newSlot(storage)
        drain()
        assertUnknown(slot.state.value)

        slot.removeModel()
        drain()
        assertUnknown(slot.state.value)
        assertFalse(Files.exists(active))
        // After the storage problem clears, verification recovers a known empty slot.
        Files.delete(obstacle)
        slot.verifyModel()
        drain()
        assertEquals(ModelPresence.MISSING, slot.state.value.presence)
        assertNull(slot.state.value.error)
    }

    @Test
    fun onlyTheImportOwnerStoppingCancelsTheSharedImport() {
        val slot = newSlot(installedStore())
        drain()
        val owner = Any()
        var aborts = 0
        slot.importModel(owner, { payload.inputStream() }, { aborts++ })
        slot.cancelImport(owner = Any())
        assertEquals(ModelOperation.Copying(0), slot.state.value.operation)
        assertEquals(0, aborts)
        slot.cancelImport(owner = owner)
        assertEquals(ModelOperation.Cancelling, slot.state.value.operation)
        assertEquals(1, aborts)
        drain()
        assertEquals(ModelImportError.CANCELLED, slot.state.value.error)
        assertEquals(ModelPresence.VERIFIED, slot.state.value.presence)
        assertArrayEquals(payload, Files.readAllBytes(active))
    }

    @Test
    fun verifiedModelLeaseBlocksRemovalAndReimportUntilReleased() {
        val slot = newSlot(installedStore())
        assertNull(slot.acquireVerifiedModel())
        drain()
        val lease = checkNotNull(slot.acquireVerifiedModel())
        assertTrue(slot.state.value.inUse)
        assertNull(slot.acquireVerifiedModel())
        slot.removeModel()
        slot.importModel(Any(), { error("Lease must prevent import") })
        drain()
        assertTrue(Files.exists(active))
        lease.close()
        val second = checkNotNull(slot.acquireVerifiedModel())
        lease.close()
        assertTrue(slot.state.value.inUse)
        second.close()
        slot.removeModel()
        drain()
        assertEquals(ModelPresence.MISSING, slot.state.value.presence)
        assertNull(slot.acquireVerifiedModel())
    }

    private fun assertUnknown(state: ModelSlotState) {
        assertNull(state.presence)
        assertEquals(ModelOperation.Idle, state.operation)
        assertEquals(ModelImportError.STORAGE_IO, state.error)
        assertTrue(state.canVerify)
        assertTrue(state.canRemove)
    }

    private fun installedStore(): ModelStore = ModelStore(root, spec, availableBytes = { Long.MAX_VALUE }).apply {
        importModel({ payload.inputStream() }, ImportCancellation())
    }

    private fun newSlot(storage: ModelStorage) = ModelSlot({ storage }, spec, work, ui)

    private fun drain() {
        work.drain()
        ui.drain()
    }

    private class StepExecutor : Executor {
        private val pending = ArrayDeque<Runnable>()
        override fun execute(command: Runnable) { pending.addLast(command) }
        fun drain() { while (pending.isNotEmpty()) pending.removeFirst().run() }
    }
}
