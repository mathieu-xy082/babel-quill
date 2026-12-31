package org.babelquill.mobile.core

import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class DeviceTargetTest {
    @Test
    fun acceptsArm64AtMinimumSdk() {
        assertTrue(isMobileTarget(31, 31, listOf("arm64-v8a")))
    }

    @Test
    fun acceptsArm64WhenNotTheFirstListedAbi() {
        assertTrue(isMobileTarget(36, 31, listOf("armeabi-v7a", "arm64-v8a")))
    }

    @Test
    fun rejectsSdkBelowMinimum() {
        assertFalse(isMobileTarget(30, 31, listOf("arm64-v8a")))
    }

    @Test
    fun rejectsOnly32BitArmOrX64() {
        assertFalse(isMobileTarget(36, 31, listOf("armeabi-v7a", "x86_64")))
    }

    @Test
    fun rejectsMissingAbiInformation() {
        assertFalse(isMobileTarget(36, 31, emptyList()))
    }
}
