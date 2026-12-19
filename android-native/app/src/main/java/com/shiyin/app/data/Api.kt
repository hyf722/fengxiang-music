package com.shiyin.app.data

import android.content.Context
import android.content.pm.ApplicationInfo
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import okhttp3.Cookie
import okhttp3.CookieJar
import okhttp3.HttpUrl
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import org.json.JSONArray
import org.json.JSONObject
import java.util.concurrent.TimeUnit

/**
 * 后端接口。
 *
 * 鉴权走 HttpOnly Cookie——网页端就是这么设计的，原生端沿用同一套，
 * 免得再改服务端。Cookie 存在本机 SharedPreferences 里，重启后仍然有效。
 */
object Api {

    private const val PREFS = "shiyin_native"
    private const val KEY_BASE = "base_url"
    private const val KEY_COOKIE = "cookie"
    private const val KEY_QUALITY = "audioQuality"

    const val DEFAULT_BASE = "https://music.example.com"

    private lateinit var appContext: Context

    /** 当前服务器地址，登录页可以改（局域网调试用） */
    @Volatile
    var baseUrl: String = DEFAULT_BASE
        private set
    /** 音质偏好：smart / high / lossless / hires，搜索和未匹配曲目点播共用。 */
    @Volatile
    var qualityMode: String = "smart"
        private set

    /** 任意接口 401：由 AppRoot 注册，统一回登录页 */
    @Volatile
    var onUnauthorized: (() -> Unit)? = null

    private var cookieStore: MutableMap<String, String> = mutableMapOf()

    fun init(context: Context) {
        appContext = context.applicationContext
        val p = appContext.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
        val stored = p.getString(KEY_BASE, DEFAULT_BASE) ?: DEFAULT_BASE
        baseUrl = if (validateBase(stored) == null) stored else DEFAULT_BASE
        qualityMode = normalizeQuality(p.getString(KEY_QUALITY, "smart"))
        p.getString(KEY_COOKIE, null)?.let { raw ->
            raw.split("\n").forEach { line ->
                val i = line.indexOf('=')
                if (i > 0) cookieStore[line.substring(0, i)] = line.substring(i + 1)
            }
        }
    }

    /** 返回 null 表示合法；公网主机禁止明文 http，局域网调试仍允许。 */
    fun validateBase(url: String): String? {
        val u = runCatching { java.net.URI(url.trim()) }.getOrNull() ?: return "地址格式不对"
        val scheme = u.scheme?.lowercase() ?: return "地址格式不对"
        val host = u.host?.lowercase() ?: return "地址缺少域名"
        if (scheme != "https" && scheme != "http") return "只支持 http/https"
        if (scheme == "http") {
            val debuggable = (appContext.applicationInfo.flags and ApplicationInfo.FLAG_DEBUGGABLE) != 0
            if (!debuggable) return "正式版只支持 https"
            if (!isPrivateHost(host)) return "局域网调试地址必须是内网 IP"
        }
        return null
    }

    private fun isPrivateHost(host: String): Boolean {
        if (host == "localhost" || host == "127.0.0.1" || host == "::1" || host == "[::1]") return true
        if (host.startsWith("10.") || host.startsWith("192.168.") || host.startsWith("169.254.")) return true
        if (host.startsWith("172.")) {
            val second = host.split('.').getOrNull(1)?.toIntOrNull() ?: return false
            return second in 16..31
        }
        return host.endsWith(".local")
    }

    fun setBase(url: String): Boolean {
        if (validateBase(url) != null) return false
        val next = url.trimEnd('/')
        if (next == baseUrl) return true
        baseUrl = next
        appContext.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
            .edit().putString(KEY_BASE, baseUrl).apply()
        // 换服务器必须重新登录，避免把旧服务器的 token 发给新主机
        clearSession()
        return true
    }

    private fun normalizeQuality(value: String?): String =
        value?.takeIf { it in setOf("smart", "high", "lossless", "hires") } ?: "smart"

    fun setQuality(value: String) {
        qualityMode = normalizeQuality(value)
        appContext.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
            .edit().putString(KEY_QUALITY, qualityMode).apply()
    }

    /** 给 ExoPlayer 用：把登录态塞进请求头 */
    fun cookieHeader(): String = cookieStore.entries.joinToString("; ") { "${it.key}=${it.value}" }

    fun hasSession(): Boolean = cookieStore.containsKey("shiyin_token")

    fun clearSession() {
        cookieStore.clear()
        persistCookies()
    }

    private fun persistCookies() {
        val raw = cookieStore.entries.joinToString("\n") { "${it.key}=${it.value}" }
        appContext.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
            .edit().putString(KEY_COOKIE, raw).apply()
    }

    private val jsonType = "application/json; charset=utf-8".toMediaType()

    private val cookieJar = object : CookieJar {
        private fun sameHost(url: HttpUrl): Boolean {
            val host = runCatching { java.net.URI(baseUrl).host }.getOrNull() ?: return false
            return url.host.equals(host, ignoreCase = true)
        }

        override fun saveFromResponse(url: HttpUrl, cookies: List<Cookie>) {
            if (!sameHost(url)) return
            cookies.forEach { cookieStore[it.name] = it.value }
            persistCookies()
        }

        override fun loadForRequest(url: HttpUrl): List<Cookie> {
            if (!sameHost(url)) return emptyList()
            return cookieStore.mapNotNull { (k, v) ->
                Cookie.Builder().name(k).value(v).domain(url.host).path("/").build()
            }
        }
    }

    private val client = OkHttpClient.Builder()
        .cookieJar(cookieJar)
        .connectTimeout(15, TimeUnit.SECONDS)
        .readTimeout(30, TimeUnit.SECONDS)
        .build()

    class ApiError(val code: Int, override val message: String) : Exception(message)

    private suspend fun call(
        path: String,
        method: String = "GET",
        body: JSONObject? = null,
    ): JSONObject = withContext(Dispatchers.IO) {
        val builder = Request.Builder().url(baseUrl + path)
        when (method) {
            "POST" -> builder.post((body?.toString() ?: "{}").toRequestBody(jsonType))
            "PUT" -> builder.put((body?.toString() ?: "{}").toRequestBody(jsonType))
            "DELETE" -> {
                if (body != null) builder.delete(body.toString().toRequestBody(jsonType))
                else builder.delete()
            }
            else -> builder.get()
        }
        client.newCall(builder.build()).execute().use { resp ->
            val text = resp.body?.string().orEmpty()
            if (resp.code >= 400) {
                if (resp.code == 401) onUnauthorized?.invoke()
                val msg = runCatching { JSONObject(text).optString("error") }.getOrNull()
                throw ApiError(resp.code, msg?.takeIf { it.isNotBlank() } ?: "请求失败（${resp.code}）")
            }
            if (text.isBlank()) JSONObject() else JSONObject(text)
        }
    }

    /* ---------------------------------------------------------------- 账号 */

    suspend fun authStatus(): AuthStatus {
        val o = call("/api/auth/status")
        return AuthStatus(
            needsSetup = o.optBoolean("needs_setup"),
            inviteRequired = o.optBoolean("invite_required"),
            user = o.optJSONObject("user")?.let {
                User(it.optString("uid"), it.optString("name"), it.optString("role"))
            },
        )
    }

    suspend fun login(name: String, password: String): User {
        val o = call("/api/auth/login", "POST", JSONObject().put("name", name).put("password", password))
        val u = o.optJSONObject("user") ?: throw ApiError(500, "登录失败")
        return User(u.optString("uid"), u.optString("name"), u.optString("role"))
    }

    suspend fun register(name: String, password: String, invite: String): User {
        val o = call(
            "/api/auth/register", "POST",
            JSONObject().put("name", name).put("password", password).put("invite", invite),
        )
        val u = o.optJSONObject("user") ?: throw ApiError(500, "注册失败")
        return User(u.optString("uid"), u.optString("name"), u.optString("role"))
    }

    suspend fun logout() {
        runCatching { call("/api/auth/logout", "POST") }
        clearSession()
    }

    /* ---------------------------------------------------------------- 发现 */

    suspend fun discover(refresh: Boolean = false): DiscoverData {
        val o = call("/api/discover" + if (refresh) "?refresh=1" else "")
        val charts = mutableListOf<Chart>()
        o.optJSONArray("charts")?.let { arr ->
            for (i in 0 until arr.length()) {
                val c = arr.optJSONObject(i) ?: continue
                charts += Chart(
                    id = c.optString("id"),
                    name = c.optString("name"),
                    cover = c.optString("cover"),
                    tracks = parseTracks(c.optJSONArray("tracks")),
                )
            }
        }
        val rec = mutableListOf<Recommend>()
        o.optJSONArray("recommend")?.let { arr ->
            for (i in 0 until arr.length()) {
                val r = arr.optJSONObject(i) ?: continue
                rec += Recommend(
                    provider = r.optString("provider"),
                    id = r.optString("id"),
                    name = r.optString("name"),
                    cover = r.optString("cover"),
                    playCount = r.optLong("play_count"),
                    trackCount = r.optInt("track_count"),
                )
            }
        }
        val sources = mutableListOf<String>()
        o.optJSONArray("sources")?.let { arr ->
            for (i in 0 until arr.length()) sources += arr.optString(i)
        }
        // 热门歌手：只是一个搜索词 + 平台上收录多少无损
        val hot = mutableListOf<HotKeyword>()
        o.optJSONArray("keywords")?.let { arr ->
            for (i in 0 until arr.length()) {
                val k = arr.optJSONObject(i) ?: continue
                val kw = k.optString("keyword")
                if (kw.isNotBlank()) hot += HotKeyword(kw, k.optInt("known"), k.optInt("lossless"))
            }
        }
        // 音源名和实测延迟：source_labels / source_latency 是两张表
        val labels = o.optJSONObject("source_labels")
        val latency = o.optJSONObject("source_latency")
        val infos = sources.map { key ->
            SourceInfo(
                key = key,
                label = labels?.optString(key).orEmpty().ifBlank { key },
                latency = latency?.optInt(key) ?: 0,
            )
        }
        val soda = mutableListOf<SodaCard>()
        o.optJSONArray("soda")?.let { arr ->
            for (i in 0 until arr.length()) {
                val c = arr.optJSONObject(i) ?: continue
                val id = c.optString("id")
                if (id.isNotBlank()) {
                    soda += SodaCard(
                        id = id,
                        title = c.optString("title"),
                        desc = c.optString("desc"),
                        cover = c.optString("cover"),
                        type = c.optString("type").ifBlank { "radio" },
                        provider = c.optString("provider").ifBlank { "soda" },
                    )
                }
            }
        }
        return DiscoverData(charts, rec, sources, hot, infos, soda)
    }

    /** 汽水推荐卡片的曲目（免签名接口） */
    suspend fun sodaRadio(id: String): List<Track> {
        val o = call("/api/public/playlist?provider=soda&id=$id")
        return parseTracks(o.optJSONArray("tracks"))
    }

    suspend fun publicPlaylist(provider: String, id: String): List<Track> {
        val o = call("/api/public/playlist?provider=$provider&id=$id")
        return parseTracks(o.optJSONArray("tracks"))
    }

    /* ---------------------------------------------------------------- 收藏 */

    suspend fun favorites(): List<Track> {
        val o = call("/api/favorites")
        return parseTracks(o.optJSONArray("tracks"))
    }

    suspend fun addFavorite(track: Track) {
        val t = org.json.JSONObject()
            .put("id", track.id)
            .put("title", track.title)
            .put("artists", track.artists)
            .put("album", track.album)
            .put("duration", track.duration)
            .put("cover", track.cover)
            .put("source", track.source)
            .put("source_label", track.sourceLabel)
            .put("lossless", track.lossless)
        call("/api/favorites", "POST", org.json.JSONObject().put("track", t))
    }

    suspend fun removeFavorite(key: String) {
        call("/api/favorites", "DELETE", org.json.JSONObject().put("key", key))
    }

    /** 收藏去重键，和后端一致 */
    fun favKey(title: String, artists: String) = "$title::$artists".lowercase()

    /* ---------------------------------------------------------------- 平台歌单 */

    suspend fun sessions(): Set<String> {
        val o = call("/api/sessions")
        val s = o.optJSONObject("sessions") ?: return emptySet()
        return s.keys().asSequence().toSet()
    }

    suspend fun playlists(provider: String): List<PlatformPlaylist> {
        val o = call("/api/playlists/$provider")
        val arr = o.optJSONArray("playlists") ?: return emptyList()
        val out = mutableListOf<PlatformPlaylist>()
        for (i in 0 until arr.length()) {
            val p = arr.optJSONObject(i) ?: continue
            if (p.has("error")) continue
            out += PlatformPlaylist(
                provider = provider,
                id = p.optString("id"),
                name = p.optString("name"),
                count = p.optInt("count"),
                cover = p.optString("cover"),
            )
        }
        return out
    }

    suspend fun playlistTracks(provider: String, id: String): List<Track> {
        val o = call("/api/playlist/$provider/$id")
        return parseTracks(o.optJSONArray("tracks"))
    }

    /* ---------------------------------------------------------------- 搜索 */

    suspend fun startSearch(keyword: String, more: Boolean = false, quality: String = qualityMode): String {
        val q = java.net.URLEncoder.encode(keyword, "UTF-8")
        val o = call("/api/search?q=$q${if (more) "&more=1" else ""}&quality=${java.net.URLEncoder.encode(quality, "UTF-8")}")
        return o.optString("token")
    }

    /** 返回 null 表示还在跑，需要继续轮询 */
    /** 轮询搜索进度：202 也算有效返回，把已经跑出来的曲目先给 UI */
    suspend fun searchPoll(token: String): SearchProgress = withContext(Dispatchers.IO) {
        val req = Request.Builder().url("$baseUrl/api/search/result?token=$token").get().build()
        client.newCall(req).execute().use { resp ->
            val text = resp.body?.string().orEmpty()
            if (resp.code >= 400) throw ApiError(resp.code, "搜索失败")
            val o = JSONObject(text)
            val tracks = parseTracks(o.optJSONArray("tracks"))
            SearchProgress(
                done = resp.code != 202,
                got = if (o.has("got")) o.optInt("got") else tracks.size,
                tracks = tracks,
            )
        }
    }

    suspend fun searchResult(token: String): SearchPayload? = withContext(Dispatchers.IO) {
        val req = Request.Builder().url("$baseUrl/api/search/result?token=$token").get().build()
        client.newCall(req).execute().use { resp ->
            val text = resp.body?.string().orEmpty()
            if (resp.code == 202) return@withContext null
            if (resp.code >= 400) throw ApiError(resp.code, "搜索失败")
            val o = JSONObject(text)
            val failed = mutableListOf<String>()
            o.optJSONArray("failed_sources")?.let { a ->
                for (i in 0 until a.length()) failed += a.optString(i)
            }
            SearchPayload(
                status = o.optString("status", "done"),
                tracks = parseTracks(o.optJSONArray("tracks")),
                failedSources = failed,
            )
        }
    }

    /* ---------------------------------------------------------------- 曲目 */

    /**
     * 单曲匹配：把「只有平台 id」的曲目换成真正能播的链接。
     * 先入队，再轮询到 ready。榜单/公开歌单点播都走这条。
     */
    suspend fun resolveTrack(track: Track): Track? {
        val title = track.originTitle.ifBlank { track.title }
        val artists = track.originArtists.ifBlank { track.artists }
        val quality = qualityMode
        val body = JSONObject()
            .put("title", title)
            .put("artists", artists)
            .put("album", track.album)
            .put("mid", track.mid)
            .put("fresh", 0)
            .put("quality", quality)
        val first = call("/api/match/one", "POST", body)
        if (first.optString("state") == "ready") {
            first.optJSONObject("track")?.let { return Track.fromJson(it) }
        }
        // 排队中：最多等 25 秒
        repeat(25) {
            kotlinx.coroutines.delay(1000)
            val q = call(
                "/api/match/one?title=${java.net.URLEncoder.encode(title, "UTF-8")}" +
                    "&artists=${java.net.URLEncoder.encode(artists, "UTF-8")}" +
                    "&quality=${java.net.URLEncoder.encode(quality, "UTF-8")}",
            )
            when (q.optString("state")) {
                "ready" -> q.optJSONObject("track")?.let { return Track.fromJson(it) }
                "unknown" -> return null
            }
        }
        return null
    }

    suspend fun lyric(title: String, artists: String): List<LrcLine> {
        val o = call(
            "/api/lyric?title=${java.net.URLEncoder.encode(title, "UTF-8")}" +
                "&artists=${java.net.URLEncoder.encode(artists, "UTF-8")}",
        )
        val out = mutableListOf<LrcLine>()
        o.optJSONArray("lrc")?.let { arr ->
            for (i in 0 until arr.length()) {
                val l = arr.optJSONObject(i) ?: continue
                out += LrcLine(l.optLong("time"), l.optString("text"))
            }
        }
        return out
    }

    /** 播放页缺封面时，让服务端按歌名/歌手找一张高清封面。 */
    suspend fun artwork(title: String, artists: String): String {
        val o = call(
            "/api/artwork?title=${java.net.URLEncoder.encode(title, "UTF-8")}" +
                "&artists=${java.net.URLEncoder.encode(artists, "UTF-8")}",
        )
        return o.optString("url")
    }

    /** 封面/图片走中转，和网页一致 */
    fun imageUrl(raw: String?, fallback: String = ""): String {
        if (raw.isNullOrBlank()) return fallback
        if (raw.startsWith("http")) return "$baseUrl/api/cover?u=${java.net.URLEncoder.encode(raw, "UTF-8")}"
        return baseUrl + raw
    }

    /**
     * 导入其它平台的歌单。
     *
     * 后端对汽水和其它平台返回的结构不一样：
     *   汽水   { name, kind, cover, tracks:[完整 Track，带直链] }
     *   其它   { provider, playlist_id, tracks:[{id,name,artists,album,duration}] }
     * 这里统一成 (歌单名, List<Track>)。
     */
    suspend fun importPlaylist(url: String): Pair<String, List<Track>> = withContext(Dispatchers.IO) {
        val o = call("/api/import?url=${java.net.URLEncoder.encode(url, "UTF-8")}")
        val name = o.optString("name").ifBlank { "导入歌单" }
        val arr = o.optJSONArray("tracks") ?: JSONArray()
        val list = (0 until arr.length()).mapNotNull { i ->
            val it = arr.optJSONObject(i) ?: return@mapNotNull null
            val title = it.optString("title").ifBlank { it.optString("name") }
            if (title.isBlank()) return@mapNotNull null
            val rawDur = it.opt("duration")
            val dur = when (rawDur) {
                is Number -> rawDur.toInt()
                is String -> rawDur.toIntOrNull() ?: 0
                else -> 0
            }
            Track(
                id = it.optString("id").ifBlank { title + it.optString("artists") },
                title = title,
                artists = it.optString("artists"),
                album = it.optString("album"),
                cover = it.optString("cover"),
                source = it.optString("source"),
                sourceLabel = it.optString("source_label"),
                ext = it.optString("ext"),
                lossless = it.optBoolean("lossless"),
                duration = dur,
                url = it.optString("url").ifBlank { null },
                // 没直链的要靠播放时去匹配
                unresolved = it.optString("url").isBlank(),
                originTitle = it.optString("origin_title").ifBlank { title },
                originArtists = it.optString("origin_artists").ifBlank { it.optString("artists") },
            )
        }
        name to list
    }

    /** 按分类翻歌单（发现页用）：返回 (分类清单, 该分类的歌单) */
    suspend fun discoverPlaylists(
        cat: String = "全部",
        offset: Int = 0,
        limit: Int = 18,
    ): Pair<List<String>, List<Recommend>> = withContext(Dispatchers.IO) {
        val q = java.net.URLEncoder.encode(cat, "UTF-8")
        val o = call("/api/discover/playlists?cat=$q&offset=$offset&limit=$limit")
        val cats = mutableListOf<String>()
        o.optJSONArray("cats")?.let { arr ->
            for (i in 0 until arr.length()) cats += arr.optString(i)
        }
        val list = mutableListOf<Recommend>()
        o.optJSONArray("playlists")?.let { arr ->
            for (i in 0 until arr.length()) {
                val r = arr.optJSONObject(i) ?: continue
                list += Recommend(
                    provider = r.optString("provider"),
                    id = r.optString("id"),
                    name = r.optString("name"),
                    cover = r.optString("cover"),
                    playCount = r.optLong("play_count"),
                    trackCount = r.optInt("track_count"),
                )
            }
        }
        cats to list
    }

    /* ------------------------------------------------ 跨端歌单 */

    private fun playlistJson(pl: LocalPlaylist): JSONObject = JSONObject().apply {
        put("id", pl.id)
        put("name", pl.name)
        put("createdAt", pl.createdAt)
        val arr = JSONArray()
        pl.tracks.forEach { arr.put(TrackCodec.toJson(it)) }
        put("tracks", arr)
    }

    private fun parsePlaylists(arr: JSONArray?): List<LocalPlaylist> {
        if (arr == null) return emptyList()
        val out = mutableListOf<LocalPlaylist>()
        for (i in 0 until arr.length()) {
            val o = arr.optJSONObject(i) ?: continue
            val id = o.optString("id")
            if (id.isBlank()) continue
            val tracks = mutableListOf<Track>()
            o.optJSONArray("tracks")?.let { ta ->
                for (j in 0 until ta.length()) {
                    ta.optJSONObject(j)?.let { tracks += TrackCodec.fromJson(it) }
                }
            }
            out += LocalPlaylist(
                id = id,
                name = o.optString("name").ifBlank { "歌单" },
                tracks = tracks,
                createdAt = o.optLong("createdAt"),
            )
        }
        return out
    }

    suspend fun localPlaylists(): List<LocalPlaylist> = withContext(Dispatchers.IO) {
        parsePlaylists(call("/api/local/playlists").optJSONArray("playlists"))
    }

    suspend fun saveLocalPlaylist(pl: LocalPlaylist): Unit = withContext(Dispatchers.IO) {
        val id = java.net.URLEncoder.encode(pl.id, "UTF-8")
        call("/api/local/playlists/$id", method = "PUT", body = playlistJson(pl))
        Unit
    }

    suspend fun deleteLocalPlaylist(id: String): Unit = withContext(Dispatchers.IO) {
        val enc = java.net.URLEncoder.encode(id, "UTF-8")
        call("/api/local/playlists/$enc", method = "DELETE")
        Unit
    }

    suspend fun syncLocalPlaylists(items: List<LocalPlaylist>): List<LocalPlaylist> =
        withContext(Dispatchers.IO) {
            val arr = JSONArray()
            items.forEach { arr.put(playlistJson(it)) }
            val body = JSONObject().put("playlists", arr)
            parsePlaylists(
                call("/api/local/playlists/bulk", method = "POST", body = body)
                    .optJSONArray("playlists"),
            )
        }

    /** 改密码：成功后服务端会让所有设备重新登录 */
    suspend fun changePassword(oldPassword: String, newPassword: String): Boolean {
        call(
            "/api/me/password",
            method = "POST",
            body = JSONObject().apply {
                put("old_password", oldPassword)
                put("new_password", newPassword)
            },
        )
        return true
    }

    /** 注销账号：要密码确认；服务端会清掉平台绑定和收藏 */
    suspend fun deleteAccount(password: String): Boolean {
        call(
            "/api/me/delete",
            method = "POST",
            body = JSONObject().apply { put("password", password) },
        )
        return true
    }

    /** 开始扫码登录：返回 { state, image(data URI), qr } */
    suspend fun loginStart(provider: String): JSONObject = withContext(Dispatchers.IO) {
        call("/api/login/$provider", method = "POST")
    }

    /** 轮询扫码状态：waiting / scanned / success / failed / expired */
    suspend fun loginPoll(provider: String): JSONObject = withContext(Dispatchers.IO) {
        call("/api/login/$provider/poll")
    }

    /** 下载器复用同一个客户端：Cookie 和 UA 都已经配好 */
    internal val httpClient get() = client

    fun absolute(path: String): String = if (path.startsWith("http")) path else baseUrl + path
}
