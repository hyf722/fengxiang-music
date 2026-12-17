package com.shiyin.app

import com.shiyin.app.data.ShareInbox
import org.junit.Test

/**
 * 「分享到蜂享音乐」拿到的文本。
 *
 * 各家分享出来的内容都是「【歌单】某某的歌单  https://..."」这种，
 * 直接丢给导入接口会失败，得把 URL 抠出来、去掉尾巴上的中文标点。
 */
class ShareInboxTest {

    @Test
    fun extractsUrlFromNoisyShare() {
        ShareInbox.consume()
        ShareInbox.push("【歌单】通勤路上听的歌  https://music.163.com/playlist?id=123456 来自 网易云音乐")
        val link = ShareInbox.link.value
        assert(link == "https://music.163.com/playlist?id=123456") { "抠出来的不对: $link" }
    }

    @Test
    fun stripsTrailingPunctuation() {
        ShareInbox.consume()
        ShareInbox.push("分享 https://y.qq.com/n/ryqq/playlist/7890）")
        val link = ShareInbox.link.value
        assert(link == "https://y.qq.com/n/ryqq/playlist/7890") { "尾部标点没去掉: $link" }
    }

    @Test
    fun keepsPlainUrlAsIs() {
        ShareInbox.consume()
        ShareInbox.push("  https://music.163.com/playlist?id=1  ")
        assert(ShareInbox.link.value == "https://music.163.com/playlist?id=1") { "${ShareInbox.link.value}" }
    }

    @Test
    fun ignoresBlankShare() {
        ShareInbox.consume()
        ShareInbox.push("   ")
        assert(ShareInbox.link.value == null) { "空分享不该写入" }
    }

    @Test
    fun consumeClears() {
        ShareInbox.push("https://example.com/x")
        ShareInbox.consume()
        assert(ShareInbox.link.value == null) { "consume 没清空" }
    }
}
