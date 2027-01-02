plugins {
    alias(libs.plugins.android.application)
    alias(libs.plugins.kotlin.android)
    alias(libs.plugins.kotlin.compose)
}

// Keep the app and project versions aligned without invoking Python at build time.
val projectVersion = providers.fileContents(rootProject.layout.projectDirectory.file("../../pyproject.toml"))
    .asText.get().lineSequence()
    .dropWhile { it.trim() != "[project]" }.drop(1)
    .takeWhile { !it.trim().startsWith("[") }
    .mapNotNull { Regex("""version\s*=\s*"((?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*))"\s*""")
        .matchEntire(it.trim())?.groupValues?.get(1) }
    .single()
val (major, minor, patch) = projectVersion.split(".").map(String::toInt)
require(major in 0..2099 && minor in 0..999 && patch in 0..999) {
    "Project version is outside Android versionCode bounds: $projectVersion"
}
val projectVersionCode = major * 1_000_000 + minor * 1_000 + patch
require(projectVersionCode > 0) { "Android versionCode must be positive" }

android {
    namespace = "org.babelquill.mobile"
    compileSdk = libs.versions.compile.sdk.get().toInt()
    buildToolsVersion = libs.versions.build.tools.get()
    ndkVersion = libs.versions.ndk.get()

    defaultConfig {
        applicationId = "org.babelquill.mobile"
        minSdk = libs.versions.min.sdk.get().toInt()
        targetSdk = libs.versions.target.sdk.get().toInt()
        versionCode = projectVersionCode
        versionName = projectVersion
        ndk {
            abiFilters += "arm64-v8a"
        }
        buildConfigField("int", "MIN_SUPPORTED_SDK", minSdk.toString())
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    buildFeatures {
        buildConfig = true
        compose = true
    }
}

kotlin {
    jvmToolchain(libs.versions.jdk.get().toInt())
}

dependencies {
    implementation(project(":core"))
    implementation(project(":engine-llama"))
    implementation(libs.activity.compose)
    implementation(libs.lifecycle.viewmodel)
    implementation(libs.lifecycle.runtime.compose)
    implementation(platform(libs.compose.bom))
    implementation(libs.compose.foundation)
    implementation(libs.compose.material3)
    testImplementation(libs.junit)
}
