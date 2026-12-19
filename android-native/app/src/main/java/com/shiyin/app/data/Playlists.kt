package com.shiyin.app.data

import android.content.Context
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.launch
import org.json.JSONArray
import org.json.JSONObject
import java.util.UUID

/** 用户在本机建的歌单 */
data class LocalPlaylist(
    val id: String,
    val name: String,
    val tracks: List<Track>,
    val createdAt: Long,
)

/**
 * 本地歌单：新建 / 改名 / 加歌 / 删歌 / 删除。
 *
 * 只存在本机 SharedPreferences 里，和网页端的 nightdeck.playlists 是两套数据
 * （网页存浏览器、安卓存 App），跨端同步要等后端提供歌单接口。
 */
object Playlists {

    /** 后台推送用；失败就忽略，下次启动时由 sync() 兜底 */
    private val scope = kotlinx.coroutines.CoroutineScope(
        kotlinx.coroutines.SupervisorJob() + kotlinx.coroutines.Dispatchers.IO,
    )

    private fun loadSynced(ctx: Context): MutableSet<String> {
        val raw = prefs(ctx).getString(SYNCED_KEY, "").orEmpty()
        return raw.split(',').filter { it.isNotBlank() }.toMutableSet()
    }

    private fun saveSynced(ctx: Context, ids: Set<String>) {
        prefs(ctx).edit().putString(SYNCED_KEY, ids.joinToString(",")).apply()
    }

    private fun push(ctx: Context, pl: LocalPlaylist) {
        scope.launch {
            runCatching { Api.saveLocalPlaylist(pl) }.onSuccess {
                val s = loadSynced(ctx)
                s.add(pl.id)
                saveSynced(ctx, s)
            }
        }
    }

    private fun pushDelete(ctx: Context, id: String) {
        scope.launch {
            runCatching { Api.deleteLocalPlaylist(id) }.onSuccess {
                val s = loadSynced(ctx)
                s.remove(id)
                saveSynced(ctx, s)
            }
        }
    }
    private const val PREFS = "shiyin_native"
    private const val KEY = "playlists"
    /** 服务端已经有这些 id；用来区分「别的设备删了」和「本机新加的」 */
    private const val SYNCED_KEY = "playlistsSynced"

    private val _items = MutableStateFlow<List<LocalPlaylist>>(emptyList())
    val items: StateFlow<List<LocalPlaylist>> = _items

    private var loaded = false

    private fun prefs(ctx: Context) = ctx.getSharedPreferences(PREFS, Context.MODE_PRIVATE)

    /** 去重键：同名同歌手算同一首（不同音源的结果也归到一起） */
    private fun keyOf(t: Track) = TrackCodec.keyOf(t)

    fun ensureLoaded(ctx: Context) {
        if (loaded) return
        loaded = true
        val raw = prefs(ctx).getString(KEY, "").orEmpty()
        if (raw.isBlank()) return
        runCatching {
            val arr = JSONArray(raw)
            _items.value = (0 until arr.length()).mapNotNull { i ->
                val o = arr.optJSONObject(i) ?: return@mapNotNull null
                val tArr = o.optJSONArray("tracks") ?: JSONArray()
                LocalPlaylist(
                    id = o.optString("id"),
                    name = o.optString("name").ifBlank { "歌单" },
                    tracks = (0 until tArr.length()).mapNotNull { j -> tArr.optJSONObject(j)?.let(TrackCodec::fromJson) },
                    createdAt = o.optLong("createdAt"),
                )
            }
        }
    }

    private fun persist(ctx: Context) {
        val arr = JSONArray()
        _items.value.forEach { p ->
            arr.put(
                JSONObject().apply {
                    put("id", p.id)
                    put("name", p.name)
                    put("createdAt", p.createdAt)
                    put("tracks", JSONArray().apply { p.tracks.forEach { put(TrackCodec.toJson(it)) } })
                },
            )
        }
        prefs(ctx).edit().putString(KEY, arr.toString()).apply()
    }

    fun find(id: String): LocalPlaylist? = _items.value.firstOrNull { it.id == id }

    fun create(ctx: Context, name: String, tracks: List<Track> = emptyList()): LocalPlaylist {
        ensureLoaded(ctx)
        val list = LocalPlaylist(
            id = UUID.randomUUID().toString().take(12),
            name = name.trim().ifBlank { "新建歌单" },
            tracks = tracks.distinctBy(::keyOf),
            createdAt = System.currentTimeMillis(),
        )
        _items.value = listOf(list) + _items.value
        persist(ctx)
        return list
    }

    fun rename(ctx: Context, id: String, name: String) {
        ensureLoaded(ctx)
        val next = name.trim()
        if (next.isEmpty()) return
        _items.value = _items.value.map { if (it.id == id) it.copy(name = next) else it }
        persist(ctx)
    }

    fun remove(ctx: Context, id: String) {
        ensureLoaded(ctx)
        _items.value = _items.value.filterNot { it.id == id }
        persist(ctx)
        pushDelete(ctx, id)
    }

    /** 加歌，重复的跳过 */
    fun addTracks(ctx: Context, id: String, tracks: List<Track>) {
        ensureLoaded(ctx)
        _items.value = _items.value.map { p ->
            if (p.id != id) p
            else {
                val exist = p.tracks.map(::keyOf).toSet()
                p.copy(tracks = p.tracks + tracks.filterNot { keyOf(it) in exist })
            }
        }
        persist(ctx)
    }

    fun removeTrack(ctx: Context, id: String, track: Track) {
        ensureLoaded(ctx)
        val k = keyOf(track)
        _items.value = _items.value.map { p ->
            if (p.id != id) p else p.copy(tracks = p.tracks.filterNot { keyOf(it) == k })
        }
        persist(ctx)
    }

    fun contains(id: String, track: Track): Boolean =
        find(id)?.tracks?.any { keyOf(it) == keyOf(track) } == true

    /**
     * 登录后同步一次：
     * 服务端有就覆盖本地；服务端为空而本地有，说明第一次用，整包推上去迁移。
     */
    suspend fun sync(ctx: Context) {
        ensureLoaded(ctx)
        val remote = runCatching { Api.localPlaylists() }.getOrNull() ?: return
        val local = _items.value
        if (remote.isEmpty() && local.isEmpty()) return

        if (remote.isEmpty()) {
            // 服务端还是空的：把本机的整包推上去（升级后第一次）
            runCatching { Api.syncLocalPlaylists(local) }.onSuccess { saved ->
                _items.value = saved
                persist(ctx)
                saveSynced(ctx, saved.map { it.id }.toSet())
            }
            return
        }

        val remoteIds = remote.map { it.id }.toSet()
        val synced = loadSynced(ctx)
        // 同步过但服务端没了 → 别的设备删的，本地跟着删；没同步过 → 本机新建的
        val deletedElsewhere = local.filter { it.id !in remoteIds && synced.contains(it.id) }
        val onlyLocal = local.filter { it.id !in remoteIds && !synced.contains(it.id) }
        deletedElsewhere.forEach { synced.remove(it.id) }

        _items.value = (onlyLocal + remote).sortedByDescending { it.createdAt }
        persist(ctx)
        saveSynced(ctx, remoteIds + synced)
        onlyLocal.forEach { push(ctx, it) }
    }

    /** 注销账号时清空本机歌单 */
    fun clearAll(ctx: Context) {
        ensureLoaded(ctx)
        _items.value = emptyList()
        persist(ctx)
    }
}
