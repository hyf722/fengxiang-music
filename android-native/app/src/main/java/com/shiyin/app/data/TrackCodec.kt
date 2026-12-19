package com.shiyin.app.data

import org.json.JSONObject

/**
 * Track 与 JSON 的互转。
 *
 * 本地歌单、播放历史都要把整首曲目存进 SharedPreferences，
 * 之前这段逻辑埋在 Playlists 里，现在抽出来共用，字段增减只改一处。
 */
object TrackCodec {

    fun toJson(t: Track): JSONObject = JSONObject().apply {
        put("id", t.id)
        put("title", t.title)
        put("artists", t.artists)
        put("album", t.album)
        put("source", t.source)
        put("sourceLabel", t.sourceLabel)
        put("ext", t.ext)
        put("lossless", t.lossless)
        put("duration", t.duration)
        put("cover", t.cover)
        put("url", t.url ?: "")
        put("unresolved", t.unresolved)
        put("originTitle", t.originTitle)
        put("originArtists", t.originArtists)
        // 网页端用的是 snake_case，两边都写一份，谁读都能认
        put("source_label", t.sourceLabel)
        put("origin_title", t.originTitle)
        put("origin_artists", t.originArtists)
        put("localPath", t.localPath)
    }

    fun fromJson(o: JSONObject): Track = Track(
        id = o.optString("id"),
        title = o.optString("title"),
        artists = o.optString("artists"),
        album = o.optString("album"),
        source = o.optString("source"),
        sourceLabel = o.optString("sourceLabel").ifBlank { o.optString("source_label") },
        ext = o.optString("ext"),
        lossless = o.optBoolean("lossless"),
        duration = o.optInt("duration"),
        cover = o.optString("cover"),
        url = o.optString("url").ifBlank { null },
        unresolved = o.optBoolean("unresolved"),
        originTitle = o.optString("originTitle").ifBlank { o.optString("origin_title") },
        originArtists = o.optString("originArtists").ifBlank { o.optString("origin_artists") },
        localPath = o.optString("localPath"),
    )

    /** 去重键：同名同歌手算同一首 */
    fun keyOf(t: Track): String = "${t.title.lowercase()}::${t.artists.lowercase()}"
}
