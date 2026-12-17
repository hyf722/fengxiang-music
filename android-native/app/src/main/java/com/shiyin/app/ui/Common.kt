package com.shiyin.app.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.rounded.ArrowBack
import androidx.compose.material.icons.rounded.MoreVert
import androidx.compose.material.icons.rounded.Search
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import coil.compose.AsyncImage
import coil.request.ImageRequest
import com.shiyin.app.data.Api
import com.shiyin.app.data.Track
import com.shiyin.app.player.PlayerHolder
import com.shiyin.app.ui.theme.Brand
import com.shiyin.app.ui.theme.Ink
import com.shiyin.app.ui.theme.Line
import com.shiyin.app.ui.theme.OnBrand
import com.shiyin.app.ui.theme.Text3
import com.shiyin.app.ui.theme.Text4

/**
 * 搜索入口条。
 *
 * QQ 音乐把搜索放在顶部而不是底部标签——底部只留「发现/我的」。
 * 这里是一个假输入框，点它才进搜索页。
 */
@Composable
fun SearchEntryBar(onClick: () -> Unit) {
    Surface(color = MaterialTheme.colorScheme.background) {
        Row(
            Modifier
                .fillMaxWidth()
                .padding(horizontal = 14.dp, vertical = 10.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Row(
                Modifier
                    .weight(1f)
                    .height(38.dp)
                    .clip(RoundedCornerShape(999.dp))
                    .background(MaterialTheme.colorScheme.surface)
                    .clickable(onClick = onClick)
                    .padding(horizontal = 14.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Icon(Icons.Rounded.Search, null, tint = Text4, modifier = Modifier.size(18.dp))
                Spacer(Modifier.width(8.dp))
                Text("搜索歌曲、歌手", fontSize = 13.sp, color = Text4)
            }
        }
    }
}

/** 详情页顶栏：返回 + 标题 */
@Composable
fun DetailTopBar(title: String, onBack: () -> Unit) {
    Surface(color = MaterialTheme.colorScheme.background) {
        Row(
            Modifier
                .fillMaxWidth()
                .padding(horizontal = 6.dp, vertical = 6.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            IconButton(onClick = onBack) {
                Icon(Icons.AutoMirrored.Rounded.ArrowBack, contentDescription = "返回", tint = Ink)
            }
            Text(
                title,
                style = MaterialTheme.typography.titleMedium,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis,
                modifier = Modifier.weight(1f),
            )
            Spacer(Modifier.width(44.dp))
        }
    }
}

/**
 * 曲目行。
 *
 * QQ 音乐列表的形态：序号/封面 + 歌名 + 歌手 + 时长 + 「更多」。
 * 点整行播放，点「更多」弹底部菜单。
 */
@Composable
fun TrackRow(
    index: Int,
    track: Track,
    showCover: Boolean,
    onPlay: () -> Unit,
    onMore: () -> Unit,
) {
    val context = LocalContext.current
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
            .background(if (active) Brand.copy(alpha = 0.10f) else Color.Transparent)
            .clickable(onClick = onPlay)
            .padding(horizontal = 14.dp, vertical = 9.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        if (showCover) {
            AsyncImage(
                model = ImageRequest.Builder(context)
                    .data(Api.imageUrl(track.cover))
                    .crossfade(true)
                    .build(),
                contentDescription = null,
                contentScale = ContentScale.Crop,
                modifier = Modifier
                    .size(42.dp)
                    .clip(RoundedCornerShape(7.dp))
                    .background(Line),
            )
            Spacer(Modifier.width(11.dp))
        } else {
            Text(
                when {
                    active && playing -> "❚❚"
                    active -> "▶"
                    else -> "${index + 1}"
                },
                fontSize = 12.sp,
                color = if (active || index < 3) Brand else Text4,
                fontWeight = if (active || index < 3) FontWeight.Bold else FontWeight.Normal,
                modifier = Modifier.width(24.dp),
            )
            Spacer(Modifier.width(6.dp))
        }

        androidx.compose.foundation.layout.Column(Modifier.weight(1f)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text(
                    track.title,
                    style = MaterialTheme.typography.bodyLarge,
                    color = if (active) Brand else Ink,
                    fontWeight = FontWeight.Medium,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                    modifier = Modifier.weight(1f, fill = false),
                )
                if (track.lossless) {
                    Spacer(Modifier.width(5.dp))
                    Text(
                        "SQ",
                        fontSize = 8.5.sp,
                        color = Brand,
                        fontWeight = FontWeight.Bold,
                        modifier = Modifier
                            .background(Brand.copy(alpha = 0.13f), RoundedCornerShape(3.dp))
                            .padding(horizontal = 3.5.dp, vertical = 1.dp),
                    )
                }
            }
            Spacer(Modifier.height(2.dp))
            Text(
                track.artists,
                style = MaterialTheme.typography.bodySmall,
                color = Text3,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis,
            )
        }

        Text(
            track.durationText,
            style = MaterialTheme.typography.labelSmall,
            color = Text4,
            modifier = Modifier.padding(horizontal = 6.dp),
        )
        IconButton(onClick = onMore, modifier = Modifier.size(32.dp)) {
            Icon(Icons.Rounded.MoreVert, "更多", tint = Text4, modifier = Modifier.size(18.dp))
        }
    }
}

/** 通用的「播放全部」胶囊按钮 */
@Composable
fun PlayAllButton(onClick: () -> Unit) {
    Row(
        Modifier
            .clip(RoundedCornerShape(999.dp))
            .background(Brand)
            .clickable(onClick = onClick)
            .padding(horizontal = 22.dp, vertical = 10.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.Center,
    ) {
        Text("▶", fontSize = 11.sp, color = OnBrand)
        Spacer(Modifier.width(6.dp))
        Text("播放全部", fontSize = 14.sp, color = OnBrand, fontWeight = FontWeight.Medium)
    }
}
