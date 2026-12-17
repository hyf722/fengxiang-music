package com.shiyin.app.ui

import android.widget.Toast
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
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
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Favorite
import androidx.compose.material.icons.rounded.MusicNote
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import coil.compose.AsyncImage
import coil.request.ImageRequest
import com.shiyin.app.data.Api
import com.shiyin.app.data.FavoritesStore
import com.shiyin.app.data.HistoryStore
import com.shiyin.app.data.PlatformPlaylist
import com.shiyin.app.data.Playlists
import com.shiyin.app.data.Track
import com.shiyin.app.player.Playback
import com.shiyin.app.ui.theme.Brand
import com.shiyin.app.ui.theme.Ink
import com.shiyin.app.ui.theme.Line
import com.shiyin.app.ui.theme.Text3
import com.shiyin.app.ui.theme.Text4
import kotlinx.coroutines.launch

/**
 * 歌单页，照汽水 App「我的 → 歌单」的形态：
 *
 *   tab「歌单 / 历史播放」
 *   创建的歌单：我喜欢的音乐 + 本地歌单 + 平台歌单
 *   64dp 圆角封面 + 名称 + N 首的行式布局
 */
@Composable
fun LibraryScreen(
    onOpenDetail: (Route.Detail) -> Unit,
    onOpenLocal: (String) -> Unit,
) {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()

    val localLists by Playlists.items.collectAsState()
    val favourites by FavoritesStore.items.collectAsState()
    val loaded by FavoritesStore.loaded.collectAsState()
    val history by HistoryStore.items.collectAsState()

    var tab by remember { mutableIntStateOf(0) }
    var showCreate by remember { mutableStateOf(false) }
    var showImport by remember { mutableStateOf(false) }
    var showClearHistory by remember { mutableStateOf(false) }
    var draftName by remember { mutableStateOf("") }
    var draftUrl by remember { mutableStateOf("") }
    var importing by remember { mutableStateOf(false) }

    var sessions by remember { mutableStateOf<Set<String>>(emptySet()) }
    var playlists by remember { mutableStateOf<List<PlatformPlaylistItem>>(emptyList()) }
    var loadingPl by remember { mutableStateOf(true) }

    remember {
        Playlists.ensureLoaded(context)
        HistoryStore.ensureLoaded(context)
        true
    }

    LaunchedEffect(Unit) {
        FavoritesStore.refresh()
        loadingPl = true
        try {
            val bound = runCatching { Api.sessions() }.getOrNull()
                ?.filter { it in PROVIDERS }.orEmpty()
            sessions = bound.toSet()
            val all = mutableListOf<PlatformPlaylistItem>()
            bound.forEach { provider ->
                runCatching { Api.playlists(provider) }.getOrNull()?.forEach {
                    all += PlatformPlaylistItem(provider, it)
                }
            }
            playlists = all
        } finally {
            loadingPl = false
        }
    }

    Column(Modifier.fillMaxSize().background(MaterialTheme.colorScheme.background)) {
        Text(
            "歌单",
            fontSize = 23.sp,
            color = Ink,
            fontWeight = FontWeight.Bold,
            modifier = Modifier.padding(start = 16.dp, end = 16.dp, top = 14.dp, bottom = 6.dp),
        )

        Row(Modifier.padding(horizontal = 16.dp)) {
            LibraryTab("歌单", tab == 0) { tab = 0 }
            LibraryTab("历史播放", tab == 1) { tab = 1 }
        }

        if (tab == 0) {
            LazyColumn(contentPadding = PaddingValues(bottom = 24.dp)) {
                item {
                    Row(
                        Modifier.fillMaxWidth().padding(start = 16.dp, end = 16.dp, top = 12.dp, bottom = 2.dp),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Text(
                            "创建的歌单",
                            fontSize = 12.sp,
                            color = Text4,
                            modifier = Modifier.weight(1f),
                        )
                        Text(
                            "导入",
                            fontSize = 12.sp,
                            color = Ink,
                            modifier = Modifier
                                .clickable { draftUrl = ""; showImport = true }
                                .padding(horizontal = 8.dp, vertical = 6.dp),
                        )
                        Text(
                            "＋ 创建",
                            fontSize = 12.sp,
                            color = Ink,
                            modifier = Modifier
                                .clickable { draftName = ""; showCreate = true }
                                .padding(start = 4.dp, end = 4.dp, top = 6.dp, bottom = 6.dp),
                        )
                    }
                }

                item {
                    LibraryRow(
                        name = "我喜欢的音乐",
                        subtitle = if (!loaded) "加载中…" else "${favourites.size} 首",
                        cover = favourites.firstOrNull()?.cover,
                        tint = Color(0xFFFF5C7A),
                        icon = Icons.Rounded.Favorite,
                        heartBadge = favourites.isNotEmpty(),
                        onClick = {
                            if (favourites.isEmpty()) {
                                Toast.makeText(context, "还没有收藏的歌", Toast.LENGTH_SHORT).show()
                            } else {
                                onOpenDetail(
                                    Route.Detail(
                                        title = "我喜欢的音乐",
                                        subtitle = "${favourites.size} 首",
                                        cover = favourites.firstOrNull()?.cover.orEmpty(),
                                        tracks = favourites,
                                    ),
                                )
                            }
                        },
                    )
                }

                if (localLists.isEmpty()) {
                    item {
                        Text(
                            "还没有自己的歌单，点右上角「创建」新建，或「导入」粘一个分享链接。",
                            fontSize = 12.sp,
                            color = Text4,
                            modifier = Modifier.padding(horizontal = 16.dp, vertical = 10.dp),
                        )
                    }
                } else {
                    items(localLists, key = { "local-${it.id}" }) { p ->
                        LibraryRow(
                            name = p.name,
                            subtitle = "${p.tracks.size} 首",
                            cover = p.tracks.firstOrNull()?.cover,
                            tint = Brand,
                            icon = Icons.Rounded.MusicNote,
                            onClick = { onOpenLocal(p.id) },
                        )
                    }
                }

                item {
                    Column(Modifier.padding(start = 16.dp, end = 16.dp, top = 18.dp, bottom = 2.dp)) {
                        Text("平台歌单", fontSize = 12.sp, color = Text4)
                        Spacer(Modifier.height(2.dp))
                        Text(
                            if (sessions.isEmpty()) "还没有绑定平台账号"
                            else "来自 ${sessions.joinToString(" / ") { PROVIDER_LABEL[it] ?: it }}",
                            fontSize = 11.sp,
                            color = Text4.copy(alpha = 0.8f),
                        )
                    }
                }

                if (loadingPl) {
                    item {
                        Box(Modifier.fillMaxWidth().padding(24.dp), Alignment.Center) {
                            CircularProgressIndicator(Modifier.size(20.dp), color = Brand, strokeWidth = 2.dp)
                        }
                    }
                } else if (playlists.isEmpty()) {
                    item {
                        Text(
                            if (sessions.isEmpty()) {
                                "在「我的 → 绑定平台账号」扫码绑定后，这里的歌单会自动出现。"
                            } else {
                                "这些平台上还没有歌单。"
                            },
                            fontSize = 12.sp,
                            color = Text4,
                            modifier = Modifier.padding(horizontal = 16.dp, vertical = 10.dp),
                        )
                    }
                } else {
                    items(playlists, key = { "${it.provider}-${it.playlist.id}" }) { item ->
                        LibraryRow(
                            name = item.playlist.name,
                            subtitle = "${item.playlist.count} 首 · ${PROVIDER_LABEL[item.provider] ?: item.provider}",
                            cover = item.playlist.cover,
                            tint = Brand,
                            icon = Icons.Rounded.MusicNote,
                            onClick = {
                                scope.launch {
                                    val tracks = runCatching {
                                        Api.playlistTracks(item.provider, item.playlist.id)
                                    }.getOrNull()
                                    if (tracks.isNullOrEmpty()) {
                                        Toast.makeText(context, "歌单为空或读取失败", Toast.LENGTH_SHORT).show()
                                    } else {
                                        onOpenDetail(
                                            Route.Detail(
                                                title = item.playlist.name,
                                                subtitle = "${tracks.size} 首 · ${PROVIDER_LABEL[item.provider] ?: item.provider}",
                                                cover = item.playlist.cover,
                                                tracks = tracks,
                                            ),
                                        )
                                    }
                                }
                            },
                        )
                    }
                }
            }
        } else {
            HistoryTab(
                history = history,
                onPlay = { track, queue -> scope.launch { Playback.play(context, track, queue) } },
                onClear = { showClearHistory = true },
            )
        }
    }

    if (showCreate) {
        AlertDialog(
            onDismissRequest = { showCreate = false },
            title = { Text("新建歌单") },
            text = {
                OutlinedTextField(
                    value = draftName,
                    onValueChange = { draftName = it },
                    singleLine = true,
                    placeholder = { Text("歌单名", color = Text4) },
                    modifier = Modifier.fillMaxWidth(),
                )
            },
            confirmButton = {
                TextButton(onClick = {
                    val created = Playlists.create(context, draftName)
                    showCreate = false
                    onOpenLocal(created.id)
                }) { Text("创建", color = Brand) }
            },
            dismissButton = { TextButton(onClick = { showCreate = false }) { Text("取消", color = Text3) } },
        )
    }

    if (showImport) {
        AlertDialog(
            onDismissRequest = { if (!importing) showImport = false },
            title = { Text("导入歌单") },
            text = {
                Column {
                    OutlinedTextField(
                        value = draftUrl,
                        onValueChange = { draftUrl = it },
                        singleLine = true,
                        placeholder = { Text("粘贴分享链接", color = Text4) },
                        modifier = Modifier.fillMaxWidth(),
                    )
                    Spacer(Modifier.height(8.dp))
                    Text(
                        "支持汽水 / 网易云 / QQ音乐 / 酷我。汽水的链接导入就能直接播放，" +
                            "其它平台要靠播放时再去匹配音源。",
                        fontSize = 11.sp,
                        color = Text4,
                    )
                }
            },
            confirmButton = {
                TextButton(
                    enabled = !importing && draftUrl.isNotBlank(),
                    onClick = {
                        val url = draftUrl.trim()
                        scope.launch {
                            importing = true
                            runCatching { Api.importPlaylist(url) }
                                .onSuccess { (name, tracks) ->
                                    if (tracks.isEmpty()) {
                                        Toast.makeText(context, "这个歌单是空的", Toast.LENGTH_SHORT).show()
                                    } else {
                                        val created = Playlists.create(context, name, tracks)
                                        showImport = false
                                        onOpenLocal(created.id)
                                    }
                                }
                                .onFailure {
                                    Toast.makeText(context, "导入失败：${it.message}", Toast.LENGTH_LONG).show()
                                }
                            importing = false
                        }
                    },
                ) { Text(if (importing) "导入中…" else "导入", color = Brand) }
            },
            dismissButton = { TextButton(onClick = { showImport = false }) { Text("取消", color = Text3) } },
        )
    }

    if (showClearHistory) {
        AlertDialog(
            onDismissRequest = { showClearHistory = false },
            title = { Text("清空播放记录？") },
            text = { Text("只清本机的记录，不影响收藏和歌单。") },
            confirmButton = {
                TextButton(onClick = {
                    HistoryStore.clear(context)
                    showClearHistory = false
                }) { Text("清空", color = Brand) }
            },
            dismissButton = {
                TextButton(onClick = { showClearHistory = false }) { Text("取消", color = Text3) }
            },
        )
    }
}

@Composable
private fun LibraryTab(label: String, selected: Boolean, onClick: () -> Unit) {
    Column(
        Modifier
            .clickable(onClick = onClick)
            .padding(end = 22.dp, top = 2.dp, bottom = 6.dp),
        horizontalAlignment = Alignment.CenterHorizontally,
    ) {
        Text(
            label,
            fontSize = 15.sp,
            color = if (selected) Ink else Text4,
            fontWeight = if (selected) FontWeight.SemiBold else FontWeight.Normal,
        )
        Spacer(Modifier.height(6.dp))
        Box(
            Modifier
                .width(16.dp)
                .height(2.dp)
                .background(if (selected) Ink else Color.Transparent, RoundedCornerShape(1.dp)),
        )
    }
}

/** 歌单 / 收藏 / 平台的统一行：64dp 封面 + 名称 + 副标题 */
@Composable
private fun LibraryRow(
    name: String,
    subtitle: String,
    onClick: () -> Unit,
    cover: String? = null,
    tint: Color = Brand,
    icon: ImageVector = Icons.Rounded.MusicNote,
    heartBadge: Boolean = false,
) {
    val context = LocalContext.current
    Row(
        Modifier
            .fillMaxWidth()
            .clickable(onClick = onClick)
            .padding(horizontal = 16.dp, vertical = 8.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Box(
            Modifier
                .size(64.dp)
                .clip(RoundedCornerShape(12.dp))
                .background(tint.copy(alpha = 0.16f)),
            contentAlignment = Alignment.Center,
        ) {
            if (!cover.isNullOrBlank()) {
                AsyncImage(
                    model = ImageRequest.Builder(context)
                        .data(Api.imageUrl(cover))
                        .crossfade(true)
                        .build(),
                    contentDescription = null,
                    contentScale = ContentScale.Crop,
                    modifier = Modifier.fillMaxSize(),
                )
            } else {
                Icon(icon, contentDescription = null, tint = tint, modifier = Modifier.size(26.dp))
            }
            if (heartBadge) {
                Box(
                    Modifier
                        .align(Alignment.BottomStart)
                        .padding(4.dp)
                        .size(18.dp)
                        .clip(CircleShape)
                        .background(Color.White),
                    contentAlignment = Alignment.Center,
                ) {
                    Icon(
                        Icons.Rounded.Favorite,
                        contentDescription = null,
                        tint = Color(0xFFFF4D6A),
                        modifier = Modifier.size(11.dp),
                    )
                }
            }
        }
        Spacer(Modifier.width(14.dp))
        Column(Modifier.weight(1f)) {
            Text(
                name,
                fontSize = 17.sp,
                color = Ink,
                fontWeight = FontWeight.Medium,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis,
            )
            Spacer(Modifier.height(3.dp))
            Text(
                subtitle,
                fontSize = 12.sp,
                color = Text3,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis,
            )
        }
    }
}

@Composable
private fun HistoryTab(
    history: List<Track>,
    onPlay: (Track, List<Track>) -> Unit,
    onClear: () -> Unit,
) {
    Column(Modifier.fillMaxSize()) {
        Row(
            Modifier.fillMaxWidth().padding(start = 16.dp, end = 16.dp, top = 10.dp, bottom = 2.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Text(
                "最近播放 · ${history.size} 首",
                fontSize = 12.sp,
                color = Text4,
                modifier = Modifier.weight(1f),
            )
            if (history.isNotEmpty()) {
                Text(
                    "清空",
                    fontSize = 12.sp,
                    color = Text4,
                    modifier = Modifier
                        .clickable(onClick = onClear)
                        .padding(horizontal = 8.dp, vertical = 6.dp),
                )
            }
        }

        if (history.isEmpty()) {
            Box(Modifier.fillMaxSize(), Alignment.Center) {
                Text("还没有播放记录", color = Text4)
            }
            return@Column
        }

        LazyColumn(contentPadding = PaddingValues(bottom = 24.dp)) {
            items(history, key = { "h-${it.id}-${it.title}" }) { track ->
                HistoryRow(track) { onPlay(track, history) }
            }
        }
    }
}

@Composable
private fun HistoryRow(track: Track, onClick: () -> Unit) {
    val context = LocalContext.current
    Row(
        Modifier
            .fillMaxWidth()
            .clickable(onClick = onClick)
            .padding(horizontal = 16.dp, vertical = 8.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Box(
            Modifier
                .size(64.dp)
                .clip(RoundedCornerShape(12.dp))
                .background(Line),
            contentAlignment = Alignment.Center,
        ) {
            AsyncImage(
                model = ImageRequest.Builder(context)
                    .data(Api.imageUrl(track.cover))
                    .crossfade(true)
                    .build(),
                contentDescription = null,
                contentScale = ContentScale.Crop,
                modifier = Modifier.fillMaxSize(),
            )
        }
        Spacer(Modifier.width(14.dp))
        Column(Modifier.weight(1f)) {
            Text(
                track.title,
                fontSize = 16.sp,
                color = Ink,
                fontWeight = FontWeight.Medium,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis,
            )
            Spacer(Modifier.height(3.dp))
            Text(
                track.artists,
                fontSize = 12.sp,
                color = Text3,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis,
            )
        }
        Text(
            track.durationText,
            fontSize = 10.sp,
            color = Text4,
            modifier = Modifier.padding(start = 10.dp),
        )
    }
}

private data class PlatformPlaylistItem(val provider: String, val playlist: PlatformPlaylist)

private val PROVIDERS = listOf("wechat", "qq", "netease", "bilibili", "soda")
private val PROVIDER_LABEL = mapOf(
    "wechat" to "QQ音乐", "qq" to "QQ音乐", "netease" to "网易云", "bilibili" to "B站",
)
