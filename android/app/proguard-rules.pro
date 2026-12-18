# Keep CallScreeningService entry point
-keep class com.vnspamshield.android.screening.VnCallScreeningService { *; }

# Keep domain models and sealed result types
-keep class com.vnspamshield.android.model.* { *; }
-keep class com.vnspamshield.android.model.** { *; }
