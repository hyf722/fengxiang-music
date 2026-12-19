package com.shiyin.app.ui

import android.content.Context
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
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
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.rounded.ArrowBack
import androidx.compose.material.icons.rounded.Close
import androidx.compose.material.icons.rounded.Search
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.Switch
import androidx.compose.material3.SwitchDefaults
import androidx.compose.material3.Text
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
import androidx.compose.ui.platform.LocalSoftwareKeyboardController
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import coil.compose.AsyncImage
import coil.request.ImageRequest
import com.shiyin.app.data.Api
import com.shiyin.app.data.Track
import com.shiyin.app.data.Versions
import com.shiyin.app.player.Playback
import com.shiyin.app.ui.theme.Brand
import com.shiyin.app.ui.theme.Ink
import com.shiyin.app.ui.theme.Line
import com.shiyin.app.ui.theme.OnBrand
import com.shiyin.app.ui.theme.Surface
import com.shiyin.app.ui.theme.Text3
import com.shiyin.app.ui.theme.Text4
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch

/** 结果筛选：全部 / 只看无损 / 按音源分组 */
enum class SearchFilter(val label: String) {
    All("全部"),
    Lossless("无损"),
    HiRes("Hi-Res"),
    BySource("按音源"),
}

/** 结果排序。无损优先和网页端一致，同档保持后端顺序 */
enum class SearchSort(val label: String) {
    Default("默认排序"),
    Lossless("无损优先"),
    Duration("时长短→长"),
}

/** 搜索/点播音质偏好；与 Web、Windows 端及服务端 quality 参数一致。 */
enum class AudioQualityPref(val key: String, val label: String) {
    Smart("smart", "智能"),
    High("high", "音质优先"),
    Lossless("lossless", "仅无损"),
    Hires("hires", "仅 Hi-Res"),
}

private const val PREFS = "shiyin_native"
private const val KEY_HISTORY = "searchHistory"
private const val KEY_MORE = "moreSources"
private const val HISTORY_MAX = 12

private fun loadHistory(ctx: Context): List<String> {
    val raw = ctx.getSharedPreferences(PREFS, Context.MODE_PRIVATE).getString(KEY_HISTORY, "").orEmpty()
    return raw.split("\n").filter { it.isNotBlank() }
}

private fun saveHistory(ctx: Context, list: List<String>) {
    ctx.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
        .edit().putString(KEY_HISTORY, list.take(HISTORY_MAX).joinToString("\n")).apply()
}

@Composable
fun SearchScreen(initialKeyword: String = "", onBack: () -> Unit) {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    val keyboard = LocalSoftwareKeyboardController.current
    val prefs = remember { context.getSharedPreferences(PREFS, Context.MODE_PRIVATE) }

    var keyword by remember { mutableStateOf("") }
    var results by remember { mutableStateOf<List<Track>>(emptyList()) }
    var searching by remember { mutableStateOf(false) }
    var searched by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf<String?>(null) }
    /** 后端的 got 计数：边搜边显示「已找到 N 首」 */
    var got by remember { mutableStateOf(0) }

    var filter by remember { mutableStateOf(SearchFilter.All) }
    var sort by remember { mutableStateOf(SearchSort.Default) }
    var audioQuality by remember {
        mutableStateOf(AudioQualityPref.entries.firstOrNull { it.key == Api.qualityMode } ?: AudioQualityPref.Smart)
    }
    var qualityOpen by remember { mutableStateOf(false) }
    var moreSources by remember { mutableStateOf(prefs.getBoolean(KEY_MORE, false)) }
    var history by remember { mutableStateOf(loadHistory(context)) }
    var sortOpen by remember { mutableStateOf(false) }
    var versionTarget by remember { mutableStateOf<Track?>(null) }

    fun rememberKeyword(q: String) {
        val next = (listOf(q) + history.filter { it != q }).take(HISTORY_MAX)
        history = next
        saveHistory(context, next)
    }

    fun runSearch(raw: String, mode: AudioQualityPref = audioQuality) {
        val q = raw.trim()
        if (q.isEmpty() || searching) return
        audioQuality = mode
        Api.setQuality(mode.key)
        keyword = q
        keyboard?.hide()
        rememberKeyword(q)
        scope.launch {
            searching = true
            error = null
            searched = true
            results = emptyList()
            got = 0
            try {
                val token = Api.startSearch(q, moreSources, mode.key)
                // 后端是异步任务：先 202 再轮询。202 里已经带回了跑完的那部分，
                // 每轮都刷进列表，不用干等到全部结束（全量常要十几秒）。
                var done = false
                var tries = 0
                while (!done && tries < 80) {
                    delay(350)
                    val p = Api.searchPoll(token)
                    tries++
                    done = p.done
                    got = p.got
                    if (p.tracks.isNotEmpty()) results = p.tracks
                }
                if (!done) error = "搜索超时，换个词试试"
                else if (results.isEmpty()) error = "没有找到结果"
            } catch (e: Exception) {
                error = e.message
            } finally {
                searching = false
            }
        }
    }

    // 从发现页「热门歌手」点进来时，直接把词填上并开搜
    LaunchedEffect(Unit) {
        if (initialKeyword.isNotBlank()) {
            keyword = initialKeyword
            runSearch(initialKeyword)
        }
    }

    // 筛选 + 排序：纯前端计算，不重新请求
    val shown = remember(results, filter, sort) {
        var list = results
        if (filter == SearchFilter.Lossless) list = list.filter { it.lossless }
        else if (filter == SearchFilter.HiRes) list = list.filter { it.hiRes }
        when (sort) {
            SearchSort.Default -> list
            SearchSort.Lossless -> list.sortedByDescending { if (it.qualityRank > 0) it.qualityRank else if (it.lossless) 1 else 0 }
            SearchSort.Duration -> list.sortedBy { it.duration }
        }
    }
    val groups = remember(shown, filter) {
        if (filter != SearchFilter.BySource) emptyList()
        else shown.groupBy { it.sourceLabel.ifBlank { "其它" } }.entries.sortedByDescending { it.value.size }
    }
    val losslessCount = remember(results) { results.count { it.lossless } }
    val hiResCount = remember(results) { results.count { it.hiRes } }

    // 每首歌有几个版本（同一首歌的 Live/伴奏等），预先算好避免每行重复扫全表
    val versionCounts = remember(shown) {
        shown.associate { a ->
            a.id to shown.count { b -> b.id == a.id || Versions.isVersionOf(a, b) }
        }
    }

    Column(Modifier.fillMaxSize().background(MaterialTheme.colorScheme.background)) {
        Row(
            Modifier.fillMaxWidth().padding(start = 4.dp, top = 4.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            IconButton(onClick = onBack) {
                Icon(Icons.AutoMirrored.Rounded.ArrowBack, contentDescription = "返回", tint = Ink)
            }
        }

        OutlinedTextField(
            value = keyword,
            onValueChange = { keyword = it },
            placeholder = { Text("搜索歌曲、歌手", color = Text4) },
            leadingIcon = { Icon(Icons.Rounded.Search, null, tint = Text4) },
            trailingIcon = {
                if (keyword.isNotEmpty()) {
                    IconButton(onClick = { keyword = "" }) {
                        Icon(Icons.Rounded.Close, contentDescription = "清空", tint = Text4)
                    }
                }
            },
            singleLine = true,
            keyboardOptions = KeyboardOptions(imeAction = ImeAction.Search),
            keyboardActions = KeyboardActions(onSearch = { runSearch(keyword) }),
            shape = RoundedCornerShape(999.dp),
            colors = OutlinedTextFieldDefaults.colors(
                focusedBorderColor = Brand,
                unfocusedBorderColor = Line,
                focusedContainerColor = MaterialTheme.colorScheme.surface,
                unfocusedContainerColor = MaterialTheme.colorScheme.surface,
            ),
            modifier = Modifier
                .fillMaxWidth()
                .padding(horizontal = 16.dp, vertical = 8.dp),
        )

        // 音质偏好：改了之后用当前关键词立即重搜；点播补源/歌单匹配也会读取同一个 Api.qualityMode。
        Row(
            Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 2.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Box {
                FilterPill("音质：${audioQuality.label} ▾", audioQuality != AudioQualityPref.Smart) {
                    qualityOpen = true
                }
                DropdownMenu(expanded = qualityOpen, onDismissRequest = { qualityOpen = false }) {
                    AudioQualityPref.entries.forEach { q ->
                        DropdownMenuItem(
                            text = { Text(q.label, color = if (q == audioQuality) Brand else Ink) },
                            onClick = {
                                qualityOpen = false
                                Api.setQuality(q.key)
                                audioQuality = q
                                if (keyword.isNotBlank() && !searching) runSearch(keyword, q)
                                else if (searching) error = "音质偏好已保存，当前搜索结束后再搜一次生效"
                            },
                        )
                    }
                }
            }
            Spacer(Modifier.width(8.dp))
            Text(
                when (audioQuality) {
                    AudioQualityPref.Hires -> "只显示通过文件头校验、高于 CD 规格的 Hi-Res"
                    AudioQualityPref.Lossless -> "只显示通过文件头校验的真无损"
                    AudioQualityPref.High -> "等各源返回后实测规格，选最高音质"
                    AudioQualityPref.Smart -> "自动避开假无损，速度优先"
                },
                fontSize = 10.sp, color = Text4, maxLines = 2, overflow = TextOverflow.Ellipsis,
                modifier = Modifier.weight(1f),
            )
        }

        // 筛选条：有结果才显示，和网页端一致
        if (results.isNotEmpty()) {
            Row(
                Modifier
                    .fillMaxWidth()
                    .horizontalScroll(rememberScrollState())
                    .padding(horizontal = 16.dp, vertical = 6.dp),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                FilterPill("全部 ${results.size}", filter == SearchFilter.All) {
                    filter = SearchFilter.All
                }
                FilterPill("无损 $losslessCount", filter == SearchFilter.Lossless) {
                    filter = SearchFilter.Lossless
                }
                FilterPill("Hi-Res $hiResCount", filter == SearchFilter.HiRes) {
                    filter = SearchFilter.HiRes
                }
                FilterPill("按音源", filter == SearchFilter.BySource) {
                    filter = SearchFilter.BySource
                }
                Box {
                    FilterPill("${sort.label} ▾", sort != SearchSort.Default) { sortOpen = true }
                    DropdownMenu(expanded = sortOpen, onDismissRequest = { sortOpen = false }) {
                        SearchSort.entries.forEach { s ->
                            DropdownMenuItem(
                                text = { Text(s.label, color = if (s == sort) Brand else Ink) },
                                onClick = { sort = s; sortOpen = false },
                            )
                        }
                    }
                }
            }
        }

        // 一条还没回来时才占满屏；已经有结果就让列表直接出来
        if (searching && results.isEmpty()) {
            Box(Modifier.fillMaxWidth().padding(top = 40.dp), Alignment.Center) {
                Column(horizontalAlignment = Alignment.CenterHorizontally) {
                    CircularProgressIndicator(Modifier.size(24.dp), color = Brand, strokeWidth = 2.dp)
                    Spacer(Modifier.height(10.dp))
                    Text(
                        if (got > 0) "已找到 $got 首，继续搜索…" else "同时在多个音源里找…",
                        style = MaterialTheme.typography.bodySmall,
                        color = Text3,
                    )
                }
            }
            return@Column
        }

        if (shown.isNotEmpty()) {
            LazyColumn(Modifier.fillMaxSize()) {
                if (searching) {
                    item {
                        Row(
                            Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 8.dp),
                            verticalAlignment = Alignment.CenterVertically,
                        ) {
                            CircularProgressIndicator(Modifier.size(12.dp), color = Brand, strokeWidth = 1.5.dp)
                            Spacer(Modifier.width(8.dp))
                            Text(
                                if (got > 0) "已找到 $got 首，还在搜…" else "还在搜…",
                                style = MaterialTheme.typography.labelSmall,
                                color = Text4,
                            )
                        }
                    }
                }

                if (filter == SearchFilter.BySource) {
                    groups.forEach { (label, list) ->
                        item(key = "g-$label") {
                            Text(
                                "$label · ${list.size} 首",
                                fontSize = 12.sp,
                                color = Text4,
                                modifier = Modifier.padding(start = 16.dp, top = 14.dp, bottom = 4.dp),
                            )
                        }
                        itemsIndexed(list) { index, track ->
                            ResultRow(
                                track = track,
                                versionCount = versionCounts[track.id] ?: 1,
                                onOpenVersions = { versionTarget = track },
                                onClick = { scope.launch { Playback.play(context, track, shown) } },
                            )
                            if (index < list.size - 1) DividerRow()
                        }
                    }
                } else {
                    itemsIndexed(shown) { index, track ->
                        ResultRow(
                            track = track,
                            versionCount = versionCounts[track.id] ?: 1,
                            onOpenVersions = { versionTarget = track },
                            onClick = { scope.launch { Playback.play(context, track, shown) } },
                        )
                        if (index < shown.size - 1) DividerRow()
                    }
                }

                // 搜索已经结束：底部给个「更多音源」开关，和网页端一致
                if (!searching && searched) {
                    item {
                        Row(
                            Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 16.dp),
                            verticalAlignment = Alignment.CenterVertically,
                        ) {
                            Column(Modifier.weight(1f)) {
                                Text("更多音源", style = MaterialTheme.typography.bodyMedium, color = Ink)
                                Spacer(Modifier.height(2.dp))
                                Text(
                                    "再并上 5 个第三方站，结果更全但会慢一点",
                                    style = MaterialTheme.typography.labelSmall,
                                    color = Text4,
                                )
                            }
                            Switch(
                                checked = moreSources,
                                onCheckedChange = {
                                    moreSources = it
                                    prefs.edit().putBoolean(KEY_MORE, it).apply()
                                    runSearch(keyword)
                                },
                                colors = SwitchDefaults.colors(
                                    checkedThumbColor = OnBrand,
                                    checkedTrackColor = Brand,
                                    uncheckedThumbColor = Text3,
                                    uncheckedTrackColor = Surface,
                                ),
                            )
                        }
                    }
                }
            }
        } else if (searched && !searching) {
            Box(Modifier.fillMaxWidth().padding(top = 50.dp), Alignment.Center) {
                Text(
                    error ?: if (filter == SearchFilter.Lossless) "这次没有无损结果，切到「全部」看看" else "没有结果",
                    style = MaterialTheme.typography.bodyMedium,
                    color = Text3,
                )
            }
        } else {
            // 还没搜过：给历史词
            Column(Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 18.dp)) {
                if (history.isNotEmpty()) {
                    Row(
                        Modifier.fillMaxWidth(),
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.SpaceBetween,
                    ) {
                        Text("搜索历史", style = MaterialTheme.typography.bodyMedium, color = Ink)
                        Text(
                            "清空",
                            fontSize = 12.sp,
                            color = Text4,
                            modifier = Modifier.clickable {
                                history = emptyList()
                                saveHistory(context, emptyList())
                            },
                        )
                    }
                    Spacer(Modifier.height(12.dp))
                    Row(
                        Modifier.horizontalScroll(rememberScrollState()),
                        horizontalArrangement = Arrangement.spacedBy(8.dp),
                    ) {
                        history.forEach { h ->
                            FilterPill(h, false) { runSearch(h) }
                        }
                    }
                } else {
                    Box(Modifier.fillMaxWidth().padding(top = 40.dp), Alignment.Center) {
                        Column(horizontalAlignment = Alignment.CenterHorizontally) {
                            Text("输入歌名或歌手名", style = MaterialTheme.typography.bodyMedium, color = Text4)
                            Spacer(Modifier.height(6.dp))
                            Text("会同时搜索多个免费音源", style = MaterialTheme.typography.labelSmall, color = Text4)
                        }
                    }
                }
            }
        }
    }

    versionTarget?.let { t ->
        VersionSheet(track = t, pool = shown, onDismiss = { versionTarget = null })
    }
}

/** 胶囊按钮：选中时用品牌绿 + 深色字（亮绿底上白字看不清） */
@Composable
private fun FilterPill(label: String, on: Boolean, onClick: () -> Unit) {
    Text(
        label,
        fontSize = 12.5.sp,
        color = if (on) OnBrand else Text3,
        fontWeight = if (on) FontWeight.Medium else FontWeight.Normal,
        maxLines = 1,
        modifier = Modifier
            .clip(RoundedCornerShape(999.dp))
            .background(if (on) Brand else Surface)
            .clickable(onClick = onClick)
            .padding(horizontal = 14.dp, vertical = 7.dp),
    )
}

@Composable
private fun ResultRow(
    track: Track,
    versionCount: Int,
    onOpenVersions: () -> Unit,
    onClick: () -> Unit,
) {
    val resolving = Playback.isResolving(track.id)
    Row(
        Modifier
            .fillMaxWidth()
            .clickable(enabled = !resolving, onClick = onClick)
            .padding(horizontal = 16.dp, vertical = 10.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        AsyncImage(
            model = ImageRequest.Builder(LocalContext.current)
                .data(Api.imageUrl(track.cover))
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
                    track.title,
                    style = MaterialTheme.typography.bodyLarge,
                    color = Ink,
                    fontWeight = FontWeight.Medium,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                    modifier = Modifier.weight(1f, fill = false),
                )
                if (track.hiRes || track.lossless || track.losslessVerified) {
                    Spacer(Modifier.width(6.dp))
                    Text(
                        when {
                            track.hiRes -> "Hi-Res"
                            track.losslessVerified -> "SQ"
                            else -> "SQ?"
                        },
                        fontSize = 9.sp,
                        color = Brand,
                        fontWeight = FontWeight.Bold,
                        modifier = Modifier
                            .background(Brand.copy(alpha = 0.12f), RoundedCornerShape(3.dp))
                            .padding(horizontal = 4.dp, vertical = 1.dp),
                    )
                }
                // 同一首歌有别的版本时给个入口
                if (versionCount > 1) {
                    Spacer(Modifier.width(6.dp))
                    Text(
                        "$versionCount 版",
                        fontSize = 9.sp,
                        color = Text3,
                        modifier = Modifier
                            .background(Line.copy(alpha = 0.6f), RoundedCornerShape(3.dp))
                            .clickable(onClick = onOpenVersions)
                            .padding(horizontal = 4.dp, vertical = 1.dp),
                    )
                }
            }
            Spacer(Modifier.height(2.dp))
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text(
                    if (track.qualityLabel.isNotBlank()) "${track.artists} · ${track.qualityLabel}" else track.artists,
                    style = MaterialTheme.typography.bodySmall,
                    color = Text3,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                    modifier = Modifier.weight(1f, fill = false),
                )
                // 多源结果来自哪个站，网页端有这个徽标，安卓也要能看出来
                if (track.sourceLabel.isNotBlank()) {
                    Spacer(Modifier.width(6.dp))
                    Text(
                        track.sourceLabel,
                        fontSize = 9.5.sp,
                        color = Text4,
                        maxLines = 1,
                        modifier = Modifier
                            .background(Line.copy(alpha = 0.45f), RoundedCornerShape(3.dp))
                            .padding(horizontal = 4.dp, vertical = 1.dp),
                    )
                }
            }
        }
        Spacer(Modifier.width(8.dp))
        if (resolving) {
            CircularProgressIndicator(Modifier.size(14.dp), color = Brand, strokeWidth = 1.5.dp)
        } else {
            Text(track.durationText, style = MaterialTheme.typography.labelSmall, color = Text4)
        }
    }
}

@Composable
private fun DividerRow() {
    Box(
        Modifier
            .fillMaxWidth()
            .padding(start = 72.dp, end = 16.dp)
            .height(0.5.dp)
            .background(Line),
    )
}
