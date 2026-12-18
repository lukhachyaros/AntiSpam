import java.io.File

plugins {
    id("com.android.application") version "8.7.3" apply false
    id("org.jetbrains.kotlin.android") version "2.0.21" apply false
    id("org.jetbrains.kotlin.plugin.compose") version "2.0.21" apply false
}

// Keep all Gradle build outputs outside the repository root because scripts/push_to_github.ps1
// rejects any directory named "build/" inside the workspace tree.
val vnspamBuildRoot: String = System.getenv("VNSPAM_GRADLE_BUILD_ROOT")
    ?.takeIf { it.isNotBlank() }
    ?: File(System.getProperty("java.io.tmpdir"), "vnspamshield-android-build").absolutePath

allprojects {
    layout.buildDirectory.set(File(vnspamBuildRoot, project.name))
}
