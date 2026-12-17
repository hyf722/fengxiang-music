package com.shiyin.app.player

import android.content.Intent
import android.content.Context
import android.annotation.SuppressLint
import androidx.media3.common.ForwardingPlayer
import androidx.media3.common.Player
import androidx.media3.session.MediaSession
import androidx.media3.session.MediaSessionService

/**
 * 后台播放服务。
 *
 * 挂一个 MediaSession 在全局 ExoPlayer 上：通知栏、锁屏、蓝牙耳机
 * 的控制都走这里。没有它，切到后台或息屏音乐就断。
 */
@SuppressLint("UnsafeOptInUsageError")
class PlaybackService : MediaSessionService() {

    private var session: MediaSession? = null

    override fun onCreate() {
        super.onCreate()
        val player = PlayerHolder.ensure(this)
        val s = MediaSession.Builder(this, QueuePlayer(player, applicationContext)).build()
        session = s
        // 通知栏/锁屏/蓝牙控制器和前台服务都由 service 管理；不注册 session
        // 系统不会创建媒体通知，后台播放也会被系统按 app idle 停掉。
        addSession(s)
    }

    override fun onGetSession(controllerInfo: MediaSession.ControllerInfo): MediaSession? =
        // 只接受系统媒体控制/本应用等可信控制器，避免任意第三方 App 通过导出的
        // MediaSessionService 控制播放。
        if (controllerInfo.isTrusted) session else null

    override fun onTaskRemoved(rootIntent: Intent?) {
        // 用户划掉任务时停播，避免后台偷偷跑
        PlayerHolder.pause()
        stopSelf()
        super.onTaskRemoved(rootIntent)
    }

    override fun onDestroy() {
        session?.let {
            removeSession(it)
            it.release()
        }
        session = null
        super.onDestroy()
    }

    /** 把“队列里的上一首/下一首”暴露给通知栏、锁屏和蓝牙控制器。 */
    private class QueuePlayer(player: Player, private val appContext: Context) : ForwardingPlayer(player) {
        override fun getAvailableCommands(): Player.Commands {
            val builder = super.getAvailableCommands().buildUpon()
            builder.addIf(Player.COMMAND_SEEK_TO_NEXT, PlayerHolder.hasNext())
            builder.addIf(Player.COMMAND_SEEK_TO_NEXT_MEDIA_ITEM, PlayerHolder.hasNext())
            builder.addIf(Player.COMMAND_SEEK_TO_PREVIOUS, PlayerHolder.hasPrevious())
            builder.addIf(Player.COMMAND_SEEK_TO_PREVIOUS_MEDIA_ITEM, PlayerHolder.hasPrevious())
            return builder.build()
        }

        override fun isCommandAvailable(command: Int): Boolean = when (command) {
            Player.COMMAND_SEEK_TO_NEXT,
            Player.COMMAND_SEEK_TO_NEXT_MEDIA_ITEM -> PlayerHolder.hasNext()
            Player.COMMAND_SEEK_TO_PREVIOUS,
            Player.COMMAND_SEEK_TO_PREVIOUS_MEDIA_ITEM -> PlayerHolder.hasPrevious()
            else -> super.isCommandAvailable(command)
        }

        override fun seekToNext() {
            PlayerHolder.next(appContext)
        }

        override fun seekToNextMediaItem() {
            PlayerHolder.next(appContext)
        }

        override fun seekToPrevious() {
            PlayerHolder.prev(appContext)
        }

        override fun seekToPreviousMediaItem() {
            PlayerHolder.prev(appContext)
        }
    }
}
