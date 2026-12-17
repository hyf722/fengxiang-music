package com.shiyin.app.player

import android.content.Context
import com.shiyin.app.data.Api
import com.shiyin.app.data.Track

/**
 * 播放入口。
 *
 * 榜单和公开歌单里的曲目只有平台侧 id，没有直链；这里统一处理：
 * 有链接直接播，没链接先走单曲匹配再播。界面只管调 play()。
 */
object Playback {

    /** 匹配中状态，界面可以显示转圈 */
    private val resolving = mutableSetOf<String>()
    private var seq = 0

    fun isResolving(trackId: String) = synchronized(resolving) { resolving.contains(trackId) }

    suspend fun play(
        context: Context,
        track: Track,
        queue: List<Track> = emptyList(),
        onResolved: ((Track) -> Unit)? = null,
    ) {
        val mySeq = synchronized(this) { seq += 1; seq }
        val myGeneration = PlayerHolder.generation()
        // 已下载到本机的直接播文件，别再走匹配
        if (track.localPath.isNotBlank() || track.url != null) {
            PlayerHolder.play(context, track, queue)
            return
        }
        synchronized(resolving) { resolving.add(track.id) }
        try {
            val fresh = Api.resolveTrack(track)
            // 这期间用户又点了别的歌：这一轮作废，避免 A 匹配完把 B 顶掉
            synchronized(this) { if (mySeq != seq) return }
            if (PlayerHolder.generation() != myGeneration) return
            if (fresh == null) {
                PlayerHolder.onError?.invoke("没能找到可播版本")
                return
            }
            // 队列里同位置的条目换成带链接的版本，下一首才不会又去匹配一遍
            val newQueue = if (queue.isEmpty()) emptyList() else queue.map {
                if (it.id == track.id) fresh else it
            }
            PlayerHolder.play(context, fresh, newQueue.ifEmpty { queue })
            onResolved?.invoke(fresh)
        } catch (e: Exception) {
            PlayerHolder.onError?.invoke(e.message ?: "匹配失败")
        } finally {
            synchronized(resolving) { resolving.remove(track.id) }
        }
    }
}
