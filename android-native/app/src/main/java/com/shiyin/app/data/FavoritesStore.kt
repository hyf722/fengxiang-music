package com.shiyin.app.data

import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow

/**
 * 收藏的内存缓存。
 *
 * 播放页的红心、音乐库的列表都读这一份，避免各页面各拉一次接口
 * 导致「点了红心，另一个页面还是没点亮」。
 */
object FavoritesStore {

    private val _items = MutableStateFlow<List<Track>>(emptyList())
    val items: StateFlow<List<Track>> = _items

    private val _loaded = MutableStateFlow(false)
    val loaded: StateFlow<Boolean> = _loaded

    private fun keyOf(t: Track) = Api.favKey(t.title, t.artists)

    fun isFavorite(track: Track?): Boolean {
        if (track == null) return false
        val k = keyOf(track)
        return _items.value.any { keyOf(it) == k }
    }

    suspend fun refresh() {
        runCatching {
            _items.value = Api.favorites()
            _loaded.value = true
        }
    }

    /** 退出登录/切换账号时清空，避免把上一个账号的收藏带给下一个 */
    fun clear() {
        _items.value = emptyList()
        _loaded.value = false
    }

    /** 切换收藏，先本地生效再打接口，点起来没有延迟 */
    suspend fun toggle(track: Track) {
        val k = keyOf(track)
        val wasFav = _items.value.any { keyOf(it) == k }
        if (wasFav) {
            _items.value = _items.value.filter { keyOf(it) != k }
            runCatching { Api.removeFavorite("${track.title}::${track.artists}") }
        } else {
            _items.value = listOf(track) + _items.value
            runCatching { Api.addFavorite(track) }
        }
    }
}
