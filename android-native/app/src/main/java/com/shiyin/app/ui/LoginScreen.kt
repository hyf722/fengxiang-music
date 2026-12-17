package com.shiyin.app.ui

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
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.platform.LocalUriHandler
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.shiyin.app.data.Api
import com.shiyin.app.data.User
import com.shiyin.app.ui.theme.Bg
import com.shiyin.app.ui.theme.Brand
import com.shiyin.app.ui.theme.BrandSoft
import com.shiyin.app.ui.theme.Ink
import com.shiyin.app.ui.theme.OnBrand
import com.shiyin.app.ui.theme.Text3
import com.shiyin.app.ui.theme.Text4
import kotlinx.coroutines.launch

/**
 * 登录/首次注册。
 *
 * 原生表单，不走 WebView。首次启动（服务端还没有账号）直接进入创建管理员流程。
 */
@Composable
fun LoginScreen(onDone: (User) -> Unit) {
    val scope = rememberCoroutineScope()
    val uriHandler = LocalUriHandler.current
    var status by remember { mutableStateOf<com.shiyin.app.data.AuthStatus?>(null) }
    var mode by remember { mutableStateOf("login") } // login | register
    var name by remember { mutableStateOf("") }
    var password by remember { mutableStateOf("") }
    var invite by remember { mutableStateOf("") }
    var busy by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf<String?>(null) }
    var showServer by remember { mutableStateOf(false) }
    var serverDraft by remember { mutableStateOf(Api.baseUrl) }

    androidx.compose.runtime.LaunchedEffect(Unit) {
        status = runCatching { Api.authStatus() }.getOrNull()
        if (status?.needsSetup == true) mode = "register"
    }

    val isRegister = mode == "register"

    Column(
        Modifier
            .fillMaxSize()
            .background(Bg)
            .verticalScroll(rememberScrollState())
            .padding(horizontal = 28.dp, vertical = 60.dp),
        horizontalAlignment = Alignment.CenterHorizontally,
    ) {
        Box(
            Modifier
                .size(64.dp)
                .background(Brand, RoundedCornerShape(18.dp)),
            contentAlignment = Alignment.Center,
        ) {
            Text("蜂", color = OnBrand, fontSize = 30.sp)
        }
        Spacer(Modifier.height(16.dp))
        Text("蜂享音乐", style = MaterialTheme.typography.titleLarge, fontSize = 24.sp)
        Spacer(Modifier.height(4.dp))
        Text("多源无损播放器", style = MaterialTheme.typography.bodyMedium, color = Text4)

        Spacer(Modifier.height(30.dp))

        if (status?.needsSetup == true) {
            Text(
                "第一次启动，先创建一个账号。这个账号会成为管理员。",
                style = MaterialTheme.typography.bodyMedium,
                color = Text3,
                modifier = Modifier.fillMaxWidth(),
            )
            Spacer(Modifier.height(16.dp))
        }

        OutlinedTextField(
            value = name,
            onValueChange = { name = it; error = null },
            label = { Text("用户名") },
            singleLine = true,
            modifier = Modifier.fillMaxWidth(),
        )
        Spacer(Modifier.height(12.dp))
        OutlinedTextField(
            value = password,
            onValueChange = { password = it; error = null },
            label = { Text("密码") },
            singleLine = true,
            visualTransformation = PasswordVisualTransformation(),
            keyboardOptions = KeyboardOptions(imeAction = ImeAction.Done),
            keyboardActions = KeyboardActions(onDone = { /* 交给按钮 */ }),
            modifier = Modifier.fillMaxWidth(),
        )

        if (isRegister && status?.inviteRequired == true) {
            Spacer(Modifier.height(12.dp))
            OutlinedTextField(
                value = invite,
                onValueChange = { invite = it; error = null },
                label = { Text("邀请码") },
                singleLine = true,
                modifier = Modifier.fillMaxWidth(),
            )
        }

        error?.let {
            Spacer(Modifier.height(10.dp))
            Text(it, color = MaterialTheme.colorScheme.error, style = MaterialTheme.typography.bodySmall)
        }

        Spacer(Modifier.height(22.dp))
        Button(
            onClick = {
                if (name.isBlank() || password.length < 6) {
                    error = "用户名不能为空，密码至少 6 位"
                    return@Button
                }
                busy = true
                error = null
                scope.launch {
                    try {
                        val user = if (isRegister) Api.register(name.trim(), password, invite.trim())
                        else Api.login(name.trim(), password)
                        onDone(user)
                    } catch (e: Exception) {
                        error = e.message ?: "登录失败"
                    } finally {
                        busy = false
                    }
                }
            },
            enabled = !busy,
            colors = ButtonDefaults.buttonColors(containerColor = Brand, contentColor = OnBrand),
            shape = RoundedCornerShape(999.dp),
            modifier = Modifier
                .fillMaxWidth()
                .height(48.dp),
        ) {
            if (busy) CircularProgressIndicator(
                Modifier.size(18.dp),
                color = OnBrand,
                strokeWidth = 2.dp,
            ) else Text(if (isRegister) "创建并进入" else "登录", fontSize = 15.sp)
        }

        if (status?.needsSetup != true) {
            Spacer(Modifier.height(6.dp))
            TextButton(onClick = { mode = if (isRegister) "login" else "register"; error = null }) {
                Text(
                    if (isRegister) "已有账号？去登录" else "还没有账号？用邀请码注册",
                    color = Brand,
                    style = MaterialTheme.typography.bodyMedium,
                )
            }
        }

        Spacer(Modifier.height(24.dp))
        Card(
            colors = CardDefaults.cardColors(containerColor = BrandSoft),
            shape = RoundedCornerShape(12.dp),
            modifier = Modifier
                .fillMaxWidth()
                .clickable {
                    serverDraft = Api.baseUrl
                    showServer = true
                },
        ) {
            Column(Modifier.padding(14.dp)) {
                Text("服务器", style = MaterialTheme.typography.titleSmall, color = Ink)
                Spacer(Modifier.height(4.dp))
                Text(Api.baseUrl, style = MaterialTheme.typography.bodySmall, color = Text3)
                Spacer(Modifier.height(4.dp))
                Text("点这里修改", style = MaterialTheme.typography.labelSmall, color = Brand)
            }
        }
        Spacer(Modifier.height(28.dp))
        Row(
            horizontalArrangement = Arrangement.Center,
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Text("登录即表示同意", style = MaterialTheme.typography.labelSmall, color = Text4)
            Text(
                "《用户协议》",
                style = MaterialTheme.typography.labelSmall,
                color = Brand,
                modifier = Modifier.clickable { uriHandler.openUri("${Api.baseUrl}/terms") },
            )
            Text("和", style = MaterialTheme.typography.labelSmall, color = Text4)
            Text(
                "《隐私政策》",
                style = MaterialTheme.typography.labelSmall,
                color = Brand,
                modifier = Modifier.clickable { uriHandler.openUri("${Api.baseUrl}/privacy") },
            )
        }
    }

    if (showServer) {
        AlertDialog(
            onDismissRequest = { showServer = false },
            title = { Text("服务器地址") },
            text = {
                OutlinedTextField(
                    value = serverDraft,
                    onValueChange = { serverDraft = it },
                    singleLine = true,
                    placeholder = { Text("https://music.example.com", color = Text4) },
                    modifier = Modifier.fillMaxWidth(),
                )
            },
            confirmButton = {
                TextButton(onClick = {
                    val v = serverDraft.trim().trimEnd('/')
                    val invalid = Api.validateBase(v)
                    if (invalid != null) {
                        error = invalid
                    } else {
                        Api.setBase(v)
                        showServer = false
                        error = null
                        status = null
                        mode = "login"
                        scope.launch {
                            status = runCatching { Api.authStatus() }.getOrNull()
                            if (status?.needsSetup == true) mode = "register"
                        }
                    }
                }) { Text("保存", color = Brand) }
            },
            dismissButton = {
                TextButton(onClick = { showServer = false }) { Text("取消", color = Text3) }
            },
        )
    }
}

private fun RowScopeSpacer() = Unit
