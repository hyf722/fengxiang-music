package com.shiyin.app.data

import android.content.Context
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import org.json.JSONArray

/**
 * 最近播放。
 *
 * 网页端有 `nightdeck.history` + 发现页的「最近播放」轨道，安卓一直缺这块。
 * 存在 SharedPreferences 里，只留最近 30 首，去重后置顶。
 */
object HistoryStore {
    private const val PREFS = "shiyin_native"
    private const val KEY = "playHistory"
    private const val MAX = 30

    private val _items = MutableStateFlow<List<Track>>(emptyList())
    val items: StateFlow<List<Track>> = _items

    private var loaded = false

    private fun prefs(ctx: Context) = ctx.getSharedPreferences(PREFS, Context.MODE_PRIVATE)

    fun ensureLoaded(ctx: Context) {
        if (loaded) return
        loaded = true
        val raw = prefs(ctx).getString(KEY, "").orEmpty()
        if (raw.isBlank()) return
        runCatching {
            val arr = JSONArray(raw)
            _items.value = (0 until arr.length()).mapNotNull { i ->
                arr.optJSONObject(i)?.let { TrackCodec.fromJson(it) }
            }.filter { it.title.isNotBlank() }
        }
    }

    private fun persist(ctx: Context) {
        val arr = JSONArray()
        _items.value.forEach { arr.put(TrackCodec.toJson(it)) }
        prefs(ctx).edit().putString(KEY, arr.toString()).apply()
    }

    /** 播了一首就记一次：同一首挪到最前，不重复占位 */
    fun remember(ctx: Context, track: Track) {
        if (track.title.isBlank()) return
        ensureLoaded(ctx)
        val k = TrackCodec.keyOf(track)
        val next = listOf(track) + _items.value.filterNot { TrackCodec.keyOf(it) == k }
        _items.value = next.take(MAX)
        persist(ctx)
    }

    fun clear(ctx: Context) {
        ensureLoaded(ctx)
        _items.value = emptyList()
        persist(ctx)
    }

    /** 发现页轨道只展示最近 12 首 */
    fun recent(limit: Int = 12): List<Track> = _items.value.take(limit)
}
