plugins {
    `java-library`
    alias(libs.plugins.kotlin.jvm)
}

kotlin {
    jvmToolchain(libs.versions.jdk.get().toInt())
}

sourceSets {
    main { resources.srcDir("../../../src/babel_quill/contracts/data") }
    test { resources.srcDir("../../../tests/fixtures/portable-v1") }
}

dependencies {
    api(libs.kotlinx.coroutines.core)
    implementation(libs.kotlinx.serialization.json)
    testImplementation(libs.junit)
}
