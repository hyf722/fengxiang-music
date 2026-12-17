package com.shiyin.app.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.rounded.ArrowBack
import androidx.compose.material.icons.rounded.Close
import androidx.compose.material.icons.rounded.PlayArrow
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import coil.compose.AsyncImage
import coil.request.ImageRequest
import com.shiyin.app.data.Api
import com.shiyin.app.data.Playlists
import com.shiyin.app.data.Track
import com.shiyin.app.player.Playback
import com.shiyin.app.player.PlayerHolder
import com.shiyin.app.ui.theme.Brand
import com.shiyin.app.ui.theme.Ink
import com.shiyin.app.ui.theme.Line
import com.shiyin.app.ui.theme.OnBrand
import com.shiyin.app.ui.theme.Text3
import com.shiyin.app.ui.theme.Text4
import kotlinx.coroutines.launch

/** 本地歌单详情：自己建的 / 导入进来的 */
@Composable
fun LocalPlaylistScreen(id: String, onBack: () -> Unit, onDeleted: () -> Unit) {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    val lists by Playlists.items.collectAsState()
    val playlist = lists.firstOrNull { it.id == id }

    var showRename by remember { mutableStateOf(false) }
    var showDelete by remember { mutableStateOf(false) }
    var draftName by remember { mutableStateOf("") }

    remember { Playlists.ensureLoaded(context); true }

    if (playlist == null) {
        // 被删掉了：直接退回上一页，避免停在空白页
        Box(Modifier.fillMaxSize(), Alignment.Center) { Text("歌单不存在", color = Text4) }
        return
    }

    val tracks = playlist.tracks

    Column(Modifier.fillMaxSize().background(MaterialTheme.colorScheme.background)) {
        Row(
            Modifier.fillMaxWidth().padding(start = 4.dp, top = 4.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            IconButton(onClick = onBack) {
                Icon(Icons.AutoMirrored.Rounded.ArrowBack, contentDescription = "返回", tint = Ink)
            }
            Spacer(Modifier.weight(1f))
            Text(
                "重命名",
                fontSize = 12.sp,
                color = Text3,
                modifier = Modifier
                    .clickable { draftName = playlist.name; showRename = true }
                    .padding(horizontal = 8.dp, vertical = 6.dp),
            )
            Text(
                "删除",
                fontSize = 12.sp,
                color = Text4,
                modifier = Modifier
                    .clickable { showDelete = true }
                    .padding(horizontal = 12.dp, vertical = 6.dp),
            )
        }

        // 头部
        Row(
            Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 8.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Box(
                Modifier
                    .size(84.dp)
                    .clip(RoundedCornerShape(10.dp))
                    .background(
                        Brush.linearGradient(listOf(Brand.copy(alpha = 0.85f), Brand.copy(alpha = 0.35f))),
                    ),
                contentAlignment = Alignment.Center,
            ) { Text("♪", color = OnBrand, fontSize = 30.sp) }
            Spacer(Modifier.width(14.dp))
            Column(Modifier.weight(1f)) {
                Text(
                    playlist.name,
                    style = MaterialTheme.typography.titleMedium,
                    color = Ink,
                    maxLines = 2,
                    overflow = TextOverflow.Ellipsis,
                )
                Spacer(Modifier.height(4.dp))
                Text("${tracks.size} 首 · 本地歌单", style = MaterialTheme.typography.labelSmall, color = Text4)
                Spacer(Modifier.height(10.dp))
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Row(
                        Modifier
                            .clip(RoundedCornerShape(999.dp))
                            .background(Brand)
                            .clickable(enabled = tracks.isNotEmpty()) {
                                scope.launch { Playback.play(context, tracks.first(), tracks) }
                            }
                            .padding(horizontal = 16.dp, vertical = 8.dp),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Icon(Icons.Rounded.PlayArrow, null, tint = OnBrand, modifier = Modifier.size(15.dp))
                        Spacer(Modifier.width(4.dp))
                        Text("播放全部", color = OnBrand, fontSize = 13.sp, fontWeight = FontWeight.Medium)
                    }
                }
            }
        }

        if (tracks.isEmpty()) {
            Box(Modifier.fillMaxWidth().padding(top = 50.dp), Alignment.Center) {
                Text("这个歌单还没有歌", color = Text4)
            }
            return@Column
        }

        LazyColumn(Modifier.fillMaxSize()) {
            itemsIndexed(tracks) { index, track ->
                LocalTrackRow(
                    index = index,
                    track = track,
                    onPlay = { scope.launch { Playback.play(context, track, tracks) } },
                    onRemove = { Playlists.removeTrack(context, id, track) },
                )
            }
        }
    }

    if (showRename) {
        AlertDialog(
            onDismissRequest = { showRename = false },
            title = { Text("重命名") },
            text = {
                OutlinedTextField(
                    value = draftName,
                    onValueChange = { draftName = it },
                    singleLine = true,
                    modifier = Modifier.fillMaxWidth(),
                )
            },
            confirmButton = {
                TextButton(onClick = {
                    Playlists.rename(context, id, draftName)
                    showRename = false
                }) { Text("保存", color = Brand) }
            },
            dismissButton = { TextButton(onClick = { showRename = false }) { Text("取消", color = Text3) } },
        )
    }

    if (showDelete) {
        AlertDialog(
            onDismissRequest = { showDelete = false },
            title = { Text("删除歌单") },
            text = { Text("只会删这个歌单，下载到本机的文件不受影响。") },
            confirmButton = {
                TextButton(onClick = {
                    Playlists.remove(context, id)
                    showDelete = false
                    onDeleted()
                }) { Text("删除", color = Brand) }
            },
            dismissButton = { TextButton(onClick = { showDelete = false }) { Text("取消", color = Text3) } },
        )
    }
}

@Composable
private fun LocalTrackRow(index: Int, track: Track, onPlay: () -> Unit, onRemove: () -> Unit) {
    val resolving = Playback.isResolving(track.id)
    val current by PlayerHolder.current.collectAsState()
    val playing by PlayerHolder.playing.collectAsState()
    val active = current?.let { cur ->
        cur.id == track.id ||
            (cur.originTitle.isNotBlank() &&
                cur.originTitle == track.originTitle.ifBlank { track.title } &&
                cur.originArtists == track.originArtists.ifBlank { track.artists })
    } == true
    Row(
        Modifier
            .fillMaxWidth()
            .background(if (active) Brand.copy(alpha = 0.10f) else androidx.compose.ui.graphics.Color.Transparent)
            .clickable(enabled = !resolving, onClick = onPlay)
            .padding(horizontal = 16.dp, vertical = 10.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Text(
            when {
                active && playing -> "❚❚"
                active -> "▶"
                else -> "${index + 1}"
            },
            fontSize = 12.sp,
            color = if (active) Brand else Text4,
            modifier = Modifier.width(24.dp),
        )
        AsyncImage(
            model = ImageRequest.Builder(LocalContext.current)
                .data(Api.imageUrl(track.cover))
                .crossfade(true)
                .build(),
            contentDescription = null,
            contentScale = ContentScale.Crop,
            modifier = Modifier
                .size(40.dp)
                .clip(RoundedCornerShape(8.dp))
                .background(Line),
        )
        Spacer(Modifier.width(11.dp))
        Column(Modifier.weight(1f)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text(
                    track.title,
                    style = MaterialTheme.typography.bodyLarge,
                    color = if (active) Brand else Ink,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                    modifier = Modifier.weight(1f, fill = false),
                )
                if (track.lossless) {
                    Spacer(Modifier.width(5.dp))
                    Text("SQ", fontSize = 9.sp, color = Brand, fontWeight = FontWeight.Bold)
                }
            }
            Spacer(Modifier.height(2.dp))
            Text(
                track.artists,
                style = MaterialTheme.typography.labelSmall,
                color = Text3,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis,
            )
        }
        if (resolving) {
            CircularProgressIndicator(Modifier.size(14.dp), color = Brand, strokeWidth = 1.5.dp)
        } else {
            IconButton(onClick = onRemove) {
                Icon(Icons.Rounded.Close, contentDescription = "移出歌单", tint = Text4, modifier = Modifier.size(16.dp))
            }
        }
    }
}
