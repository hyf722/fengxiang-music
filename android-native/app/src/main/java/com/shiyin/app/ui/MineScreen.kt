package com.shiyin.app.ui

import android.content.Context
import android.widget.Toast
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.TextButton
import androidx.compose.runtime.getValue
import androidx.compose.runtime.setValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.ui.platform.LocalContext
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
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
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.rounded.Logout
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.shiyin.app.data.Playlists
import com.shiyin.app.data.HistoryStore
import com.shiyin.app.data.Downloads
import com.shiyin.app.data.Api
import com.shiyin.app.data.User
import com.shiyin.app.ui.theme.Brand
import com.shiyin.app.ui.theme.BrandSoft
import com.shiyin.app.ui.theme.Ink
import com.shiyin.app.ui.theme.Line
import com.shiyin.app.ui.theme.Text3
import com.shiyin.app.ui.theme.Text4
import kotlinx.coroutines.launch

/** 「我的」：账号信息 + 服务器 + 退出 */
@Composable
fun MineScreen(
    user: User,
    onLoggedOut: () -> Unit,
    onOpenDownloads: () -> Unit,
    onOpenBind: () -> Unit,
) {
    val scope = rememberCoroutineScope()
    val context = LocalContext.current
    val prefs = remember { context.getSharedPreferences("shiyin_native", Context.MODE_PRIVATE) }
    var editServer by remember { mutableStateOf(false) }
    var serverDraft by remember { mutableStateOf(Api.baseUrl) }
    var showPwd by remember { mutableStateOf(false) }
    var showDelete by remember { mutableStateOf(false) }
    var oldPwd by remember { mutableStateOf("") }
    var newPwd by remember { mutableStateOf("") }
    var newPwd2 by remember { mutableStateOf("") }
    var deletePwd by remember { mutableStateOf("") }
    var busy by remember { mutableStateOf(false) }

    Column(
        Modifier
            .fillMaxSize()
            .background(MaterialTheme.colorScheme.background)
            .verticalScroll(rememberScrollState()),
    ) {
        Column(Modifier.padding(horizontal = 16.dp, vertical = 16.dp)) {
            Text("我的", style = MaterialTheme.typography.titleLarge, fontSize = 23.sp)
        }

        // 账号卡片
        Surface(
            color = MaterialTheme.colorScheme.surface,
            shape = RoundedCornerShape(14.dp),
            modifier = Modifier
                .fillMaxWidth()
                .padding(horizontal = 16.dp),
        ) {
            Row(
                Modifier.padding(16.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Box(
                    Modifier
                        .size(48.dp)
                        .background(BrandSoft, RoundedCornerShape(24.dp)),
                    contentAlignment = Alignment.Center,
                ) {
                    Text(
                        user.name.take(1).uppercase(),
                        color = Brand,
                        fontSize = 20.sp,
                        fontWeight = FontWeight.Bold,
                    )
                }
                Spacer(Modifier.width(14.dp))
                Column {
                    Text(
                        user.name,
                        style = MaterialTheme.typography.titleMedium,
                        color = Ink,
                    )
                    Spacer(Modifier.height(3.dp))
                    Text(
                        if (user.role == "owner") "管理员" else "成员",
                        style = MaterialTheme.typography.bodySmall,
                        color = Text4,
                    )
                }
            }
        }

        Spacer(Modifier.height(14.dp))

        // 服务器信息：点一下可以改地址（自建的人可能换域名或端口）
        Surface(
            color = MaterialTheme.colorScheme.surface,
            shape = RoundedCornerShape(14.dp),
            modifier = Modifier
                .fillMaxWidth()
                .padding(horizontal = 16.dp)
                .clickable {
                    serverDraft = Api.baseUrl
                    editServer = true
                },
        ) {
            Row(
                Modifier.padding(16.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Column(Modifier.weight(1f)) {
                    Text("服务器", style = MaterialTheme.typography.titleSmall, color = Ink)
                    Spacer(Modifier.height(5.dp))
                    Text(Api.baseUrl, style = MaterialTheme.typography.bodySmall, color = Text3)
                }
                Text("修改", style = MaterialTheme.typography.labelSmall, color = Brand)
            }
        }

        Spacer(Modifier.height(14.dp))

        // 绑定平台账号（扫码）
        Surface(
            color = MaterialTheme.colorScheme.surface,
            shape = RoundedCornerShape(14.dp),
            modifier = Modifier
                .fillMaxWidth()
                .padding(horizontal = 16.dp)
                .clickable { onOpenBind() },
        ) {
            Row(
                Modifier.padding(16.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Column(Modifier.weight(1f)) {
                    Text("绑定平台账号", style = MaterialTheme.typography.titleSmall, color = Ink)
                    Spacer(Modifier.height(5.dp))
                    Text(
                        "扫码绑定 QQ音乐 / 网易云，歌单自动同步",
                        style = MaterialTheme.typography.bodySmall,
                        color = Text3,
                    )
                }
                Text("去绑定", style = MaterialTheme.typography.labelSmall, color = Brand)
            }
        }

        Spacer(Modifier.height(14.dp))

        // 账号安全
        Surface(
            color = MaterialTheme.colorScheme.surface,
            shape = RoundedCornerShape(14.dp),
            modifier = Modifier
                .fillMaxWidth()
                .padding(horizontal = 16.dp)
                .clickable { oldPwd = ""; newPwd = ""; newPwd2 = ""; showPwd = true },
        ) {
            Row(Modifier.padding(16.dp), verticalAlignment = Alignment.CenterVertically) {
                Column(Modifier.weight(1f)) {
                    Text("修改密码", style = MaterialTheme.typography.titleSmall, color = Ink)
                    Spacer(Modifier.height(5.dp))
                    Text("改完所有设备都要重新登录", style = MaterialTheme.typography.bodySmall, color = Text3)
                }
                Text("修改", style = MaterialTheme.typography.labelSmall, color = Brand)
            }
        }

        Spacer(Modifier.height(14.dp))

        Surface(
            color = MaterialTheme.colorScheme.surface,
            shape = RoundedCornerShape(14.dp),
            modifier = Modifier
                .fillMaxWidth()
                .padding(horizontal = 16.dp)
                .clickable { deletePwd = ""; showDelete = true },
        ) {
            Row(Modifier.padding(16.dp), verticalAlignment = Alignment.CenterVertically) {
                Column(Modifier.weight(1f)) {
                    Text("注销账号", style = MaterialTheme.typography.titleSmall, color = MaterialTheme.colorScheme.error)
                    Spacer(Modifier.height(5.dp))
                    Text("删除账号、平台绑定和收藏，不可恢复", style = MaterialTheme.typography.bodySmall, color = Text3)
                }
            }
        }

        Spacer(Modifier.height(14.dp))

        // 下载中心
        Surface(
            color = MaterialTheme.colorScheme.surface,
            shape = RoundedCornerShape(14.dp),
            modifier = Modifier
                .fillMaxWidth()
                .padding(horizontal = 16.dp)
                .clickable { onOpenDownloads() },
        ) {
            Row(
                Modifier.padding(16.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Column(Modifier.weight(1f)) {
                    Text("下载中心", style = MaterialTheme.typography.titleSmall, color = Ink)
                    Spacer(Modifier.height(5.dp))
                    Text("下载到本机，没网也能放", style = MaterialTheme.typography.bodySmall, color = Text3)
                }
                Text("进入", style = MaterialTheme.typography.labelSmall, color = Brand)
            }
        }

        Spacer(Modifier.height(14.dp))

        // 本地数据
        Surface(
            color = MaterialTheme.colorScheme.surface,
            shape = RoundedCornerShape(14.dp),
            modifier = Modifier
                .fillMaxWidth()
                .padding(horizontal = 16.dp)
                .clickable {
                    prefs.edit().remove("searchHistory").apply()
                    Toast.makeText(context, "搜索历史已清除", Toast.LENGTH_SHORT).show()
                },
        ) {
            Row(
                Modifier.padding(16.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Column(Modifier.weight(1f)) {
                    Text("清除搜索历史", style = MaterialTheme.typography.titleSmall, color = Ink)
                    Spacer(Modifier.height(5.dp))
                    Text("只是本机的搜索记录，不影响收藏", style = MaterialTheme.typography.bodySmall, color = Text3)
                }
            }
        }

        Spacer(Modifier.height(14.dp))

        // 退出
        Surface(
            color = MaterialTheme.colorScheme.surface,
            shape = RoundedCornerShape(14.dp),
            modifier = Modifier
                .fillMaxWidth()
                .padding(horizontal = 16.dp)
                .clickable {
                    scope.launch {
                        Api.logout()
                        onLoggedOut()
                    }
                },
        ) {
            Row(
                Modifier.padding(16.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Icon(
                    Icons.AutoMirrored.Rounded.Logout,
                    contentDescription = null,
                    tint = MaterialTheme.colorScheme.error,
                    modifier = Modifier.size(18.dp),
                )
                Spacer(Modifier.width(10.dp))
                Text(
                    "退出登录",
                    style = MaterialTheme.typography.bodyLarge,
                    color = MaterialTheme.colorScheme.error,
                )
            }
        }

        Spacer(Modifier.height(20.dp))
        Text(
            "蜂享音乐 2.2.0 · 原生客户端",
            style = MaterialTheme.typography.labelSmall,
            color = Text4,
            modifier = Modifier
                .fillMaxWidth()
                .padding(bottom = 24.dp),
            textAlign = androidx.compose.ui.text.style.TextAlign.Center,
        )
    }
    // 修改密码
    if (showPwd) {
        AlertDialog(
            onDismissRequest = { if (!busy) showPwd = false },
            title = { Text("修改密码") },
            text = {
                Column {
                    OutlinedTextField(
                        value = oldPwd,
                        onValueChange = { oldPwd = it },
                        singleLine = true,
                        label = { Text("当前密码") },
                        visualTransformation = androidx.compose.ui.text.input.PasswordVisualTransformation(),
                        modifier = Modifier.fillMaxWidth(),
                    )
                    Spacer(Modifier.height(8.dp))
                    OutlinedTextField(
                        value = newPwd,
                        onValueChange = { newPwd = it },
                        singleLine = true,
                        label = { Text("新密码（至少 6 位）") },
                        visualTransformation = androidx.compose.ui.text.input.PasswordVisualTransformation(),
                        modifier = Modifier.fillMaxWidth(),
                    )
                    Spacer(Modifier.height(8.dp))
                    OutlinedTextField(
                        value = newPwd2,
                        onValueChange = { newPwd2 = it },
                        singleLine = true,
                        label = { Text("再输一次") },
                        visualTransformation = androidx.compose.ui.text.input.PasswordVisualTransformation(),
                        modifier = Modifier.fillMaxWidth(),
                    )
                }
            },
            confirmButton = {
                TextButton(
                    enabled = !busy && oldPwd.isNotBlank() && newPwd.length >= 6 && newPwd == newPwd2,
                    onClick = {
                        scope.launch {
                            busy = true
                            runCatching { Api.changePassword(oldPwd, newPwd) }
                                .onSuccess {
                                    showPwd = false
                                    Toast.makeText(context, "密码已修改，请重新登录", Toast.LENGTH_LONG).show()
                                    onLoggedOut()
                                }
                                .onFailure {
                                    Toast.makeText(context, it.message ?: "修改失败", Toast.LENGTH_LONG).show()
                                }
                            busy = false
                        }
                    },
                ) { Text(if (busy) "提交中…" else "确定", color = Brand) }
            },
            dismissButton = {
                TextButton(onClick = { showPwd = false }) { Text("取消", color = Text3) }
            },
        )
    }

    // 注销账号
    if (showDelete) {
        AlertDialog(
            onDismissRequest = { if (!busy) showDelete = false },
            title = { Text("注销账号") },
            text = {
                Column {
                    Text(
                        "会永久删除：账号本身、绑定的平台登录态、收藏的歌单。\n" +
                            "本机的本地歌单、下载文件、搜索历史也会一起清掉。",
                        fontSize = 13.sp,
                        color = Text3,
                    )
                    Spacer(Modifier.height(10.dp))
                    OutlinedTextField(
                        value = deletePwd,
                        onValueChange = { deletePwd = it },
                        singleLine = true,
                        label = { Text("输入密码确认") },
                        visualTransformation = androidx.compose.ui.text.input.PasswordVisualTransformation(),
                        modifier = Modifier.fillMaxWidth(),
                    )
                }
            },
            confirmButton = {
                TextButton(
                    enabled = !busy && deletePwd.isNotBlank(),
                    onClick = {
                        scope.launch {
                            busy = true
                            runCatching { Api.deleteAccount(deletePwd) }
                                .onSuccess {
                                    // 本机数据一起清，别让注销后还留着痕迹
                                    runCatching { Api.clearSession() }
                                    runCatching { Playlists.clearAll(context) }
                                    runCatching { HistoryStore.clear(context) }
                                    runCatching { Downloads.clearAll(context) }
                                    showDelete = false
                                    Toast.makeText(context, "账号已注销", Toast.LENGTH_LONG).show()
                                    onLoggedOut()
                                }
                                .onFailure {
                                    Toast.makeText(context, it.message ?: "注销失败", Toast.LENGTH_LONG).show()
                                }
                            busy = false
                        }
                    },
                ) { Text(if (busy) "处理中…" else "确认注销", color = MaterialTheme.colorScheme.error) }
            },
            dismissButton = {
                TextButton(onClick = { showDelete = false }) { Text("取消", color = Text3) }
            },
        )
    }

    // 改服务器地址
    if (editServer) {
        AlertDialog(
            onDismissRequest = { editServer = false },
            title = { Text("服务器地址") },
            text = {
                Column {
                    OutlinedTextField(
                        value = serverDraft,
                        onValueChange = { serverDraft = it },
                        singleLine = true,
                        placeholder = { Text("https://your-domain:8765", color = Text4) },
                        modifier = Modifier.fillMaxWidth(),
                    )
                    Spacer(Modifier.height(8.dp))
                    Text(
                        "改完需要重新登录一次",
                        style = MaterialTheme.typography.labelSmall,
                        color = Text4,
                    )
                }
            },
            confirmButton = {
                TextButton(onClick = {
                    val v = serverDraft.trim().trimEnd('/')
                    val invalid = Api.validateBase(v)
                    if (invalid == null) {
                        editServer = false
                        if (v != Api.baseUrl) {
                            Api.setBase(v)
                            Toast.makeText(context, "已保存，请重新登录", Toast.LENGTH_SHORT).show()
                            onLoggedOut()
                        }
                    } else {
                        Toast.makeText(context, invalid, Toast.LENGTH_SHORT).show()
                    }
                }) { Text("保存", color = Brand) }
            },
            dismissButton = {
                TextButton(onClick = { editServer = false }) { Text("取消", color = Text3) }
            },
        )
    }
}
