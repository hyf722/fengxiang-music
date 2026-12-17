package com.shiyin.app

import com.shiyin.app.data.Track
import com.shiyin.app.data.TrackCodec
import org.junit.Test

/**
 * Track 的 JSON 编解码。
 *
 * 这块是跨端同步的接缝：安卓写 camelCase，网页写 snake_case，
 * 两边要能互相读，所以两个方向都得测。
 */
class TrackCodecTest {

    private fun sample() = Track(
        id = "t1",
        title = "晴天",
        artists = "周杰伦",
        album = "叶惠美",
        source = "kuwo",
        sourceLabel = "酷我",
        ext = "flac",
        lossless = true,
        duration = 269,
        cover = "https://example.com/cover.jpg",
        url = "https://example.com/a.flac",
        originTitle = "晴天",
        originArtists = "周杰伦",
        localPath = "/sdcard/x.flac",
    )

    @Test
    fun testRoundTrip() {
        val back = TrackCodec.fromJson(TrackCodec.toJson(sample()))
        assert(back.id == "t1") { "id 丢失" }
        assert(back.title == "晴天") { "title 丢失: ${back.title}" }
        assert(back.artists == "周杰伦") { "artists 丢失" }
        assert(back.album == "叶惠美") { "album 丢失" }
        assert(back.sourceLabel == "酷我") { "sourceLabel 丢失" }
        assert(back.lossless) { "lossless 丢失" }
        assert(back.duration == 269) { "duration 丢失" }
        assert(back.url == "https://example.com/a.flac") { "url 丢失" }
        assert(back.localPath == "/sdcard/x.flac") { "localPath 丢失" }
        assert(back.originTitle == "晴天") { "originTitle 丢失" }
    }

    /** 网页端写的是 snake_case，必须能读进来 */
    @Test
    fun testReadsSnakeCase() {
        val json = org.json.JSONObject(
            """{"id":"t2","title":"十年","artists":"陈奕迅","source_label":"网易云",
               "origin_title":"十年","origin_artists":"陈奕迅","lossless":true,"duration":205}""",
        )
        val t = TrackCodec.fromJson(json)
        assert(t.title == "十年") { "title 丢失" }
        assert(t.sourceLabel == "网易云") { "source_label 没读到: ${t.sourceLabel}" }
        assert(t.originTitle == "十年") { "origin_title 没读到" }
        assert(t.originArtists == "陈奕迅") { "origin_artists 没读到" }
        assert(t.lossless) { "lossless 没读到" }
    }

    /** 反过来：安卓写出去的 JSON 里也要带 snake_case，网页才认 */
    @Test
    fun testWritesSnakeCase() {
        val o = TrackCodec.toJson(sample())
        assert(o.optString("source_label") == "酷我") { "没写 source_label" }
        assert(o.optString("origin_title") == "晴天") { "没写 origin_title" }
        assert(o.optString("sourceLabel") == "酷我") { "没写 camelCase sourceLabel" }
    }

    /** 空 url 应该变成 null，不然播放器会拿空串去请求 */
    @Test
    fun testBlankUrlBecomesNull() {
        val t = TrackCodec.fromJson(TrackCodec.toJson(sample().copy(url = null)))
        assert(t.url == null) { "空 url 没变成 null: ${t.url}" }
    }

    /** 去重键：同名同歌手算一首，大小写不敏感 */
    @Test
    fun testKeyOfIgnoresCase() {
        val a = TrackCodec.keyOf(Track(id = "1", title = "Hello", artists = "Adele"))
        val b = TrackCodec.keyOf(Track(id = "2", title = "hello", artists = "adele"))
        assert(a == b) { "去重键没忽略大小写: $a vs $b" }
    }
}
