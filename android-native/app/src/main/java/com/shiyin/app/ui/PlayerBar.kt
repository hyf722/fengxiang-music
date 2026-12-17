package com.shiyin.app.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.gestures.detectHorizontalDragGestures
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Pause
import androidx.compose.material.icons.rounded.MusicNote
import androidx.compose.material.icons.rounded.PlayArrow
import androidx.compose.material.icons.rounded.SkipNext
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableLongStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import coil.compose.AsyncImage
import coil.request.ImageRequest
import com.shiyin.app.data.Api
import com.shiyin.app.player.PlayerHolder
import com.shiyin.app.ui.theme.Brand
import com.shiyin.app.ui.theme.Ink
import com.shiyin.app.ui.theme.Line
import com.shiyin.app.ui.theme.Text4
import kotlinx.coroutines.delay

/**
 * 迷你播放条。
 *
 * 手势按 QQ 音乐那套：左右滑切歌，点一下展开全屏播放页。
 */
@Composable
fun PlayerBar(onOpen: () -> Unit, onOpenQueue: () -> Unit) {
    val context = LocalContext.current
    val track by PlayerHolder.current.collectAsState()
    val playing by PlayerHolder.playing.collectAsState()
    var progress by remember { mutableLongStateOf(0L) }
    var cover by remember(track?.id) { mutableStateOf(track?.cover.orEmpty()) }

    LaunchedEffect(track, playing) {
        while (true) {
            val dur = PlayerHolder.durationMs()
            progress = if (dur > 0) (PlayerHolder.positionMs() * 1000 / dur).coerceIn(0, 1000) else 0
            delay(500)
        }
    }

    val t = track ?: return

    LaunchedEffect(t.id) {
        cover = t.cover
        if (cover.isBlank()) {
            cover = runCatching {
                Api.artwork(
                    t.originTitle.ifBlank { t.title },
                    t.originArtists.ifBlank { t.artists },
                )
            }.getOrDefault("")
        }
    }

    Surface(color = MaterialTheme.colorScheme.surface, shadowElevation = 6.dp) {
        Column {
            LinearProgressIndicator(
                progress = { progress / 1000f },
                modifier = Modifier.fillMaxWidth().height(1.5.dp),
                color = Brand,
                trackColor = Line,
            )
            Row(
                Modifier
                    .fillMaxWidth()
                    .height(60.dp)
                    .pointerInput(Unit) {
                        // 横滑切歌
                        detectHorizontalDragGestures { _, dragAmount ->
                            if (dragAmount > 90f) PlayerHolder.prev(context)
                            else if (dragAmount < -90f) PlayerHolder.next(context)
                        }
                    }
                    .clickable(onClick = onOpen)
                    .padding(horizontal = 12.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                if (cover.isBlank()) {
                    Box(
                        Modifier
                            .size(42.dp)
                            .clip(RoundedCornerShape(8.dp))
                            .background(Line),
                        contentAlignment = Alignment.Center,
                    ) {
                        Icon(
                            Icons.Rounded.MusicNote,
                            contentDescription = null,
                            tint = Text4,
                            modifier = Modifier.size(20.dp),
                        )
                    }
                } else {
                    AsyncImage(
                        model = ImageRequest.Builder(LocalContext.current)
                            .data(Api.imageUrl(cover))
                            .crossfade(true)
                            .build(),
                        contentDescription = null,
                        contentScale = ContentScale.Crop,
                        modifier = Modifier
                            .size(42.dp)
                            .clip(RoundedCornerShape(8.dp))
                            .background(Line),
                    )
                }
                Spacer(Modifier.width(10.dp))
                Column(Modifier.weight(1f)) {
                    Text(
                        t.title,
                        style = MaterialTheme.typography.titleSmall,
                        color = Ink,
                        fontWeight = FontWeight.Medium,
                        maxLines = 1,
                        overflow = TextOverflow.Ellipsis,
                    )
                    Spacer(Modifier.height(2.dp))
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Text(
                            t.artists,
                            style = MaterialTheme.typography.labelSmall,
                            color = Text4,
                            maxLines = 1,
                            overflow = TextOverflow.Ellipsis,
                            modifier = Modifier.weight(1f, fill = false),
                        )
                        if (t.lossless) {
                            Spacer(Modifier.width(5.dp))
                            Text(
                                "SQ",
                                fontSize = 9.sp,
                                color = Brand,
                                fontWeight = FontWeight.Bold,
                            )
                        }
                    }
                }
                IconButton(onClick = { PlayerHolder.toggle(context) }) {
                    Icon(
                        if (playing) Icons.Rounded.Pause else Icons.Rounded.PlayArrow,
                        contentDescription = if (playing) "暂停" else "播放",
                        tint = Ink,
                        modifier = Modifier.size(30.dp),
                    )
                }
                IconButton(onClick = { PlayerHolder.next(context) }) {
                    Icon(
                        Icons.Rounded.SkipNext,
                        contentDescription = "下一首",
                        tint = Ink,
                        modifier = Modifier.size(26.dp),
                    )
                }
                // 队列入口：网页端放在顶栏，手机放播放条更顺手
                IconButton(onClick = onOpenQueue) {
                    Text("☰", fontSize = 17.sp, color = Ink)
                }
            }
        }
    }
}
