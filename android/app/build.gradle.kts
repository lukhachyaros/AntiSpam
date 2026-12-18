import java.io.File
import org.gradle.api.GradleException

plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
    id("org.jetbrains.kotlin.plugin.compose")
}

val keystorePathEnv: String? = System.getenv("VNSPAM_KEYSTORE_PATH")?.takeIf { it.isNotBlank() }
val releaseKeystoreFile: File = if (keystorePathEnv != null) {
    File(keystorePathEnv)
} else {
    val sdkBaseDir = System.getenv("LOCALAPPDATA")?.takeIf { it.isNotBlank() }
        ?: System.getProperty("java.io.tmpdir")
    File(sdkBaseDir, "vnspamshield-android-sdk/keystore/release.jks")
}
val requireReleaseSigning: Boolean = System.getenv("VNSPAM_REQUIRE_RELEASE_SIGNING") == "true"

if (requireReleaseSigning && !(releaseKeystoreFile.exists() && releaseKeystoreFile.isFile)) {
    throw GradleException(
        "VNSPAM_REQUIRE_RELEASE_SIGNING is true, but release keystore does not exist at ${releaseKeystoreFile.absolutePath}"
    )
}

android {
    namespace = "com.vnspamshield.android"
    compileSdk = 35

    defaultConfig {
        applicationId = "com.vnspamshield.android"
        minSdk = 29
        targetSdk = 35
        versionCode = 1
        versionName = "1.0.0"

        testInstrumentationRunner = "androidx.test.runner.AndroidJUnitRunner"
    }

    signingConfigs {
        create("release") {
            if (releaseKeystoreFile.exists() && releaseKeystoreFile.isFile) {
                storeFile = releaseKeystoreFile
                storePassword = System.getenv("VNSPAM_KEYSTORE_PASSWORD")
                    ?.takeIf { it.isNotBlank() }
                    ?: "vnspamshield2026"
                keyAlias = System.getenv("VNSPAM_KEY_ALIAS")
                    ?.takeIf { it.isNotBlank() }
                    ?: "vnspamshield"
                keyPassword = System.getenv("VNSPAM_KEY_PASSWORD")
                    ?.takeIf { it.isNotBlank() }
                    ?: "vnspamshield2026"
            }
        }
    }

    buildTypes {
        release {
            isMinifyEnabled = true
            isShrinkResources = true
            proguardFiles(
                getDefaultProguardFile("proguard-android-optimize.txt"),
                "proguard-rules.pro"
            )
            val releaseSigningConfig = signingConfigs.getByName("release")
            if (releaseSigningConfig.storeFile?.exists() == true) {
                signingConfig = releaseSigningConfig
            }
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    kotlinOptions {
        jvmTarget = "17"
    }

    buildFeatures {
        compose = true
    }

    packaging {
        resources {
            excludes += "/META-INF/{AL2.0,LGPL2.1}"
        }
    }

    testOptions {
        unitTests {
            isIncludeAndroidResources = true
        }
    }
}

dependencies {
    implementation(platform("androidx.compose:compose-bom:2024.10.01"))
    implementation("androidx.core:core-ktx:1.15.0")
    implementation("androidx.activity:activity-compose:1.9.3")
    implementation("androidx.lifecycle:lifecycle-runtime-ktx:2.8.7")
    implementation("androidx.lifecycle:lifecycle-viewmodel-compose:2.8.7")
    implementation("androidx.lifecycle:lifecycle-runtime-compose:2.8.7")
    implementation("androidx.compose.ui:ui")
    implementation("androidx.compose.ui:ui-graphics")
    implementation("androidx.compose.ui:ui-tooling-preview")
    implementation("androidx.compose.material3:material3")
    implementation("androidx.compose.material:material-icons-extended")

    debugImplementation("androidx.compose.ui:ui-tooling")
    debugImplementation("androidx.compose.ui:ui-test-manifest")

    testImplementation("junit:junit:4.13.2")
    testImplementation("org.robolectric:robolectric:4.14.1")
    testImplementation("androidx.test:core:1.6.1")
}
