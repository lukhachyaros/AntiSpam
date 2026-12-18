package com.vnspamshield.android.ui.theme

import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Typography
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.sp

val WarmPaper = Color(0xFFF4EFE6)
val WarmInk = Color(0xFF1C1917)
val EmeraldGreen = Color(0xFF2B5B3F)
val EmeraldGreenSoft = Color(0xFFD6EDE0)
val EmeraldLight = Color(0xFF7DD3A2)
val Terracotta = Color(0xFFE05228)
val TerracottaSoft = Color(0xFFFDE3DA)
val AmberWarn = Color(0xFFD97706)
val AmberWarnSoft = Color(0xFFFEF3C7)

private val LightColorScheme = lightColorScheme(
    primary = EmeraldGreen,
    onPrimary = Color.White,
    primaryContainer = EmeraldGreenSoft,
    onPrimaryContainer = Color(0xFF103320),
    secondary = Color(0xFF446251),
    onSecondary = Color.White,
    secondaryContainer = Color(0xFFDCE7DF),
    onSecondaryContainer = Color(0xFF162E21),
    tertiary = Terracotta,
    onTertiary = Color.White,
    tertiaryContainer = TerracottaSoft,
    onTertiaryContainer = Color(0xFF5D1905),
    background = WarmPaper,
    onBackground = WarmInk,
    surface = Color.White,
    onSurface = WarmInk,
    surfaceVariant = Color(0xFFECE5D8),
    onSurfaceVariant = Color(0xFF57534E),
    surfaceContainerLowest = Color.White,
    surfaceContainerLow = Color(0xFFFAF7F2),
    surfaceContainer = Color(0xFFF0EAE0),
    surfaceContainerHigh = Color(0xFFE8E1D5),
    surfaceContainerHighest = Color(0xFFE0D8CA),
    outline = Color(0xFFC9C0B1),
    outlineVariant = Color(0xFFE3DBD0),
    error = Color(0xFFBA1A1A),
    onError = Color.White,
    errorContainer = Color(0xFFFFDAD6),
    onErrorContainer = Color(0xFF410002)
)

private val DarkColorScheme = darkColorScheme(
    primary = EmeraldLight,
    onPrimary = Color(0xFF08341D),
    primaryContainer = Color(0xFF194B30),
    onPrimaryContainer = Color(0xFFC7F3DA),
    secondary = Color(0xFF9AC2AA),
    onSecondary = Color(0xFF0F311E),
    secondaryContainer = Color(0xFF233B2D),
    onSecondaryContainer = Color(0xFFD3E7DA),
    tertiary = Color(0xFFFF8A65),
    onTertiary = Color(0xFF4F1604),
    tertiaryContainer = Color(0xFF6B230C),
    onTertiaryContainer = Color(0xFFFFDAD0),
    background = Color(0xFF141210),
    onBackground = Color(0xFFF2EDE4),
    surface = Color(0xFF1E1B18),
    onSurface = Color(0xFFF2EDE4),
    surfaceVariant = Color(0xFF2C2723),
    onSurfaceVariant = Color(0xFFB9B0A4),
    surfaceContainerLowest = Color(0xFF110F0D),
    surfaceContainerLow = Color(0xFF1A1715),
    surfaceContainer = Color(0xFF221F1B),
    surfaceContainerHigh = Color(0xFF2A2621),
    surfaceContainerHighest = Color(0xFF332E28),
    outline = Color(0xFF4B443D),
    outlineVariant = Color(0xFF342E28),
    error = Color(0xFFFFB4AB),
    onError = Color(0xFF690005),
    errorContainer = Color(0xFF93000A),
    onErrorContainer = Color(0xFFFFDAD6)
)

private val VnSpamShieldTypography = Typography(
    headlineSmall = TextStyle(
        fontFamily = FontFamily.SansSerif,
        fontWeight = FontWeight.Bold,
        fontSize = 24.sp,
        lineHeight = 32.sp,
        letterSpacing = (-0.25).sp
    ),
    titleLarge = TextStyle(
        fontFamily = FontFamily.SansSerif,
        fontWeight = FontWeight.Bold,
        fontSize = 20.sp,
        lineHeight = 28.sp
    ),
    titleMedium = TextStyle(
        fontFamily = FontFamily.SansSerif,
        fontWeight = FontWeight.SemiBold,
        fontSize = 16.sp,
        lineHeight = 24.sp
    ),
    titleSmall = TextStyle(
        fontFamily = FontFamily.SansSerif,
        fontWeight = FontWeight.SemiBold,
        fontSize = 14.sp,
        lineHeight = 20.sp
    ),
    bodyMedium = TextStyle(
        fontFamily = FontFamily.SansSerif,
        fontWeight = FontWeight.Normal,
        fontSize = 14.sp,
        lineHeight = 20.sp
    ),
    bodySmall = TextStyle(
        fontFamily = FontFamily.SansSerif,
        fontWeight = FontWeight.Normal,
        fontSize = 12.sp,
        lineHeight = 17.sp
    ),
    labelLarge = TextStyle(
        fontFamily = FontFamily.SansSerif,
        fontWeight = FontWeight.SemiBold,
        fontSize = 14.sp,
        lineHeight = 20.sp
    ),
    labelMedium = TextStyle(
        fontFamily = FontFamily.SansSerif,
        fontWeight = FontWeight.SemiBold,
        fontSize = 12.sp,
        lineHeight = 16.sp
    ),
    labelSmall = TextStyle(
        fontFamily = FontFamily.SansSerif,
        fontWeight = FontWeight.Medium,
        fontSize = 11.sp,
        lineHeight = 15.sp
    )
)

/**
 * Applies the Warm Paper, Deep Emerald, and Terracotta Material 3 theme for VNSpamShield.
 */
@Composable
fun VnSpamShieldTheme(
    darkTheme: Boolean = isSystemInDarkTheme(),
    content: @Composable () -> Unit
) {
    val colorScheme = if (darkTheme) DarkColorScheme else LightColorScheme

    MaterialTheme(
        colorScheme = colorScheme,
        typography = VnSpamShieldTypography,
        content = content
    )
}
