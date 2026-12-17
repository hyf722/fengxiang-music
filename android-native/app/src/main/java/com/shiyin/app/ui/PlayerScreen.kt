package com.shiyin.app.ui

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.awaitEachGesture
import androidx.compose.foundation.gestures.awaitFirstDown
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Favorite
import androidx.compose.material.icons.rounded.FavoriteBorder
import androidx.compose.material.icons.rounded.KeyboardArrowDown
import androidx.compose.material.icons.rounded.MusicNote
import androidx.compose.material.icons.rounded.Pause
import androidx.compose.material.icons.rounded.PlayArrow
import androidx.compose.material.icons.rounded.PlaylistPlay
import androidx.compose.material.icons.rounded.SkipNext
import androidx.compose.material.icons.rounded.SkipPrevious
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import coil.compose.AsyncImage
import coil.request.ImageRequest
import com.shiyin.app.data.Api
import com.shiyin.app.data.FavoritesStore
import com.shiyin.app.data.LrcLine
import com.shiyin.app.player.PlayerHolder
import com.shiyin.app.ui.theme.Bg
import com.shiyin.app.ui.theme.Ink
import com.shiyin.app.ui.theme.Text2
import com.shiyin.app.ui.theme.Text3
import com.shiyin.app.ui.theme.Text4
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch

/**
 * 全屏播放页，按汽水 App 的形态重做：
 *
 *   大圆角封面（点一下切歌词）
 *   ↓ 封面下方两行歌词预览
 *   歌名 + 品质标签 / 歌手
 *   ♥ 收藏（顶替汽水的点赞位，不做评论和分享）
 *   细进度条 + 时间
 *   上一首 / 播放暂停 / 下一首
 *
 * 手势：下滑收起，左右滑切歌，上滑看歌词；歌词态轻点封面区域回到封面。
 */
@Composable
fun PlayerScreen(onClose: () -> Unit, onOpenQueue: () -> Unit = {}) {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    val track by PlayerHolder.current.collectAsState()
    val playing by PlayerHolder.playing.collectAsState()
    val favs by FavoritesStore.items.collectAsState()

    var showLyrics by remember { mutableStateOf(false) }
    var position by remember { mutableStateOf(0L) }
    var duration by remember { mutableStateOf(0L) }
    var lyrics by remember { mutableStateOf<List<LrcLine>>(emptyList()) }
    var cover by remember(track?.id) { mutableStateOf(track?.cover.orEmpty()) }

    val t = track
    val isFav = t != null && favs.any { it.title == t.title && it.artists == t.artists }
    val listState = rememberLazyListState()

    LaunchedEffect(t) {
        while (true) {
            position = PlayerHolder.positionMs()
            duration = PlayerHolder.durationMs()
            delay(300)
        }
    }

    LaunchedEffect(t?.id) {
        lyrics = emptyList()
        val cur = t ?: return@LaunchedEffect
        lyrics = if (cur.lrc.isNotEmpty()) cur.lrc
        else runCatching { Api.lyric(cur.title, cur.artists) }.getOrDefault(emptyList())
        cover = cur.cover
        if (cover.isBlank()) {
            cover = runCatching {
                Api.artwork(
                    cur.originTitle.ifBlank { cur.title },
                    cur.originArtists.ifBlank { cur.artists },
                )
            }.getOrDefault("")
        }
    }

    val activeIndex = remember(lyrics, position) { lyrics.indexOfLast { it.time <= position } }

    LaunchedEffect(activeIndex, showLyrics) {
        if (showLyrics && activeIndex >= 0 && activeIndex < lyrics.size) {
            listState.animateScrollToItem(activeIndex, scrollOffset = -220)
        }
    }

    Box(
        Modifier
            .fillMaxSize()
            .background(Brush.verticalGradient(listOf(Color(0xFF1E2B24), Bg))),
    ) {
        if (t == null) {
            Column(Modifier.fillMaxSize().statusBarsPadding()) {
                PlayerTopBar(onClose = onClose, onOpenQueue = onOpenQueue)
                Box(Modifier.fillMaxSize(), Alignment.Center) {
                    Text("还没有在播放的歌", color = Text4)
                }
            }
            return@Box
        }

        val track = t
        BoxWithConstraints(
            Modifier
                .fillMaxSize()
                .statusBarsPadding()
                .navigationBarsPadding()
                .padding(horizontal = 18.dp),
        ) {
            // 竖屏小机器上封面不能按屏宽走，否则会把下面控件挤出去
            val coverSize = minOf(maxWidth * 0.86f, maxHeight * 0.44f)

            Column(
                Modifier.fillMaxSize(),
                horizontalAlignment = Alignment.CenterHorizontally,
            ) {
                PlayerTopBar(onClose = onClose, onOpenQueue = onOpenQueue)

                Spacer(Modifier.height(4.dp))

                Box(
                    Modifier
                        .size(coverSize)
                        .clip(RoundedCornerShape(16.dp))
                        .background(MaterialTheme.colorScheme.surface)
                        .swipeDirections(enabled = !showLyrics) { dir ->
                            when (dir) {
                                SwipeDir.Down -> onClose()
                                SwipeDir.Left -> PlayerHolder.next(context)
                                SwipeDir.Right -> PlayerHolder.prev(context)
                                SwipeDir.Up -> showLyrics = true
                            }
                        }
                        .clickable { showLyrics = !showLyrics },
                ) {
                    if (showLyrics) {
                        LyricsPanel(
                            lyrics = lyrics,
                            activeIndex = activeIndex,
                            listState = listState,
                            modifier = Modifier.fillMaxSize(),
                        )
                    } else {
                        if (cover.isBlank()) {
                            Box(
                                Modifier.fillMaxSize().background(MaterialTheme.colorScheme.surface),
                                contentAlignment = Alignment.Center,
                            ) {
                                Icon(
                                    Icons.Rounded.MusicNote,
                                    contentDescription = null,
                                    tint = Text4,
                                    modifier = Modifier.size(72.dp),
                                )
                            }
                        } else {
                            AsyncImage(
                                model = ImageRequest.Builder(context)
                                    .data(Api.imageUrl(cover))
                                    .crossfade(true)
                                    .build(),
                                contentDescription = null,
                                contentScale = ContentScale.Crop,
                                modifier = Modifier.fillMaxSize(),
                            )
                        }
                    }
                }

                Spacer(Modifier.height(12.dp))

                // 封面态显示当前两句歌词；歌词态显示一句返回提示，保持高度不跳
                Box(
                    Modifier.fillMaxWidth().height(52.dp),
                    contentAlignment = Alignment.Center,
                ) {
                    if (showLyrics) {
                        Text(
                            "轻点歌词返回封面",
                            fontSize = 11.sp,
                            color = Text4,
                        )
                    } else {
                        Column(horizontalAlignment = Alignment.CenterHorizontally) {
                            Text(
                                lyrics.getOrNull(activeIndex)?.text.orEmpty(),
                                fontSize = 17.sp,
                                color = Ink,
                                fontWeight = FontWeight.Medium,
                                maxLines = 1,
                                overflow = TextOverflow.Ellipsis,
                                textAlign = TextAlign.Center,
                                modifier = Modifier.fillMaxWidth(),
                            )
                            Spacer(Modifier.height(4.dp))
                            Text(
                                lyrics.getOrNull(activeIndex + 1)?.text.orEmpty(),
                                fontSize = 13.sp,
                                color = Text3,
                                maxLines = 1,
                                overflow = TextOverflow.Ellipsis,
                                textAlign = TextAlign.Center,
                                modifier = Modifier.fillMaxWidth(),
                            )
                        }
                    }
                }

                // 歌名 + 品质标签
                Row(
                    Modifier.fillMaxWidth(),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Text(
                        track.title,
                        fontSize = 24.sp,
                        color = Ink,
                        fontWeight = FontWeight.Bold,
                        maxLines = 1,
                        overflow = TextOverflow.Ellipsis,
                        modifier = Modifier.weight(1f, fill = false),
                    )
                    Spacer(Modifier.width(8.dp))
                    if (track.lossless) QualityTag("SQ")
                    if (track.ext.isNotBlank()) QualityTag(track.ext.uppercase())
                    if (track.sourceLabel.isNotBlank()) QualityTag(track.sourceLabel)
                }

                Spacer(Modifier.height(4.dp))

                Text(
                    track.artists,
                    fontSize = 13.sp,
                    color = Text3,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                    modifier = Modifier.fillMaxWidth(),
                )

                Spacer(Modifier.height(8.dp))

                // 收藏：汽水原来的点赞位，这里不做评论 / 分享
                Row(
                    Modifier
                        .clip(RoundedCornerShape(999.dp))
                        .clickable { scope.launch { FavoritesStore.toggle(track) } }
                        .padding(horizontal = 4.dp, vertical = 4.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Icon(
                        if (isFav) Icons.Rounded.Favorite else Icons.Rounded.FavoriteBorder,
                        contentDescription = if (isFav) "取消收藏" else "收藏",
                        tint = if (isFav) Color(0xFFFF5C7A) else Text3,
                        modifier = Modifier.size(21.dp),
                    )
                    Spacer(Modifier.width(5.dp))
                    Text(
                        if (isFav) "已收藏" else "收藏",
                        fontSize = 12.sp,
                        color = if (isFav) Color(0xFFFF5C7A) else Text3,
                    )
                }

                Spacer(Modifier.weight(1f))

                SeekBar(
                    position = position,
                    duration = duration,
                    onSeek = { ms ->
                        PlayerHolder.seekTo(ms)
                        position = ms
                    },
                )

                Spacer(Modifier.height(6.dp))

                Row(
                    Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.SpaceEvenly,
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    IconButton(onClick = { PlayerHolder.prev(context) }) {
                        Icon(Icons.Rounded.SkipPrevious, "上一首", tint = Ink, modifier = Modifier.size(32.dp))
                    }
                    Box(
                        Modifier
                            .size(64.dp)
                            .clip(CircleShape)
                            .border(1.5.dp, Ink, CircleShape)
                            .clickable { PlayerHolder.toggle(context) },
                        contentAlignment = Alignment.Center,
                    ) {
                        Icon(
                            if (playing) Icons.Rounded.Pause else Icons.Rounded.PlayArrow,
                            contentDescription = if (playing) "暂停" else "播放",
                            tint = Ink,
                            modifier = Modifier.size(30.dp),
                        )
                    }
                    IconButton(onClick = { PlayerHolder.next(context) }) {
                        Icon(Icons.Rounded.SkipNext, "下一首", tint = Ink, modifier = Modifier.size(32.dp))
                    }
                }

                Spacer(Modifier.height(6.dp))
            }
        }
    }
}

@Composable
private fun PlayerTopBar(onClose: () -> Unit, onOpenQueue: () -> Unit) {
    Row(
        Modifier.fillMaxWidth().padding(vertical = 2.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        IconButton(onClick = onClose) {
            Icon(Icons.Rounded.KeyboardArrowDown, contentDescription = "收起", tint = Ink, modifier = Modifier.size(28.dp))
        }
        Spacer(Modifier.weight(1f))
        IconButton(onClick = onOpenQueue) {
            Icon(Icons.Rounded.PlaylistPlay, contentDescription = "播放队列", tint = Ink, modifier = Modifier.size(24.dp))
        }
    }
}

@Composable
private fun QualityTag(text: String) {
    Text(
        text,
        fontSize = 9.sp,
        color = Text2,
        fontWeight = FontWeight.Medium,
        maxLines = 1,
        modifier = Modifier
            .padding(end = 4.dp)
            .background(Color.White.copy(alpha = 0.10f), RoundedCornerShape(4.dp))
            .padding(horizontal = 6.dp, vertical = 2.dp),
    )
}

/** 逐行歌词。active 行白色加粗，其余灰；自动滚到中间。 */
@Composable
private fun LyricsPanel(
    lyrics: List<LrcLine>,
    activeIndex: Int,
    listState: androidx.compose.foundation.lazy.LazyListState,
    modifier: Modifier = Modifier,
) {
    if (lyrics.isEmpty()) {
        Box(modifier, Alignment.Center) { Text("暂无歌词", color = Text4) }
        return
    }
    LazyColumn(
        state = listState,
        modifier = modifier,
        contentPadding = PaddingValues(vertical = 44.dp),
        horizontalAlignment = Alignment.CenterHorizontally,
    ) {
        itemsIndexed(lyrics) { index, line ->
            val active = index == activeIndex
            Text(
                line.text.ifBlank { " " },
                fontSize = if (active) 17.sp else 14.sp,
                color = if (active) Ink else Text4,
                fontWeight = if (active) FontWeight.SemiBold else FontWeight.Normal,
                textAlign = TextAlign.Center,
                modifier = Modifier.fillMaxWidth().padding(horizontal = 10.dp, vertical = 8.dp),
            )
        }
    }
}

/**
 * 细进度条：2dp 细线 + 白色圆点，拖动过程中只更新预览位置，松手才 seek。
 */
@Composable
private fun SeekBar(position: Long, duration: Long, onSeek: (Long) -> Unit) {
    val max = duration.coerceAtLeast(1L)
    var dragFraction by remember { mutableStateOf<Float?>(null) }
    val fraction = dragFraction ?: (position.toFloat() / max).coerceIn(0f, 1f)
    val shown = if (dragFraction != null) (fraction * max).toLong() else position

    Column(Modifier.fillMaxWidth()) {
        Box(
            Modifier
                .fillMaxWidth()
                .height(22.dp)
                .pointerInput(max) {
                    awaitEachGesture {
                        val down = awaitFirstDown(requireUnconsumed = false)
                        var x = down.position.x
                        try {
                            dragFraction = (x / size.width).coerceIn(0f, 1f)
                            var pressed = true
                            while (pressed) {
                                val event = awaitPointerEvent()
                                val change = event.changes.firstOrNull { it.id == down.id } ?: break
                                pressed = change.pressed
                                if (pressed) {
                                    change.consume()
                                    x = change.position.x
                                    dragFraction = (x / size.width).coerceIn(0f, 1f)
                                }
                            }
                            onSeek((x / size.width * max).toLong().coerceIn(0L, max))
                        } finally {
                            dragFraction = null
                        }
                    }
                },
        ) {
            Canvas(Modifier.fillMaxSize()) {
                val cy = size.height / 2f
                val inset = 5.dp.toPx()
                val startX = inset
                val endX = size.width - inset
                val dotX = startX + (endX - startX) * fraction
                drawLine(
                    Color.White.copy(alpha = 0.22f),
                    Offset(startX, cy),
                    Offset(endX, cy),
                    strokeWidth = 1.5.dp.toPx(),
                    cap = StrokeCap.Round,
                )
                drawLine(
                    Color.White,
                    Offset(startX, cy),
                    Offset(dotX, cy),
                    strokeWidth = 1.5.dp.toPx(),
                    cap = StrokeCap.Round,
                )
                drawCircle(Color.White, radius = 4.5.dp.toPx(), center = Offset(dotX, cy))
            }
        }
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
            Text(fmtMs(shown), fontSize = 10.sp, color = Text4)
            Text(fmtMs(duration), fontSize = 10.sp, color = Text4)
        }
    }
}

private fun fmtMs(ms: Long): String {
    if (ms <= 0) return "00:00"
    val s = ms / 1000
    return "%02d:%02d".format(s / 60, s % 60)
}
