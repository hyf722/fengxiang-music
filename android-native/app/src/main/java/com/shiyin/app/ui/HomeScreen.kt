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
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.grid.GridCells
import androidx.compose.foundation.lazy.grid.GridItemSpan
import androidx.compose.foundation.lazy.grid.LazyVerticalGrid
import androidx.compose.foundation.lazy.grid.itemsIndexed as gridItemsIndexed
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Refresh
import androidx.compose.material.icons.rounded.Search
import androidx.compose.material.ExperimentalMaterialApi
import androidx.compose.material.pullrefresh.PullRefreshIndicator
import androidx.compose.material.pullrefresh.pullRefresh
import androidx.compose.material.pullrefresh.rememberPullRefreshState
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.Icon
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
import androidx.compose.ui.graphics.Brush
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
import com.shiyin.app.data.DiscoverData
import com.shiyin.app.data.HistoryStore
import com.shiyin.app.data.SodaCard
import com.shiyin.app.player.Playback
import com.shiyin.app.player.PlayerHolder
import com.shiyin.app.ui.theme.Brand
import com.shiyin.app.ui.theme.Ink
import com.shiyin.app.ui.theme.Text3
import com.shiyin.app.ui.theme.Text4
import kotlinx.coroutines.launch

/**
 * 发现页，按汽水音乐 App 的形态重做：
 *   顶部搜索框 → 两列大卡片（封面 + 底部渐变 + 标题/副标题）→ 最近播放横条
 *
 * 卡片内容来自汽水的发现页（免签名接口），点开先拉曲目再进详情，
 * 播放交给多源匹配。
 */
@OptIn(ExperimentalMaterialApi::class)
@Composable
fun HomeScreen(
    onOpenSearch: () -> Unit,
    onOpenDetail: (Route.Detail) -> Unit,
    onSearchKeyword: (String) -> Unit = {},
    onOpenHiRes: () -> Unit = {},
) {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    var data by remember { mutableStateOf<DiscoverData?>(null) }
    var error by remember { mutableStateOf<String?>(null) }
    var opening by remember { mutableStateOf<String?>(null) }
    var refreshing by remember { mutableStateOf(false) }
    val history by HistoryStore.items.collectAsState()

    remember { HistoryStore.ensureLoaded(context); true }

    LaunchedEffect(Unit) {
        data = try {
            Api.discover()
        } catch (e: Exception) {
            error = e.message
            null
        }
    }

    fun refreshCards() {
        if (refreshing) return
        scope.launch {
            refreshing = true
            try {
                val fresh = Api.discover(refresh = true)
                val oldIds = data?.sodaCards?.map { it.id }?.toSet().orEmpty()
                val newIds = fresh.sodaCards.map { it.id }.toSet()
                // 上游短时间内可能还是同一批；至少换个顺序，别让按钮看起来没反应
                data = if (fresh.sodaCards.size > 1 && oldIds == newIds) {
                    fresh.copy(sodaCards = fresh.sodaCards.shuffled())
                } else {
                    fresh
                }
            } catch (e: Exception) {
                Toast.makeText(context, "换一批失败：${e.message}", Toast.LENGTH_SHORT).show()
            } finally {
                refreshing = false
            }
        }
    }

    val pullRefreshState = rememberPullRefreshState(
        refreshing = refreshing,
        onRefresh = { refreshCards() },
    )

    fun openCard(card: SodaCard) {
        if (opening != null) return
        scope.launch {
            val cardKey = "${card.provider}:${card.id}"
            opening = cardKey
            try {
                val tracks = if (card.provider == "netease") {
                    Api.publicPlaylist("netease", card.id)
                } else {
                    Api.sodaRadio(card.id)
                }
                if (tracks.isEmpty()) PlayerHolder.onError?.invoke("这个推荐暂时没有曲目")
                else onOpenDetail(
                    Route.Detail(
                        title = card.title,
                        subtitle = card.desc.ifBlank { "${tracks.size} 首" },
                        cover = card.cover,
                        tracks = tracks,
                    ),
                )
            } catch (e: Exception) {
                PlayerHolder.onError?.invoke(e.message ?: "打开失败")
            } finally {
                opening = null
            }
        }
    }

    val d = data
    if (d == null) {
        Box(Modifier.fillMaxSize().background(MaterialTheme.colorScheme.background), Alignment.Center) {
            if (error != null) Text(error!!, color = MaterialTheme.colorScheme.error)
            else CircularProgressIndicator(color = Brand)
        }
        return
    }

    val cards = d.sodaCards
    val recent = history.take(10)

    Box(
        Modifier
            .fillMaxSize()
            .background(MaterialTheme.colorScheme.background)
            .pullRefresh(pullRefreshState),
    ) {
        LazyVerticalGrid(
            columns = GridCells.Fixed(2),
            modifier = Modifier.fillMaxSize(),
            contentPadding = PaddingValues(start = 14.dp, end = 14.dp, bottom = 24.dp),
            horizontalArrangement = Arrangement.spacedBy(11.dp),
            verticalArrangement = Arrangement.spacedBy(11.dp),
        ) {
        // 搜索框
        item(span = { GridItemSpan(maxLineSpan) }) {
            Row(
                Modifier
                    .fillMaxWidth()
                    .padding(top = 8.dp, bottom = 4.dp)
                    .clip(RoundedCornerShape(999.dp))
                    .background(MaterialTheme.colorScheme.surface)
                    .clickable { onOpenSearch() }
                    .padding(horizontal = 14.dp, vertical = 11.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Icon(Icons.Rounded.Search, contentDescription = null, tint = Text4, modifier = Modifier.size(18.dp))
                Spacer(Modifier.width(8.dp))
                Text("搜索歌曲、歌手", fontSize = 14.sp, color = Text4)
            }
        }

        // 高规格在线音乐入口：直达严格文件头校验的 Hi-Res 搜索，不混入普通搜索流程。
        item(span = { GridItemSpan(maxLineSpan) }) {
            Row(
                Modifier
                    .fillMaxWidth()
                    .padding(top = 8.dp)
                    .clip(RoundedCornerShape(14.dp))
                    .background(Color(0xFF2B2419))
                    .clickable { onOpenHiRes() }
                    .padding(horizontal = 14.dp, vertical = 12.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Column(Modifier.weight(1f)) {
                    Text("HIGH-RES ONLINE", fontSize = 9.sp, color = Color(0xFFE0B46D), fontWeight = FontWeight.Bold)
                    Text(
                        "高规格在线音乐",
                        fontSize = 16.sp,
                        color = Ink,
                        fontWeight = FontWeight.SemiBold,
                        modifier = Modifier.padding(top = 3.dp),
                    )
                    Text(
                        "真无损 / Hi-Res · 读取真实音频头校验",
                        fontSize = 11.sp,
                        color = Text3,
                        modifier = Modifier.padding(top = 2.dp),
                    )
                }
                Text(
                    "进入 ›",
                    fontSize = 12.sp,
                    color = Color(0xFF1B1408),
                    fontWeight = FontWeight.SemiBold,
                    modifier = Modifier
                        .background(Color(0xFFD9A44E), RoundedCornerShape(999.dp))
                        .padding(horizontal = 11.dp, vertical = 6.dp),
                )
            }
        }

        // 横条：最近播放
        if (recent.isNotEmpty()) {
            item(span = { GridItemSpan(maxLineSpan) }) {
                Column {
                    Text(
                        "最近播放",
                        fontSize = 15.sp,
                        color = Ink,
                        fontWeight = FontWeight.SemiBold,
                        modifier = Modifier.padding(top = 10.dp, bottom = 2.dp),
                    )
                    LazyRow(
                        horizontalArrangement = Arrangement.spacedBy(10.dp),
                        contentPadding = PaddingValues(vertical = 6.dp),
                    ) {
                        items(recent, key = { "h-${it.id}" }) { tr ->
                            Column(
                                Modifier.width(84.dp).clickable {
                                    scope.launch { Playback.play(context, tr, recent) }
                                },
                            ) {
                                AsyncImage(
                                    model = ImageRequest.Builder(context).data(Api.imageUrl(tr.cover)).crossfade(true).build(),
                                    contentDescription = null,
                                    contentScale = ContentScale.Crop,
                                    modifier = Modifier.size(84.dp).clip(RoundedCornerShape(10.dp))
                                        .background(MaterialTheme.colorScheme.surface),
                                )
                                Spacer(Modifier.height(5.dp))
                                Text(tr.title, fontSize = 11.5.sp, color = Text3, maxLines = 1, overflow = TextOverflow.Ellipsis)
                            }
                        }
                    }
                }
            }
        }

        item(span = { GridItemSpan(maxLineSpan) }) {
            Row(
                Modifier.fillMaxWidth().padding(top = 14.dp, bottom = 2.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Text(
                    "为你推荐",
                    fontSize = 19.sp,
                    color = Ink,
                    fontWeight = FontWeight.SemiBold,
                    modifier = Modifier.weight(1f),
                )
                Row(
                    Modifier
                        .clip(RoundedCornerShape(999.dp))
                        .clickable(enabled = !refreshing) { refreshCards() }
                        .padding(horizontal = 8.dp, vertical = 5.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Icon(
                        Icons.Rounded.Refresh,
                        contentDescription = null,
                        tint = Text4,
                        modifier = Modifier.size(14.dp),
                    )
                    Spacer(Modifier.width(4.dp))
                    Text(
                        if (refreshing) "换一批中…" else "换一批",
                        fontSize = 12.sp,
                        color = Text4,
                    )
                }
            }
        }

        // 两列大卡片
        gridItemsIndexed(cards, key = { index, card -> "$index-${card.provider}-${card.id}" }) { _, card ->
            SodaTile(card, loading = opening == "${card.provider}:${card.id}") { openCard(card) }
        }
    }
        PullRefreshIndicator(
            refreshing = refreshing,
            state = pullRefreshState,
            modifier = Modifier.align(Alignment.TopCenter),
            backgroundColor = MaterialTheme.colorScheme.surface,
            contentColor = Brand,
        )
    }
}

/** 汽水那种大卡片：封面铺满 + 底部深色渐变 + 大字标题 */
@Composable
private fun SodaTile(card: SodaCard, loading: Boolean, onClick: () -> Unit) {
    Box(
        Modifier
            .fillMaxWidth()
            .aspectRatio(0.86f)
            .clip(RoundedCornerShape(14.dp))
            .background(MaterialTheme.colorScheme.surface)
            .clickable(onClick = onClick),
    ) {
        AsyncImage(
            model = ImageRequest.Builder(LocalContext.current)
                .data(Api.imageUrl(card.cover))
                .crossfade(true)
                .build(),
            contentDescription = null,
            contentScale = ContentScale.Crop,
            modifier = Modifier.fillMaxSize(),
        )
        // 底部渐变，保证白字在任何封面上都读得清
        Box(
            Modifier
                .fillMaxSize()
                .background(
                    Brush.verticalGradient(
                        0.45f to Color.Transparent,
                        1f to Color.Black.copy(alpha = 0.78f),
                    ),
                ),
        )
        Column(
            Modifier.align(Alignment.BottomStart).padding(12.dp),
        ) {
            Text(
                card.title,
                fontSize = 17.sp,
                color = Color.White,
                fontWeight = FontWeight.SemiBold,
                maxLines = 2,
                overflow = TextOverflow.Ellipsis,
            )
            if (card.desc.isNotBlank()) {
                Spacer(Modifier.height(3.dp))
                Text(
                    card.desc,
                    fontSize = 11.5.sp,
                    color = Color.White.copy(alpha = 0.72f),
                    maxLines = 2,
                    overflow = TextOverflow.Ellipsis,
                )
            }
        }
        if (loading) {
            Box(Modifier.fillMaxSize().background(Color.Black.copy(alpha = 0.45f)), Alignment.Center) {
                CircularProgressIndicator(color = Brand, strokeWidth = 2.dp, modifier = Modifier.size(22.dp))
            }
        }
    }
}
