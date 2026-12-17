package com.shiyin.app

import com.shiyin.app.data.Track
import com.shiyin.app.data.Versions
import org.junit.Test

/**
 * 版本切片的归并规则。
 *
 * 这块最容易出错的地方是「太松」：只看曲名会把张冠李戴的两首歌并成一个版本族
 * （比如《小雪》有任贤齐和音阙诗听两首完全不同的歌），所以要连主歌手一起比。
 */
class VersionsTest {

    private fun t(title: String, artists: String, lossless: Boolean = false, id: String = title + artists) =
        Track(id = id, title = title, artists = artists, lossless = lossless)

    @Test
    fun baseTitleStripsBrackets() {
        assert(Versions.baseTitle("晴天 (Live)") == "晴天") { Versions.baseTitle("晴天 (Live)") }
        assert(Versions.baseTitle("后来【伴奏】") == "后来") { Versions.baseTitle("后来【伴奏】") }
        assert(Versions.baseTitle("东风破 - 现场版") == "东风破") { Versions.baseTitle("东风破 - 现场版") }
        assert(Versions.baseTitle("江南") == "江南") { Versions.baseTitle("江南") }
    }

    @Test
    fun versionLabelFallsBackToOriginal() {
        assert(Versions.versionLabel("晴天") == "原版") { Versions.versionLabel("晴天") }
        assert(Versions.versionLabel("晴天 (Live)") == "Live") { Versions.versionLabel("晴天 (Live)") }
        assert(Versions.versionLabel("江南 - 伴奏").contains("伴奏")) { Versions.versionLabel("江南 - 伴奏") }
    }

    /** 同一首歌的不同版本要能归到一起 */
    @Test
    fun groupsSameSongVersions() {
        val origin = t("晴天", "周杰伦")
        val pool = listOf(
            origin,
            t("晴天 (Live)", "周杰伦", lossless = true, id = "b"),
            t("晴天 (伴奏)", "周杰伦", id = "c"),
            t("稻香", "周杰伦", id = "d"),
        )
        val vs = Versions.versionsOf(origin, pool)
        assert(vs.size == 3) { "应为 3 个版本，实际 ${vs.size}: ${vs.map { it.label }}" }
        assert(vs.first().track.id == origin.id) { "当前版本应排第一" }
        assert(vs.none { it.track.title == "稻香" }) { "不该把别的歌并进来" }
    }

    /** 不同歌手的同名歌不能合并 */
    @Test
    fun doesNotMergeDifferentArtists() {
        val a = t("小雪", "任贤齐")
        val b = t("小雪", "音阙诗听", id = "b")
        val vs = Versions.versionsOf(a, listOf(a, b))
        assert(vs.size == 1) { "不同歌手被误合并: ${vs.map { it.label }}" }
    }

    /** 版本名重复时补歌手名区分 */
    @Test
    fun disambiguatesDuplicateLabels() {
        val origin = t("江南", "林俊杰", id = "a")
        val other = t("江南", "林俊杰", id = "b")
        val vs = Versions.versionsOf(origin, listOf(origin, other))
        assert(vs.size == 2) { "应有两个版本" }
        assert(vs[1].label.contains("林俊杰")) { "重名版本没补歌手: ${vs[1].label}" }
    }

    /** 原版排在 Live 前面 */
    @Test
    fun ordersOriginalBeforeLive() {
        val live = t("后来 (Live)", "刘若英", id = "live")
        val origin = t("后来", "刘若英", id = "origin")
        val vs = Versions.versionsOf(live, listOf(live, origin))
        assert(vs.first().track.id == "live") { "当前版本（Live）应排第一" }
        assert(vs[1].track.id == "origin") { "原版应排第二: ${vs.map { it.label }}" }
    }

    @Test
    fun countInReturnsOneForSingle() {
        val a = t("晴天", "周杰伦")
        assert(Versions.countIn(a, listOf(a)) == 1) { "单曲应算 1 个版本" }
    }
}
