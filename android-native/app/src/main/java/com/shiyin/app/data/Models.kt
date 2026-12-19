package com.shiyin.app.data

import org.json.JSONArray
import org.json.JSONObject

/** 歌词行（时间轴单位毫秒） */
data class LrcLine(val time: Long, val text: String)

/** 统一曲目结构，字段与后端 Track 对齐 */
data class Track(
    val id: String,
    val title: String,
    val artists: String,
    val album: String = "",
    val source: String = "",
    val sourceLabel: String = "",
    val ext: String = "",
    val lossless: Boolean = false,
    val losslessVerified: Boolean = false,
    val hiRes: Boolean = false,
    val qualityRank: Int = 0,
    val qualityLabel: String = "",
    val sampleRate: Int = 0,
    val bitDepth: Int = 0,
    val error: String = "",
    val duration: Int = 0,
    val cover: String = "",
    val url: String? = null,
    val headers: Map<String, String> = emptyMap(),
    val lrc: List<LrcLine> = emptyList(),
    val unresolved: Boolean = false,
    val originTitle: String = "",
    val originArtists: String = "",
    val mid: String = "",
    /** 已经下载到本机的文件路径；非空时播放器直接读本地文件 */
    val localPath: String = "",
) {
    /** 播放地址走服务器中转（远端地址 + 需要的请求头塞进 query） */
    val streamPath: String
        get() {
            if (localPath.isNotBlank()) return ""
            val remote = url ?: return ""
            if (remote.startsWith("/")) return remote
            val h = base64Url(JSONObject(headers.toMap()).toString())
            return "/api/stream/$id?u=${java.net.URLEncoder.encode(remote, "UTF-8")}&h=$h"
        }

    val durationText: String
        get() = if (duration <= 0) "--:--" else "%d:%02d".format(duration / 60, duration % 60)

    companion object {
        fun fromJson(o: JSONObject): Track = Track(
            id = o.optString("id"),
            title = o.optString("title"),
            artists = o.optString("artists"),
            album = o.optString("album"),
            source = o.optString("source"),
            sourceLabel = o.optString("source_label"),
            ext = o.optString("ext"),
            lossless = o.optBoolean("lossless"),
            losslessVerified = o.optBoolean("lossless_verified"),
            hiRes = o.optBoolean("hi_res"),
            qualityRank = o.optInt("quality_rank"),
            qualityLabel = o.optString("quality_label"),
            sampleRate = o.optInt("sample_rate"),
            bitDepth = o.optInt("bit_depth"),
            error = o.optString("error"),
            duration = o.optInt("duration"),
            cover = o.optString("cover"),
            url = if (o.isNull("url")) null else o.optString("url").takeIf { it.isNotEmpty() },
            headers = optHeaders(o.optJSONObject("headers")),
            lrc = optLrc(o.optJSONArray("lrc")),
            unresolved = o.optBoolean("unresolved"),
            originTitle = o.optString("origin_title"),
            originArtists = o.optString("origin_artists"),
            mid = o.optString("mid"),
        )

        private fun optHeaders(o: JSONObject?): Map<String, String> {
            if (o == null) return emptyMap()
            val out = HashMap<String, String>()
            o.keys().forEach { k -> out[k] = o.optString(k) }
            return out
        }

        private fun optLrc(arr: JSONArray?): List<LrcLine> {
            if (arr == null) return emptyList()
            return (0 until arr.length()).mapNotNull { i ->
                val it = arr.optJSONObject(i) ?: return@mapNotNull null
                LrcLine(it.optLong("time"), it.optString("text"))
            }
        }

        private fun base64Url(s: String): String =
            android.util.Base64.encodeToString(
                s.toByteArray(Charsets.UTF_8),
                android.util.Base64.URL_SAFE or android.util.Base64.NO_WRAP or android.util.Base64.NO_PADDING,
            )
    }
}

data class User(val uid: String, val name: String, val role: String)

data class AuthStatus(val needsSetup: Boolean, val inviteRequired: Boolean, val user: User?)

data class Chart(val id: String, val name: String, val cover: String, val tracks: List<Track>)

data class Recommend(
    val provider: String,
    val id: String,
    val name: String,
    val cover: String,
    val playCount: Long,
    val trackCount: Int,
)

data class DiscoverData(
    val charts: List<Chart>,
    val recommend: List<Recommend>,
    val sources: List<String>,
    val hotKeywords: List<HotKeyword> = emptyList(),
    val sourceInfos: List<SourceInfo> = emptyList(),
    val sodaCards: List<SodaCard> = emptyList(),
)

data class SearchPayload(val status: String, val tracks: List<Track>, val failedSources: List<String>)

/** 平台上的一张歌单（需先绑定账号） */
data class PlatformPlaylist(
    val provider: String,
    val id: String,
    val name: String,
    val count: Int,
    val cover: String,
)

/** 把 JSON 数组转 Track 列表 */
fun parseTracks(arr: JSONArray?): List<Track> {
    if (arr == null) return emptyList()
    return (0 until arr.length()).mapNotNull { i ->
        arr.optJSONObject(i)?.let { Track.fromJson(it) }
    }
}


/** 搜索进度：后端还没跑完（202）时也会带已就绪的曲目，能边搜边显示 */
data class SearchProgress(
    val done: Boolean,
    val got: Int,
    val tracks: List<Track>,
)

/** 热门歌手：只是一个搜索词 + 平台上收录多少无损 */
data class HotKeyword(
    val keyword: String,
    val known: Int,
    val lossless: Int,
)

/** 接入的音源：名字和实测延迟 */
data class SourceInfo(
    val key: String,
    val label: String,
    val latency: Int,
)

/** 汽水发现页的推荐卡片（走 beta-luna，免签名） */
data class SodaCard(
    val id: String,
    val title: String,
    val desc: String,
    val cover: String,
    val type: String = "radio",
    val provider: String = "soda",
)
