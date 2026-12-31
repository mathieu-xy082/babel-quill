package org.babelquill.mobile.core

/** M02 supports only devices meeting the ARM64 baseline and the app's minimum API. */
fun isMobileTarget(apiLevel: Int, minimumApi: Int, supportedAbis: List<String>): Boolean =
    apiLevel >= minimumApi && "arm64-v8a" in supportedAbis
