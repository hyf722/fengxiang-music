package com.shiyin.app.player

import android.net.Uri
import java.io.File
import android.content.Context
import android.annotation.SuppressLint
import androidx.media3.common.AudioAttributes
import androidx.media3.common.C
import androidx.media3.common.MediaItem
import androidx.media3.common.MediaMetadata
import androidx.media3.common.Player
import androidx.media3.datasource.DefaultHttpDataSource
import androidx.media3.exoplayer.ExoPlayer
import androidx.media3.exoplayer.source.DefaultMediaSourceFactory
import com.shiyin.app.data.HistoryStore
import com.shiyin.app.data.Api
import com.shiyin.app.data.Track
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancelChildren
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.launch

/**
 * 全局播放器。
 *
 * 只维护一个 ExoPlayer 实例：迷你播放条和全屏播放页读同一份状态，
 * 后台服务也挂在同一个实例上，不会出现「界面以为在播、实际没声音」。
 */
@SuppressLint("UnsafeOptInUsageError")
object PlayerHolder {

    private var player: ExoPlayer? = null
    private var appContext: Context? = null
    private val autoNextScope = CoroutineScope(SupervisorJob() + Dispatchers.Main.immediate)
    private var playGeneration = 0

    fun generation(): Int = playGeneration

    /** 当前曲目（null 表示还没选歌） */
    private val _current = MutableStateFlow<Track?>(null)
    val current: StateFlow<Track?> = _current

    private val _playing = MutableStateFlow(false)
    val playing: StateFlow<Boolean> = _playing

    private val _loading = MutableStateFlow(false)
    val loading: StateFlow<Boolean> = _loading

    private var queue: List<Track> = emptyList()
    private var index = -1

    /** 队列面板要能观察：队列内容和当前是第几首 */
    private val _queue = MutableStateFlow<List<Track>>(emptyList())
    val queueFlow: StateFlow<List<Track>> = _queue

    private val _index = MutableStateFlow(-1)
    val indexFlow: StateFlow<Int> = _index

    private fun syncQueue() {
        _queue.value = queue
        _index.value = index
    }

    /** 播放失败/需要重新匹配时回调，由界面决定要不要提示 */
    var onError: ((String) -> Unit)? = null

    fun ensure(context: Context): ExoPlayer {
        player?.let { return it }
        val httpFactory = DefaultHttpDataSource.Factory()
            // 音频走服务器中转，需要登录态
            .setDefaultRequestProperties(mapOf("Cookie" to Api.cookieHeader()))
            .setConnectTimeoutMs(15_000)
            .setReadTimeoutMs(30_000)
            .setAllowCrossProtocolRedirects(true)

        val p = ExoPlayer.Builder(context.applicationContext)
            .setMediaSourceFactory(DefaultMediaSourceFactory(httpFactory))
            .setAudioAttributes(
                AudioAttributes.Builder()
                    .setContentType(C.AUDIO_CONTENT_TYPE_MUSIC)
                    .setUsage(C.USAGE_MEDIA)
                    .build(),
                true,
            )
            .setHandleAudioBecomingNoisy(true)
            .build()
            .apply {
                addListener(object : Player.Listener {
                    override fun onIsPlayingChanged(isPlaying: Boolean) {
                        _playing.value = isPlaying
                    }

                    override fun onPlaybackStateChanged(state: Int) {
                        _loading.value = state == Player.STATE_BUFFERING
                        if (state == Player.STATE_ENDED) {
                            _playing.value = false
                            autoAdvance()
                        }
                    }

                    override fun onPlayerError(error: androidx.media3.common.PlaybackException) {
                        _playing.value = false
                        _loading.value = false
                        onError?.invoke(error.errorCodeName.ifBlank { "播放失败" })
                    }

                    override fun onMediaItemTransition(mediaItem: MediaItem?, reason: Int) {
                        if (reason == Player.MEDIA_ITEM_TRANSITION_REASON_AUTO) {
                            index = player?.currentMediaItemIndex ?: index
                            queue.getOrNull(index)?.let { _current.value = it }
                            syncQueue()
                        }
                    }
                })
            }
        player = p
        appContext = context.applicationContext
        return p
    }

    fun peek(): ExoPlayer? = player

    fun hasNext(): Boolean = index + 1 < queue.size
    fun hasPrevious(): Boolean = index > 0

    private fun mediaItem(track: Track, uri: String): MediaItem {
        val cover = track.cover.takeIf { it.isNotBlank() }
        val metadata = MediaMetadata.Builder()
            .setTitle(track.title)
            .setArtist(track.artists)
            .setAlbumTitle(track.album)
            .apply {
                if (cover != null) setArtworkUri(Uri.parse(Api.imageUrl(cover)))
            }
            .build()
        return MediaItem.Builder()
            .setUri(uri)
            .setMediaMetadata(metadata)
            .build()
    }

    /** 播放某一首，list 非空时把它作为播放队列 */
    fun play(context: Context, track: Track, list: List<Track> = emptyList()) {
        playGeneration++
        val p = ensure(context)
        if (list.isNotEmpty()) {
            queue = list
            // 匹配后的 track id 是新生成的；按 id 找不到时用原曲名/歌手回退，
            // 否则点第 5 首会被当成第 1 首，下一首/上一首全乱。
            val byId = list.indexOfFirst { it.id == track.id }
            val byOrigin = if (byId < 0 && track.originTitle.isNotBlank()) {
                list.indexOfFirst {
                    it.originTitle == track.originTitle &&
                        it.originArtists == track.originArtists
                }
            } else -1
            index = when {
                byId >= 0 -> byId
                byOrigin >= 0 -> byOrigin
                else -> 0
            }
        } else {
            queue = listOf(track)
            index = 0
        }
        _current.value = track
        syncQueue()
        // 记一条最近播放（发现页的轨道用它）
        runCatching { HistoryStore.remember(context, track) }
        // 已经下载到本机的直接读文件，不再走网络中转
        if (track.localPath.isNotBlank()) {
            p.setMediaItem(mediaItem(track, Uri.fromFile(File(track.localPath)).toString()))
        } else {
            val path = track.streamPath
            if (path.isEmpty()) {
                onError?.invoke("这首没有可播地址")
                return
            }
            p.setMediaItem(mediaItem(track, Api.absolute(path)))
        }
        p.prepare()
        p.playWhenReady = true
    }

    fun toggle(context: Context) {
        val p = ensure(context)
        if (p.playerError != null) {
            val current = _current.value
            if (current != null) play(context, current, queue)
            return
        }
        if (p.isPlaying) p.pause() else p.play()
    }

    fun pause() {
        player?.pause()
    }

    fun seekTo(ms: Long) {
        player?.seekTo(ms)
    }

    fun positionMs(): Long = player?.currentPosition ?: 0L

    fun durationMs(): Long = player?.duration?.takeIf { it > 0 } ?: 0L

    /** 插到当前这首后面（「下一首播放」）。ExoPlayer 只放单曲，队列由我们自己维护 */
    fun insertNext(track: Track) {
        if (queue.isEmpty()) {
            queue = listOf(track)
            index = 0
        } else {
            val at = (index + 1).coerceIn(0, queue.size)
            val next = queue.toMutableList()
            next.removeAll { it.id == track.id }
            val insertAt = at.coerceIn(0, next.size)
            next.add(insertAt, track)
            queue = next
            index = next.indexOfFirst { it.id == _current.value?.id }.coerceAtLeast(0)
        }
        syncQueue()
    }

    /** 点队列里的某一首直接跳过去 */
    fun jumpTo(context: Context, position: Int) {
        val target = queue.getOrNull(position) ?: return
        index = position
        play(context, target, queue)
    }

    /** 下一首；队列到底时返回 false，交给界面决定（例如列表播放完） */
    fun next(context: Context): Boolean {
        if (index + 1 >= queue.size) return false
        index += 1
        val targetIndex = index
        val target = queue.getOrNull(targetIndex) ?: return false
        autoNextScope.launch {
            // 连续点下一首时，只让最后一次生效
            if (index != targetIndex) return@launch
            Playback.play(context, target, queue)
        }
        return true
    }

    fun prev(context: Context): Boolean {
        if (index - 1 < 0) return false
        index -= 1
        val targetIndex = index
        val target = queue.getOrNull(targetIndex) ?: return false
        autoNextScope.launch {
            if (index != targetIndex) return@launch
            Playback.play(context, target, queue)
        }
        return true
    }

    /** 换一条可播链接（原链接失效时用），保持播放位置 */
    fun replaceCurrent(context: Context, fresh: Track) {
        val p = ensure(context)
        val pos = p.currentPosition
        val wasPlaying = p.isPlaying
        _current.value = fresh
        val path = fresh.streamPath
        if (path.isEmpty()) return
        p.setMediaItem(mediaItem(fresh, Api.absolute(path)))
        p.prepare()
        p.seekTo(pos)
        if (wasPlaying) p.play()
    }

    fun release() {
        autoNextScope.coroutineContext.cancelChildren()
        player?.release()
        player = null
        appContext = null
    }

    /** 退出登录/换账号：停掉旧 Cookie 的播放器和队列 */
    fun reset() {
        playGeneration++
        release()
        queue = emptyList()
        index = -1
        _current.value = null
        _playing.value = false
        _loading.value = false
        _queue.value = emptyList()
        _index.value = -1
    }

    private fun autoAdvance() {
        val ctx = appContext ?: return
        val nextIndex = index + 1
        if (nextIndex >= queue.size) return
        val expectedIndex = index
        val expectedId = _current.value?.id
        autoNextScope.launch {
            if (index != expectedIndex || _current.value?.id != expectedId) return@launch
            Playback.play(ctx, queue[nextIndex], queue)
        }
    }
}
