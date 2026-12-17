package com.shiyin.app.ui.theme

import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Shapes
import androidx.compose.material3.Typography
import androidx.compose.material3.darkColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp

/** 品牌色：珊瑚红 → 品红，和网页端同一套 */
val Brand = Color(0xFF00CB64)
val BrandDeep = Color(0xFF00A854)
val BrandSoft = Color(0x2400CB64)
/** 亮青色填充上的前景色：白字对比度不够 */
val OnBrand = Color(0xFF04150C)
val Ink = Color(0xFFFFFFFF)
val Text2 = Color(0xFFE6E6E8)
val Text3 = Color(0xFFA6A6A6)
val Text4 = Color(0xFF7A7A7A)
val Line = Color(0xFF2B2B2B)
val Surface = Color(0xFF1C1C1C)
val Bg = Color(0xFF121212)

private val colors = darkColorScheme(
    primary = Brand,
    onPrimary = Color.White,
    primaryContainer = BrandSoft,
    onPrimaryContainer = Ink,
    background = Bg,
    onBackground = Ink,
    surface = Surface,
    onSurface = Ink,
    surfaceVariant = Color(0xFF262626),
    onSurfaceVariant = Text3,
    outline = Line,
)

private val shapes = Shapes(
    extraSmall = RoundedCornerShape(6.dp),
    small = RoundedCornerShape(9.dp),
    medium = RoundedCornerShape(12.dp),
    large = RoundedCornerShape(16.dp),
    extraLarge = RoundedCornerShape(22.dp),
)

private val typography = Typography(
    titleLarge = TextStyle(fontSize = 21.sp, fontWeight = FontWeight.Bold, color = Ink),
    titleMedium = TextStyle(fontSize = 16.sp, fontWeight = FontWeight.SemiBold, color = Ink),
    titleSmall = TextStyle(fontSize = 14.sp, fontWeight = FontWeight.Medium, color = Ink),
    bodyLarge = TextStyle(fontSize = 15.sp, color = Text2),
    bodyMedium = TextStyle(fontSize = 13.sp, color = Text3),
    bodySmall = TextStyle(fontSize = 12.sp, color = Text4),
    labelSmall = TextStyle(fontSize = 11.sp, color = Text4),
)

@Composable
fun ShiyinTheme(content: @Composable () -> Unit) {
    MaterialTheme(colorScheme = colors, shapes = shapes, typography = typography, content = content)
}
