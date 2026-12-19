package com.shiyin.app.data

import android.content.Context
import android.os.Environment
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.launch
import okhttp3.Request
import org.json.JSONArray
import org.json.JSONObject
import java.io.File

/** 正在下载中的条目（进度 0..100） */
data class Downloading(
    val id: String,
    val title: String,
    val artists: String,
    val percent: Int,
)

/** 一条已下载到本机的曲目 */
data class DownloadedItem(
    val id: String,
    val title: String,
    val artists: String,
    val album: String,
    val cover: String,
    val ext: String,
    val path: String,
    val size: Long,
    val addedAt: Long,
) {
    /** 转成播放器认的曲目：带 localPath 就会直接读文件 */
    val toTrack: Track
        get() = Track(
            id = id,
            title = title,
            artists = artists,
            album = album,
            cover = cover,
            ext = ext,
            localPath = path,
        )
}

/**
 * 手机本地下载。
 *
 * 和后端那种「下到服务器」不同：这里直接落到 App 私有目录
 * （Android/data/com.shiyin.app/files/Music），卸载 App 会被一起清掉，
 * 也不需要存储权限——Android 10 之后这是唯一稳妥的位置。
 */
object Downloads {
    private const val PREFS = "shiyin_native"
    private const val KEY = "downloads"

    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.IO)

    private val _items = MutableStateFlow<List<DownloadedItem>>(emptyList())
    val items: StateFlow<List<DownloadedItem>> = _items

    /** 正在下载的条目：带上标题，下载中心要能直接列出来 */
    private val _active = MutableStateFlow<Map<String, Downloading>>(emptyMap())
    val active: StateFlow<Map<String, Downloading>> = _active

    private var loaded = false

    private fun prefs(ctx: Context) = ctx.getSharedPreferences(PREFS, Context.MODE_PRIVATE)

    private fun dir(ctx: Context): File {
        val base = ctx.getExternalFilesDir(Environment.DIRECTORY_MUSIC) ?: ctx.filesDir
        val target = File(base, "shiyin")
        if (!target.exists()) target.mkdirs()
        return target
    }

    private fun safeName(track: Track): String {
        val raw = "${track.title} - ${track.artists}".ifBlank { track.id }
        return raw.replace(Regex("[\\\\/:*?\"<>|]"), "_").take(80).trim().ifBlank { track.id }
    }

    fun ensureLoaded(ctx: Context) {
        if (loaded) return
        loaded = true
        val raw = prefs(ctx).getString(KEY, "").orEmpty()
        if (raw.isBlank()) return
        runCatching {
            val arr = JSONArray(raw)
            _items.value = (0 until arr.length()).mapNotNull { i ->
                val o = arr.optJSONObject(i) ?: return@mapNotNull null
                val path = o.optString("path")
                // 文件被系统清掉了就顺手剔掉，别在列表里留条点不开的
                if (path.isBlank() || !File(path).exists()) return@mapNotNull null
                DownloadedItem(
                    id = o.optString("id"),
                    title = o.optString("title"),
                    artists = o.optString("artists"),
                    album = o.optString("album"),
                    cover = o.optString("cover"),
                    ext = o.optString("ext"),
                    path = path,
                    size = o.optLong("size"),
                    addedAt = o.optLong("addedAt"),
                )
            }
        }
        persist(ctx)
    }

    private fun persist(ctx: Context) {
        val arr = JSONArray()
        _items.value.forEach { d ->
            arr.put(
                JSONObject().apply {
                    put("id", d.id)
                    put("title", d.title)
                    put("artists", d.artists)
                    put("album", d.album)
                    put("cover", d.cover)
                    put("ext", d.ext)
                    put("path", d.path)
                    put("size", d.size)
                    put("addedAt", d.addedAt)
                },
            )
        }
        prefs(ctx).edit().putString(KEY, arr.toString()).apply()
    }

    fun isDownloaded(trackId: String): Boolean = _items.value.any { it.id == trackId }

    fun isDownloading(trackId: String): Boolean = _active.value.containsKey(trackId)

    private fun setProgress(track: Track, pct: Int) {
        val cur = _active.value[track.id] ?: return
        _active.value = _active.value + (track.id to cur.copy(percent = pct))
    }

    fun find(trackId: String): DownloadedItem? = _items.value.firstOrNull { it.id == trackId }

    /** 开始下载；已经下过或正在下就直接返回 */
    fun enqueue(ctx: Context, track: Track) {
        ensureLoaded(ctx)
        if (isDownloaded(track.id) || isDownloading(track.id)) return
        val path = track.streamPath
        if (path.isEmpty()) return

        _active.value = _active.value + (
            track.id to Downloading(track.id, track.title, track.artists, 0)
        )
        scope.launch {
            var target: File? = null
            try {
                val req = Request.Builder().url(Api.absolute(path)).build()
                Api.httpClient.newCall(req).execute().use { resp ->
                    if (!resp.isSuccessful) error("HTTP ${resp.code}")
                    val body = resp.body ?: error("空响应")
                    val total = body.contentLength()
                    val file = File(dir(ctx), "${safeName(track)}.${track.ext.ifBlank { "mp3" }}")
                    target = file
                    var done = 0L
                    body.byteStream().use { input ->
                        file.outputStream().use { out ->
                            val buf = ByteArray(256 * 1024)
                            while (true) {
                                val n = input.read(buf)
                                if (n <= 0) break
                                out.write(buf, 0, n)
                                done += n
                                if (total > 0) {
                                    setProgress(track, (done * 100 / total).toInt().coerceIn(0, 99))
                                }
                            }
                        }
                    }
                    if (file.length() <= 0) error("文件是空的")
                    val item = DownloadedItem(
                        id = track.id,
                        title = track.title,
                        artists = track.artists,
                        album = track.album,
                        cover = track.cover,
                        ext = track.ext.ifBlank { "mp3" },
                        path = file.absolutePath,
                        size = file.length(),
                        addedAt = System.currentTimeMillis(),
                    )
                    _items.value = listOf(item) + _items.value.filterNot { it.id == track.id }
                    persist(ctx)
                }
            } catch (e: Exception) {
                // 半截文件会占空间，失败就删掉
                runCatching { target?.let { if (it.exists()) it.delete() } }
            } finally {
                _active.value = _active.value - track.id
            }
        }
    }

    fun remove(ctx: Context, trackId: String) {
        ensureLoaded(ctx)
        val item = _items.value.firstOrNull { it.id == trackId } ?: return
        runCatching { File(item.path).delete() }
        _items.value = _items.value.filterNot { it.id == trackId }
        persist(ctx)
    }

    fun clearAll(ctx: Context) {
        ensureLoaded(ctx)
        _items.value.forEach { runCatching { File(it.path).delete() } }
        _items.value = emptyList()
        persist(ctx)
    }

    fun totalBytes(): Long = _items.value.sumOf { it.size }
}
