package com.shiyin.app.ui

import androidx.compose.foundation.gestures.detectDragGestures
import androidx.compose.ui.Modifier
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.unit.dp
import com.shiyin.app.data.Track
import kotlin.math.abs

/** 页面路由。原生返回栈，不依赖网页历史 */
sealed interface Route {
    data object Home : Route
    data object Library : Route
    data object Search : Route
    data object Mine : Route
    data object Downloads : Route
    data object Bind : Route

    /** 本地歌单详情：自己建的 / 导入的 */
    data class LocalPlaylist(val id: String) : Route

    /** 歌单/榜单详情：先看列表，再决定播哪首（QQ 音乐的做法） */
    data class Detail(
        val title: String,
        val subtitle: String,
        val cover: String,
        val tracks: List<Track>,
    ) : Route
}

enum class SwipeDir { Left, Right, Up, Down }

/**
 * 四向滑动。
 *
 * Compose 自带的 detectDragGestures 只给位移增量，方向判定要自己累积；
 * 这里在 onDragEnd 时按总位移的主方向触发，避免斜着划误触。
 */
fun Modifier.swipeDirections(
    enabled: Boolean = true,
    thresholdDp: Int = 70,
    onSwipe: (SwipeDir) -> Unit,
): Modifier = if (!enabled) this else this.pointerInput(Unit) {
    var dx = 0f
    var dy = 0f
    val threshold = thresholdDp.dp.toPx()
    detectDragGestures(
        onDragStart = { dx = 0f; dy = 0f },
        onDrag = { change, amount ->
            change.consume()
            dx += amount.x
            dy += amount.y
        },
        onDragEnd = {
            if (abs(dx) > abs(dy) && abs(dx) > threshold) {
                onSwipe(if (dx > 0) SwipeDir.Right else SwipeDir.Left)
            } else if (abs(dy) > abs(dx) && abs(dy) > threshold) {
                onSwipe(if (dy > 0) SwipeDir.Down else SwipeDir.Up)
            }
        },
    )
}

/** 播放量格式化 */
fun fmtPlayCount(n: Long): String = when {
    n >= 100_000_000 -> "%.1f亿".format(n / 100_000_000.0)
    n >= 10_000 -> "${n / 10_000}万"
    else -> n.toString()
}
