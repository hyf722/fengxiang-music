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
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.Text
import androidx.compose.material3.rememberModalBottomSheetState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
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
import com.shiyin.app.data.Downloads
import com.shiyin.app.data.FavoritesStore
import com.shiyin.app.data.Track
import com.shiyin.app.player.Playback
import com.shiyin.app.player.PlayerHolder
import com.shiyin.app.ui.theme.Brand
import com.shiyin.app.ui.theme.Ink
import com.shiyin.app.ui.theme.Line
import com.shiyin.app.ui.theme.Text3
import com.shiyin.app.ui.theme.Text4
import kotlinx.coroutines.launch

/**
 * 歌单 / 榜单详情页。
 *
 * QQ 音乐的顺序是：顶部封面+标题+「播放全部」，下面是完整曲目列表。
 * 点单曲只播那一首（队列是整张列表），点「更多」弹菜单。
 */
@OptIn(androidx.compose.material3.ExperimentalMaterial3Api::class)
@Composable
fun DetailScreen(
    route: Route.Detail,
    onBack: () -> Unit,
) {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    var menuTrack by remember { mutableStateOf<Track?>(null) }
    val sheetState = rememberModalBottomSheetState()

    Column(Modifier.fillMaxSize().background(MaterialTheme.colorScheme.background)) {
        DetailTopBar(route.title, onBack)

        LazyColumn(contentPadding = androidx.compose.foundation.layout.PaddingValues(bottom = 20.dp)) {
            item {
                Row(
                    Modifier.padding(horizontal = 16.dp, vertical = 8.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    AsyncImage(
                        model = ImageRequest.Builder(context)
                            .data(Api.imageUrl(route.cover))
                            .crossfade(true)
                            .build(),
                        contentDescription = null,
                        contentScale = ContentScale.Crop,
                        modifier = Modifier
                            .size(104.dp)
                            .clip(RoundedCornerShape(12.dp))
                            .background(Line),
                    )
                    Spacer(Modifier.width(14.dp))
                    Column(Modifier.weight(1f)) {
                        Text(
                            route.title,
                            style = MaterialTheme.typography.titleLarge,
                            fontSize = 18.sp,
                            color = Ink,
                            maxLines = 2,
                            overflow = TextOverflow.Ellipsis,
                        )
                        Spacer(Modifier.height(6.dp))
                        Text(route.subtitle, style = MaterialTheme.typography.bodySmall, color = Text4)
                    }
                }
            }

            item {
                Box(Modifier.padding(horizontal = 16.dp, vertical = 10.dp)) {
                    PlayAllButton {
                        val first = route.tracks.firstOrNull() ?: return@PlayAllButton
                        scope.launch { Playback.play(context, first, route.tracks) }
                    }
                }
            }

        itemsIndexed(route.tracks, key = { i, t -> "$i-${t.id}-${t.title}" }) { index, track ->
                val resolving = Playback.isResolving(track.id)
                Box {
                    TrackRow(
                        index = index,
                        track = track,
                        showCover = false,
                        onPlay = {
                            if (!resolving) {
                                scope.launch { Playback.play(context, track, route.tracks) }
                            }
                        },
                        onMore = { menuTrack = track },
                    )
                    if (resolving) {
                        Box(
                            Modifier
                                .matchParentSize()
                                .padding(end = 56.dp),
                            contentAlignment = Alignment.CenterEnd,
                        ) {
                            CircularProgressIndicator(
                                Modifier.size(14.dp),
                                color = Brand,
                                strokeWidth = 1.5.dp,
                            )
                        }
                    }
                }
            }
        }
    }

    var addToTrack by remember { mutableStateOf<Track?>(null) }
    var versionTrack by remember { mutableStateOf<Track?>(null) }

    menuTrack?.let { track ->
        ModalBottomSheet(
            onDismissRequest = { menuTrack = null },
            sheetState = sheetState,
            containerColor = MaterialTheme.colorScheme.surface,
        ) {
            TrackMenu(
                track = track,
                isFav = FavoritesStore.isFavorite(track),
                isDownloaded = Downloads.isDownloaded(track.id),
                isDownloading = Downloads.isDownloading(track.id),
                onPlayNow = {
                    menuTrack = null
                    scope.launch { Playback.play(context, track, route.tracks) }
                },
                onPlayNext = {
                    PlayerHolder.insertNext(track)
                    menuTrack = null
                },
                onToggleFav = {
                    scope.launch { FavoritesStore.toggle(track) }
                    menuTrack = null
                },
                onDownload = {
                    Downloads.enqueue(context, track)
                    menuTrack = null
                },
                onAddToPlaylist = {
                    addToTrack = track
                    menuTrack = null
                },
                onSwitchVersion = {
                    versionTrack = track
                    menuTrack = null
                },
                onDismiss = { menuTrack = null },
            )
        }
    }

    addToTrack?.let { t ->
        AddToPlaylistSheet(track = t, onDismiss = { addToTrack = null })
    }

    versionTrack?.let { t ->
        VersionSheet(track = t, pool = route.tracks, onDismiss = { versionTrack = null })
    }
}

/** 长按/更多 弹出的操作菜单（QQ 音乐那套条目） */
@Composable
private fun TrackMenu(
    track: Track,
    isFav: Boolean,
    isDownloaded: Boolean,
    isDownloading: Boolean,
    onPlayNow: () -> Unit,
    onPlayNext: () -> Unit,
    onToggleFav: () -> Unit,
    onDownload: () -> Unit,
    onAddToPlaylist: () -> Unit,
    onSwitchVersion: () -> Unit,
    onDismiss: () -> Unit,
) {
    Column(Modifier.padding(bottom = 24.dp)) {
        Row(
            Modifier.padding(horizontal = 20.dp, vertical = 14.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Column(Modifier.weight(1f)) {
                Text(
                    track.title,
                    style = MaterialTheme.typography.titleSmall,
                    color = Ink,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                )
                Spacer(Modifier.height(3.dp))
                Text(track.artists, style = MaterialTheme.typography.bodySmall, color = Text4)
            }
        }
        MenuItem("立即播放", onPlayNow)
        MenuItem("下一首播放", onPlayNext)
        MenuItem(if (isFav) "取消收藏" else "收藏", onToggleFav)
        MenuItem("添加到歌单", onAddToPlaylist)
        MenuItem("切换版本", onSwitchVersion)
        MenuItem(
            when {
                isDownloaded -> "已下载到本地"
                isDownloading -> "正在下载…"
                else -> "下载到本地"
            },
            onDownload,
        )
    }
}

@Composable
private fun MenuItem(label: String, onClick: () -> Unit) {
    Row(
        Modifier
            .fillMaxWidth()
            .clickable(onClick = onClick)
            .padding(horizontal = 20.dp, vertical = 15.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Text(label, style = MaterialTheme.typography.bodyLarge, color = Ink)
    }
}
