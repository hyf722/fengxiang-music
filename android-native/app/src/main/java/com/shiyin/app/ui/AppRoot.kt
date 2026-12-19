package com.shiyin.app.ui

import androidx.activity.compose.BackHandler
import android.content.Intent
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Snackbar
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import com.shiyin.app.data.Playlists
import com.shiyin.app.data.ShareInbox
import com.shiyin.app.data.Api
import com.shiyin.app.data.FavoritesStore
import com.shiyin.app.data.HistoryStore
import com.shiyin.app.data.User
import com.shiyin.app.player.PlayerHolder
import com.shiyin.app.player.PlaybackService
import com.shiyin.app.ui.theme.Bg
import kotlinx.coroutines.launch

private sealed interface AuthState {
    data object Loading : AuthState
    data object LoggedOut : AuthState
    data class LoggedIn(val user: User) : AuthState
}

@Composable
fun AppRoot() {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    var auth by remember { mutableStateOf<AuthState>(AuthState.Loading) }
    val stack = remember { mutableStateListOf<Route>(Route.Home) }
    var showPlayer by remember { mutableStateOf(false) }
    var showQueue by remember { mutableStateOf(false) }
    val sharedLink by ShareInbox.link.collectAsState()
    var importingShare by remember { mutableStateOf(false) }
    var searchSeed by remember { mutableStateOf("") }
    val current by PlayerHolder.current.collectAsState()
    val playing by PlayerHolder.playing.collectAsState()
    val snackbar = remember { SnackbarHostState() }

    LaunchedEffect(Unit) {
        auth = try {
            val st = Api.authStatus()
            st.user?.let { AuthState.LoggedIn(it) } ?: AuthState.LoggedOut
        } catch (_: Exception) {
            AuthState.LoggedOut
        }
    }
    LaunchedEffect(Unit) {
        PlayerHolder.onError = { msg -> scope.launch { snackbar.showSnackbar(msg) } }
    }

    // 登录状态确认后再同步歌单：冷启动（已有 cookie）和刚登录都会走到这里
    LaunchedEffect(auth) {
        if (auth is AuthState.LoggedIn) {
            runCatching { Playlists.sync(context) }
            FavoritesStore.refresh()
        }
    }

    val top = stack.last()

    fun clearUserState() {
        PlayerHolder.reset()
        FavoritesStore.clear()
        HistoryStore.clear(context)
        Playlists.clearAll(context)
        runCatching { context.stopService(Intent(context, PlaybackService::class.java)) }
        showPlayer = false
        showQueue = false
        stack.clear()
        stack.add(Route.Home)
    }

    LaunchedEffect(Unit) {
        Api.onUnauthorized = {
            scope.launch {
                if (auth is AuthState.LoggedIn) {
                    clearUserState()
                    auth = AuthState.LoggedOut
                }
            }
        }
    }

    // 系统返回键：走自己的栈，不退出 App（搜索页是根页时回首页）
    BackHandler(enabled = stack.size > 1 || top == Route.Search) {
        if (stack.size > 1) stack.removeAt(stack.lastIndex)
        else {
            stack.clear()
            stack.add(Route.Home)
        }
    }

    BackHandler(enabled = showPlayer && !showQueue) { showPlayer = false }
    BackHandler(enabled = showQueue) { showQueue = false }

    when (val a = auth) {
        AuthState.Loading -> Box(Modifier.fillMaxSize().background(Bg), Alignment.Center) {
            CircularProgressIndicator(color = MaterialTheme.colorScheme.primary)
        }

        AuthState.LoggedOut -> LoginScreen { user ->
            PlayerHolder.reset()
            FavoritesStore.clear()
            HistoryStore.clear(context)
            Playlists.clearAll(context)
            auth = AuthState.LoggedIn(user)
        }

        is AuthState.LoggedIn -> Box(Modifier.fillMaxSize()) {
            Scaffold(
                containerColor = Bg,
                snackbarHost = {
                    SnackbarHost(snackbar) { data ->
                        Snackbar(
                            snackbarData = data,
                            containerColor = MaterialTheme.colorScheme.inverseSurface,
                        )
                    }
                },
                bottomBar = {
                    Column {
                        // 只要有当前曲目，就在所有页面（尤其歌单详情）显示迷你播放条，
                        // 不点进全屏也能看清正在播什么、暂停/切歌。
                        if (current != null) {
                            PlayerBar(
                                onOpen = { showPlayer = true },
                                onOpenQueue = { showQueue = true },
                            )
                        }
                        // 汽水那种五项底栏：发现 / 搜索 / 中间播放键 / 歌单 / 我的。
                        // 详情页不显示；搜索作为根页时也显示，返回键回首页。
                        val selected = when (top) {
                            Route.Home -> "home"
                            Route.Search -> "search"
                            Route.Library -> "library"
                            Route.Mine -> "mine"
                            else -> null
                        }
                        if (selected != null) {
                            SodaBottomBar(
                                selected = selected,
                                playing = playing,
                                onOpenPlayer = { showPlayer = true },
                                onSelect = { id ->
                                    if (id == "search") searchSeed = ""
                                    stack.clear()
                                    stack.add(
                                        when (id) {
                                            "home" -> Route.Home
                                            "search" -> Route.Search
                                            "library" -> Route.Library
                                            else -> Route.Mine
                                        },
                                    )
                                },
                            )
                        }
                    }
                },
            ) { pad ->
                Box(Modifier.padding(pad)) {
                    when (top) {
                        Route.Home -> HomeScreen(
                            onOpenSearch = { searchSeed = ""; stack.add(Route.Search) },
                            onSearchKeyword = { kw -> searchSeed = kw; stack.add(Route.Search) },
                            onOpenHiRes = {
                                // 直达「高规格在线音乐」：默认严格 Hi-Res 校验，使用流行歌手示例便于首次看到结果。
                                Api.setQuality("hires")
                                searchSeed = "周杰伦"
                                stack.add(Route.Search)
                            },
                            onOpenDetail = { stack.add(it) },
                        )

                        Route.Library -> LibraryScreen(
                            onOpenDetail = { stack.add(it) },
                            onOpenLocal = { stack.add(Route.LocalPlaylist(it)) },
                        )

                        is Route.LocalPlaylist -> LocalPlaylistScreen(
                            id = top.id,
                            onBack = { stack.removeAt(stack.lastIndex) },
                            onDeleted = { stack.removeAt(stack.lastIndex) },
                        )

                        Route.Search -> SearchScreen(
                            initialKeyword = searchSeed,
                            onBack = {
                                searchSeed = ""
                                if (stack.size > 1) stack.removeAt(stack.lastIndex)
                                else {
                                    stack.clear()
                                    stack.add(Route.Home)
                                }
                            },
                        )

                        Route.Mine -> MineScreen(
                            user = a.user,
                            onLoggedOut = {
                                clearUserState()
                                auth = AuthState.LoggedOut
                            },
                            onOpenDownloads = { stack.add(Route.Downloads) },
                            onOpenBind = { stack.add(Route.Bind) },
                        )

                        Route.Bind -> BindScreen(
                            onBack = { stack.removeAt(stack.lastIndex) },
                            onBound = {
                                scope.launch { runCatching { Api.sessions() } }
                                stack.removeAt(stack.lastIndex)
                            },
                        )

                        Route.Downloads -> DownloadsScreen(onBack = { stack.removeAt(stack.lastIndex) })

                        is Route.Detail -> DetailScreen(top) { stack.removeAt(stack.lastIndex) }
                    }
                }
            }

            if (showPlayer) {
                PlayerScreen(
                    onClose = { showPlayer = false },
                    onOpenQueue = { showQueue = true },
                )
            }

            if (showQueue) {
                QueueSheet(onDismiss = { showQueue = false })
            }

            // 别的 App 分享过来的链接：问一句再导入
            sharedLink?.let { link ->
                AlertDialog(
                    onDismissRequest = { ShareInbox.consume() },
                    title = { Text("导入这个歌单？") },
                    text = {
                        Text(
                            link,
                            maxLines = 3,
                            overflow = androidx.compose.ui.text.style.TextOverflow.Ellipsis,
                        )
                    },
                    confirmButton = {
                        TextButton(
                            enabled = !importingShare,
                            onClick = {
                                scope.launch {
                                    importingShare = true
                                    runCatching { Api.importPlaylist(link) }
                                        .onSuccess { (name, tracks) ->
                                            if (tracks.isEmpty()) {
                                                snackbar.showSnackbar("这个歌单是空的")
                                            } else {
                                                val pl = Playlists.create(context, name, tracks)
                                                stack.add(Route.LocalPlaylist(pl.id))
                                            }
                                        }
                                        .onFailure {
                                            snackbar.showSnackbar("导入失败：${it.message}")
                                        }
                                    importingShare = false
                                    ShareInbox.consume()
                                }
                            },
                        ) { Text(if (importingShare) "导入中…" else "导入") }
                    },
                    dismissButton = {
                        TextButton(onClick = { ShareInbox.consume() }) { Text("忽略") }
                    },
                )
            }
        }
    }

    LaunchedEffect(current) {
        if (current != null) {
            (context as? com.shiyin.app.MainActivity)?.startPlaybackService()
            (context as? com.shiyin.app.MainActivity)?.ensureNotificationPermission()
        }
    }
}
