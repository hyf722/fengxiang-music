package com.shiyin.app.data

import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow

/**
 * 别的 App「分享」过来的内容暂存处。
 *
 * 在网易云 / QQ音乐 里对歌单点「分享 → 蜂享音乐」，系统会把链接通过 ACTION_SEND
 * 交给 MainActivity；那边丢进来，AppRoot 看到非空就弹导入确认。
 *
 * 用 StateFlow 而不是回调，是为了让「冷启动」和「App 已在后台」两种情况走同一条路。
 */
object ShareInbox {
    private val _link = MutableStateFlow<String?>(null)
    val link: StateFlow<String?> = _link

    fun push(raw: String?) {
        var text = raw?.trim().orEmpty()
        if (text.isEmpty()) return
        // 分享出来的常常是「【歌单】某某的音乐  https://...」，把链接抠出来
        val url = Regex("""https?://\S+""").find(text)?.value
        if (url != null) text = url.trimEnd('。', '，', '）', ')', '」')
        _link.value = text
    }

    fun consume() {
        _link.value = null
    }
}
