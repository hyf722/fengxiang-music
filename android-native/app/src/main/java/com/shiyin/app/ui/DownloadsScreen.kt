package com.shiyin.app.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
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
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.rounded.ArrowBack
import androidx.compose.material.icons.rounded.Delete
import androidx.compose.material.icons.rounded.PlayArrow
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import coil.compose.AsyncImage
import coil.request.ImageRequest
import com.shiyin.app.data.Api
import com.shiyin.app.data.DownloadedItem
import com.shiyin.app.data.Downloads
import com.shiyin.app.player.PlayerHolder
import com.shiyin.app.ui.theme.Brand
import com.shiyin.app.ui.theme.Ink
import com.shiyin.app.ui.theme.Line
import com.shiyin.app.ui.theme.Text3
import com.shiyin.app.ui.theme.Text4
import kotlinx.coroutines.launch

/** 下载中心：本机已下载的曲目，点开直接离线播放 */
@Composable
fun DownloadsScreen(onBack: () -> Unit) {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    val items by Downloads.items.collectAsState()
    val active by Downloads.active.collectAsState()

    remember { Downloads.ensureLoaded(context); true }

    val totalMb = items.sumOf { it.size } / 1024.0 / 1024.0

    Column(Modifier.fillMaxSize().background(MaterialTheme.colorScheme.background)) {
        Row(
            Modifier.fillMaxWidth().padding(start = 4.dp, top = 4.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            IconButton(onClick = onBack) {
                Icon(Icons.AutoMirrored.Rounded.ArrowBack, contentDescription = "返回", tint = Ink)
            }
            Text("下载中心", style = MaterialTheme.typography.titleMedium, color = Ink)
            Spacer(Modifier.weight(1f))
            if (items.isNotEmpty()) {
                Text(
                    "清空",
                    fontSize = 12.sp,
                    color = Text4,
                    modifier = Modifier
                        .clickable { Downloads.clearAll(context) }
                        .padding(horizontal = 16.dp, vertical = 8.dp),
                )
            }
        }

        Text(
            if (items.isEmpty()) "还没有下载" else "${items.size} 首 · %.1f MB".format(totalMb),
            style = MaterialTheme.typography.labelSmall,
            color = Text4,
            modifier = Modifier.padding(start = 18.dp, bottom = 10.dp),
        )

        if (items.isEmpty() && active.isEmpty()) {
            Box(Modifier.fillMaxWidth().padding(top = 60.dp), Alignment.Center) {
                Column(horizontalAlignment = Alignment.CenterHorizontally) {
                    Text("还没有下载过歌曲", style = MaterialTheme.typography.bodyMedium, color = Text4)
                    Spacer(Modifier.height(6.dp))
                    Text(
                        "在歌单里长按任意一首 → 下载到本地",
                        style = MaterialTheme.typography.labelSmall,
                        color = Text4,
                    )
                }
            }
            return@Column
        }

        LazyColumn(Modifier.fillMaxSize()) {
            // 正在下载的排在前面，带进度条
            items(active.values.toList(), key = { "dl-${it.id}" }) { d ->
                DownloadingRow(d.title, d.artists, d.percent)
            }
            items(items, key = { it.id }) { item ->
                DownloadRow(
                    item = item,
                    onPlay = {
                        val list = items.map { it.toTrack }
                        scope.launch { PlayerHolder.play(context, item.toTrack, list) }
                    },
                    onDelete = { Downloads.remove(context, item.id) },
                )
            }
        }
    }
}

@Composable
private fun DownloadRow(item: DownloadedItem, onPlay: () -> Unit, onDelete: () -> Unit) {
    Row(
        Modifier
            .fillMaxWidth()
            .clickable(onClick = onPlay)
            .padding(horizontal = 16.dp, vertical = 10.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        AsyncImage(
            model = ImageRequest.Builder(LocalContext.current)
                .data(Api.imageUrl(item.cover))
                .crossfade(true)
                .build(),
            contentDescription = null,
            contentScale = ContentScale.Crop,
            modifier = Modifier
                .size(44.dp)
                .clip(RoundedCornerShape(8.dp))
                .background(Line),
        )
        Spacer(Modifier.width(12.dp))
        Column(Modifier.weight(1f)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text(
                    item.title,
                    style = MaterialTheme.typography.bodyLarge,
                    color = Ink,
                    fontWeight = FontWeight.Medium,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                    modifier = Modifier.weight(1f, fill = false),
                )
                Spacer(Modifier.width(6.dp))
                Text("本地", fontSize = 9.sp, color = Brand, fontWeight = FontWeight.Bold)
            }
            Spacer(Modifier.height(2.dp))
            Text(
                "${item.artists} · %.1f MB".format(item.size / 1024.0 / 1024.0),
                style = MaterialTheme.typography.labelSmall,
                color = Text3,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis,
            )
        }
        IconButton(onClick = onPlay) {
            Icon(Icons.Rounded.PlayArrow, contentDescription = "播放", tint = Brand, modifier = Modifier.size(22.dp))
        }
        IconButton(onClick = onDelete) {
            Icon(Icons.Rounded.Delete, contentDescription = "删除", tint = Text4, modifier = Modifier.size(19.dp))
        }
    }
}

/** 下载中的条目：进度条 + 百分比，给详情页/搜索结果共用 */
@Composable
fun DownloadingRow(title: String, artists: String, percent: Int) {
    Row(
        Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 10.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(10.dp),
    ) {
        Column(Modifier.weight(1f)) {
            Text(title, style = MaterialTheme.typography.bodyMedium, color = Ink, maxLines = 1)
            Spacer(Modifier.height(4.dp))
            LinearProgressIndicator(
                progress = { percent / 100f },
                color = Brand,
                trackColor = Line,
                modifier = Modifier.fillMaxWidth().height(3.dp),
            )
        }
        Text("$percent%", fontSize = 11.sp, color = Text4)
    }
}
