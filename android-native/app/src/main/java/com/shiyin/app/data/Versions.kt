package com.shiyin.app.data

/**
 * 版本切片：同一首歌的不同版本，标题往往是「晴天」加后缀。
 * 把后缀摘出来当版本名，剩下的当「基准曲名」用来分组。
 *
 * 规则和网页端 utils/versions.ts 保持一致，两端看到的版本数才对得上。
 */
object Versions {

    private val BRACKET = Regex("""[（(\[【]([^）)\]】]*)[）)\]】]""")
    private val TAIL = Regex("""\s*[-–—|]\s*.*$""")
    private val NON_WORD = Regex("""[^\w\u4e00-\u9fff]+""")
    private val LEAD_SPLIT = Regex("""[,/&、]""")

    /** 去掉所有括号块与首尾空白，用于粗分组 */
    fun stripBrackets(title: String): String = title
        .replace(BRACKET, " ")
        .replace(TAIL, " ")
        .replace(Regex("""\s+"""), " ")
        .trim()

    /** 归一化：只留文字数字，用于跨写法匹配 */
    fun normTitle(title: String): String =
        stripBrackets(title).lowercase().replace(NON_WORD, "")

    /** 基准曲名：「晴天 (Live)」→「晴天」 */
    fun baseTitle(title: String): String {
        var text = title.replace(BRACKET, " ").replace(TAIL, " ")
        text = text.replace(Regex("""\s+"""), " ").trim()
        if (text.isEmpty()) text = stripBrackets(title).ifEmpty { title }
        return text
    }

    /** 版本名：括号里的后缀 / 分隔符后的部分；都没有就是「原版」 */
    fun versionLabel(title: String): String {
        val raw = title.trim()
        val parts = mutableListOf<String>()
        BRACKET.findAll(raw).forEach { m ->
            val g = m.groupValues.getOrNull(1)?.trim().orEmpty()
            if (g.isNotEmpty()) parts.add(g)
        }
        val tail = Regex("""\s*[-–—|]\s*(.+)$""").find(raw)?.groupValues?.getOrNull(1)?.trim()
        if (!tail.isNullOrEmpty()) parts.add(tail)
        val text = parts.joinToString(" · ")
        if (text.isEmpty()) return "原版"
        return if (text.length > 22) text.take(22) + "…" else text
    }

    /** 两个曲名是不是同一首歌的不同版本 */
    fun sameSong(a: String, b: String): Boolean {
        val na = normTitle(a)
        val nb = normTitle(b)
        if (na.isEmpty() || nb.isEmpty()) return false
        return na == nb || na.startsWith(nb) || nb.startsWith(na)
    }

    /** 主歌手（「周杰伦/费玉清」→「周杰伦」）并归一化 */
    private fun leadArtist(artists: String?): String {
        val first = artists.orEmpty().split(LEAD_SPLIT).firstOrNull().orEmpty()
        return first.lowercase().replace(NON_WORD, "")
    }

    /**
     * 同一首歌的不同版本：曲名一致 **且** 歌手有重叠。
     * 只按曲名分组太松——「小雪」有任贤齐和音阙诗听两首完全不同的歌。
     */
    fun isVersionOf(a: Track, b: Track): Boolean {
        if (!sameSong(a.title, b.title)) return false
        val aa = leadArtist(a.artists)
        val ba = leadArtist(b.artists)
        if (aa.isEmpty() || ba.isEmpty()) return true
        return aa == ba || aa.contains(ba) || ba.contains(aa)
    }

    data class VersionItem(val track: Track, val label: String, val rank: Int)

    /** 给某个曲目找出同列表内它的所有版本（含自己，自己置顶） */
    fun versionsOf(track: Track, pool: List<Track>): List<VersionItem> {
        val items = mutableListOf<VersionItem>()
        pool.forEach { t ->
            if (t.id == track.id) return@forEach
            if (!isVersionOf(track, t)) return@forEach
            if (items.any { it.track.id == t.id }) return@forEach
            val label = versionLabel(t.title)
            val rank = when {
                label == "原版" -> 0
                Regex("""^live|现场|演唱会""", RegexOption.IGNORE_CASE).containsMatchIn(label) -> 4
                Regex("""伴奏|纯音乐|instrumental""", RegexOption.IGNORE_CASE).containsMatchIn(label) -> 6
                else -> 10
            }
            items.add(VersionItem(t, label, rank))
        }

        // 当前这一版放最前
        items.add(0, VersionItem(track, versionLabel(track.title), -1))

        // 同名的版本（三首都是「原版」）补上歌手名区分
        val seen = items.groupingBy { it.label }.eachCount()
        items.forEach { it ->
            if ((seen[it.label] ?: 0) > 1) {
                val singer = it.track.artists.split(LEAD_SPLIT).firstOrNull()?.trim().orEmpty()
                if (singer.isNotEmpty() && !it.label.contains(singer)) {
                    items[items.indexOf(it)] = it.copy(label = "${it.label} · $singer")
                }
            }
        }

        return items.sortedWith(
            compareBy<VersionItem> { it.rank }
                .thenByDescending { if (it.track.lossless) 1 else 0 },
        )
    }

    /** 某个列表里有几版（列表徽标用这个，数字才和眼前看到的一致） */
    fun countIn(track: Track, list: List<Track>): Int = versionsOf(track, list).size
}
