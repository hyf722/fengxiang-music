package com.shiyin.app.ui

import android.Manifest
import android.content.ContentValues
import android.content.Context
import android.content.pm.PackageManager
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.os.Build
import android.os.Environment
import android.provider.MediaStore
import android.util.Base64
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.rounded.ArrowBack
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.shiyin.app.data.Api
import com.shiyin.app.ui.theme.Brand
import com.shiyin.app.ui.theme.Ink
import com.shiyin.app.ui.theme.Line
import com.shiyin.app.ui.theme.OnBrand
import com.shiyin.app.ui.theme.Surface
import com.shiyin.app.ui.theme.Text3
import com.shiyin.app.ui.theme.Text4
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import org.json.JSONObject
import java.io.File

/** 可绑定的平台：标签 + 后端 provider 名 */
private data class BindOption(val label: String, val provider: String)

private val OPTIONS = listOf(
    BindOption("QQ音乐", "wechat"),
    BindOption("网易云", "netease"),
    BindOption("B站", "bilibili"),
)

/**
 * 扫码绑定平台账号。
 *
 * 手机上没法「用自己扫自己屏幕」，所以这里的路径是：
 *   1. 显示二维码 → 点「保存到相册」
 *   2. 打开对应平台 App → 扫一扫 → 右上角「相册」→ 选刚存的图
 *   3. 回到这里，状态会自动变成「已扫码 → 登录成功」
 * 也可以直接用另一台设备扫。
 */
@Composable
fun BindScreen(onBack: () -> Unit, onBound: () -> Unit) {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()

    var provider by remember { mutableStateOf(OPTIONS[0]) }
    var bitmap by remember { mutableStateOf<Bitmap?>(null) }
    var state by remember { mutableStateOf("loading") }
    var message by remember { mutableStateOf("") }
    var reloadKey by remember { mutableStateOf(0) }

    // 旧系统存图要权限；Android 10+ 走 MediaStore 不需要
    var pendingSave by remember { mutableStateOf<Bitmap?>(null) }
    val permLauncher = rememberLauncherForActivityResult(
        ActivityResultContracts.RequestPermission(),
    ) { granted ->
        val bmp = pendingSave
        pendingSave = null
        if (granted && bmp != null) {
            if (saveToGallery(context, bmp)) message = "已保存到相册，去平台 App 里相册扫码"
            else message = "保存失败，可以直接用另一台设备扫"
        } else {
            message = "没有存储权限，改用另一台设备扫吧"
        }
    }

    // 换平台 / 重试时重新取码
    LaunchedEffect(provider, reloadKey) {
        bitmap = null
        state = "loading"
        message = ""
        try {
            val o = Api.loginStart(provider.provider)
            bitmap = decodeDataUri(o.optString("image"))
            state = o.optString("state", "waiting")
        } catch (e: Exception) {
            state = "failed"
            message = e.message ?: "取二维码失败"
        }
    }

    // 轮询到有结果为止
    LaunchedEffect(provider, reloadKey, state) {
        if (state == "success" || state == "failed" || state == "expired") return@LaunchedEffect
        while (true) {
            delay(2000)
            val r = runCatching { Api.loginPoll(provider.provider) }.getOrNull() ?: continue
            val s = r.optString("state")
            when (s) {
                "success" -> {
                    state = "success"
                    message = "绑定成功"
                    onBound()
                    return@LaunchedEffect
                }
                "scanned" -> {
                    state = "scanned"
                    message = "已扫码，请在手机上确认"
                }
                "failed", "expired" -> {
                    state = s
                    message = r.optString("message").ifBlank { "二维码已失效，点「换一张」" }
                    return@LaunchedEffect
                }
            }
        }
    }

    Column(Modifier.fillMaxSize().background(MaterialTheme.colorScheme.background)) {
        Row(
            Modifier.fillMaxWidth().padding(start = 4.dp, top = 4.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            IconButton(onClick = onBack) {
                Icon(Icons.AutoMirrored.Rounded.ArrowBack, contentDescription = "返回", tint = Ink)
            }
            Text("绑定平台账号", style = MaterialTheme.typography.titleMedium, color = Ink)
        }

        // 平台切换
        Row(
            Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 8.dp),
            horizontalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            OPTIONS.forEach { opt ->
                val on = opt.provider == provider.provider
                Text(
                    opt.label,
                    fontSize = 12.5.sp,
                    color = if (on) OnBrand else Text3,
                    fontWeight = if (on) FontWeight.Medium else FontWeight.Normal,
                    modifier = Modifier
                        .clip(RoundedCornerShape(999.dp))
                        .background(if (on) Brand else Surface)
                        .clickable { provider = opt }
                        .padding(horizontal = 14.dp, vertical = 7.dp),
                )
            }
        }

        Box(Modifier.fillMaxWidth().weight(1f), Alignment.Center) {
            Column(horizontalAlignment = Alignment.CenterHorizontally) {
                Box(
                    Modifier
                        .size(228.dp)
                        .clip(RoundedCornerShape(14.dp))
                        .background(androidx.compose.ui.graphics.Color.White),
                    Alignment.Center,
                ) {
                    val bmp = bitmap
                    when {
                        bmp != null -> Image(
                            bitmap = bmp.asImageBitmap(),
                            contentDescription = "登录二维码",
                            modifier = Modifier.size(208.dp),
                        )
                        state == "loading" -> CircularProgressIndicator(
                            Modifier.size(24.dp), color = Brand, strokeWidth = 2.dp,
                        )
                        else -> Text("二维码加载失败", color = Text4)
                    }
                }

                Spacer(Modifier.height(14.dp))
                Text(
                    when (state) {
                        "loading" -> "正在获取二维码…"
                        "success" -> "绑定成功"
                        "scanned" -> "已扫码，请在手机上确认"
                        "expired", "failed" -> "二维码已失效"
                        else -> "用 ${provider.label} App 扫这个码"
                    },
                    style = MaterialTheme.typography.bodyMedium,
                    color = if (state == "success") Brand else Ink,
                )
                if (message.isNotEmpty()) {
                    Spacer(Modifier.height(4.dp))
                    Text(message, fontSize = 12.sp, color = Text4, textAlign = TextAlign.Center)
                }

                Spacer(Modifier.height(16.dp))
                Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                    val bmp = bitmap
                    if (bmp != null) {
                        Text(
                            "保存到相册",
                            fontSize = 13.sp,
                            color = OnBrand,
                            fontWeight = FontWeight.Medium,
                            modifier = Modifier
                                .clip(RoundedCornerShape(999.dp))
                                .background(Brand)
                                .clickable {
                                    if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q ||
                                        context.checkSelfPermission(Manifest.permission.WRITE_EXTERNAL_STORAGE) ==
                                        PackageManager.PERMISSION_GRANTED
                                    ) {
                                        if (saveToGallery(context, bmp)) {
                                            message = "已保存到相册，去平台 App 里相册扫码"
                                        } else {
                                            message = "保存失败，改用另一台设备扫"
                                        }
                                    } else {
                                        pendingSave = bmp
                                        permLauncher.launch(Manifest.permission.WRITE_EXTERNAL_STORAGE)
                                    }
                                }
                                .padding(horizontal = 18.dp, vertical = 10.dp),
                        )
                    }
                    Text(
                        "换一张",
                        fontSize = 13.sp,
                        color = Text3,
                        modifier = Modifier
                            .clip(RoundedCornerShape(999.dp))
                            .background(Surface)
                            .clickable { reloadKey += 1 }
                            .padding(horizontal = 18.dp, vertical = 10.dp),
                    )
                }

                Spacer(Modifier.height(22.dp))
                Column(
                    Modifier.padding(horizontal = 32.dp),
                    horizontalAlignment = Alignment.CenterHorizontally,
                ) {
                    StepText("1", "点「保存到相册」存下这张二维码")
                    StepText("2", "打开${provider.label} App →「扫一扫」→ 右上角「相册」→ 选刚存的图")
                    StepText("3", "在手机上点「确认登录」，这里会自动变成绑定成功")
                }
            }
        }

        Spacer(Modifier.height(10.dp))
    }
}

@Composable
private fun StepText(index: String, text: String) {
    Row(
        Modifier.fillMaxWidth().padding(vertical = 3.dp),
        verticalAlignment = Alignment.Top,
    ) {
        Text(
            index,
            fontSize = 11.sp,
            color = Brand,
            modifier = Modifier.width(16.dp),
        )
        Text(text, fontSize = 11.5.sp, color = Text4, modifier = Modifier.weight(1f))
    }
}

/** data:image/png;base64,... → Bitmap */
private fun decodeDataUri(uri: String): Bitmap? {
    if (!uri.startsWith("data:")) return null
    val idx = uri.indexOf("base64,")
    if (idx < 0) return null
    return runCatching {
        val bytes = Base64.decode(uri.substring(idx + 7), Base64.DEFAULT)
        BitmapFactory.decodeByteArray(bytes, 0, bytes.size)
    }.getOrNull()
}

/** 存到系统相册（Pictures/蜂享音乐），平台 App 的「相册」才能选到 */
private fun saveToGallery(context: Context, bitmap: Bitmap): Boolean = runCatching {
    if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
        val values = ContentValues().apply {
            put(MediaStore.Images.Media.DISPLAY_NAME, "shiyin-qr-${System.currentTimeMillis()}.png")
            put(MediaStore.Images.Media.MIME_TYPE, "image/png")
            put(MediaStore.Images.Media.RELATIVE_PATH, "${Environment.DIRECTORY_PICTURES}/蜂享音乐")
        }
        val uri = context.contentResolver.insert(MediaStore.Images.Media.EXTERNAL_CONTENT_URI, values)
            ?: return false
        context.contentResolver.openOutputStream(uri)?.use {
            bitmap.compress(Bitmap.CompressFormat.PNG, 100, it)
        } ?: return false
        true
    } else {
        @Suppress("DEPRECATION")
        val dir = File(
            Environment.getExternalStoragePublicDirectory(Environment.DIRECTORY_PICTURES),
            "蜂享音乐",
        )
        if (!dir.exists()) dir.mkdirs()
        val file = File(dir, "shiyin-qr-${System.currentTimeMillis()}.png")
        file.outputStream().use { bitmap.compress(Bitmap.CompressFormat.PNG, 100, it) }
        // 让相册立刻看得见
        android.media.MediaScannerConnection.scanFile(context, arrayOf(file.absolutePath), null, null)
        true
    }
}.getOrDefault(false)

/** 供外部分享导入复用：判断一个链接像不像受支持的平台歌单 */
fun looksLikeMusicLink(text: String): Boolean =
    Regex("""https?://""", RegexOption.IGNORE_CASE).containsMatchIn(text) &&
        Regex("""(163|qq\.com|y\.qq|kuwo|kugou|music\.douyin|qishui)""", RegexOption.IGNORE_CASE)
            .containsMatchIn(text)

/** 未使用提示里要用的 provider 名 → 中文 */
fun providerLabel(provider: String): String = when (provider) {
    "wechat", "qq" -> "QQ音乐"
    "netease" -> "网易云"
    "bilibili" -> "B站"
    else -> provider
}

@Suppress("unused")
private val _unused = JSONObject()
