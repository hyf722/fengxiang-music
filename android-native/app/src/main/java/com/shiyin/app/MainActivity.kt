package com.shiyin.app

import android.Manifest
import android.annotation.SuppressLint
import android.content.Intent
import android.os.Build
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.contract.ActivityResultContracts
import com.shiyin.app.data.ShareInbox
import com.shiyin.app.player.PlaybackService
import com.shiyin.app.ui.AppRoot
import com.shiyin.app.ui.theme.ShiyinTheme

class MainActivity : ComponentActivity() {

    private val notifPermission =
        registerForActivityResult(ActivityResultContracts.RequestPermission()) { }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()

        setContent {
            ShiyinTheme {
                AppRoot()
            }
        }

        // 冷启动时也要处理：从别的 App 直接「分享到蜂享音乐」会带 ACTION_SEND 进来
        handleShare(intent)
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        setIntent(intent)
        handleShare(intent)
    }

    /** 把分享过来的文本/链接交给界面，由它弹「导入歌单」确认 */
    private fun handleShare(intent: Intent?) {
        if (intent?.action != Intent.ACTION_SEND) return
        val text = intent.getStringExtra(Intent.EXTRA_TEXT) ?: return
        ShareInbox.push(text)
    }

    @SuppressLint("InlinedApi")
    private fun isNotificationGranted(): Boolean =
        checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) ==
            android.content.pm.PackageManager.PERMISSION_GRANTED

    /** 首次真正开始播放时再问通知权限，别一进登录页就要权限。 */
    @SuppressLint("InlinedApi")
    fun ensureNotificationPermission() {
        if (Build.VERSION.SDK_INT < 33 || isNotificationGranted()) return
        val prefs = getSharedPreferences("shiyin_native", MODE_PRIVATE)
        if (prefs.getBoolean("notif_asked", false)) return
        prefs.edit().putBoolean("notif_asked", true).apply()
        notifPermission.launch(Manifest.permission.POST_NOTIFICATIONS)
    }

    /** 播放时拉起前台服务，保证切后台/息屏不断 */
    fun startPlaybackService() {
        startService(Intent(this, PlaybackService::class.java))
    }
}
