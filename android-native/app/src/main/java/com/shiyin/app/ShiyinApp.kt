package com.shiyin.app

import android.app.Application
import com.shiyin.app.data.Api
import java.net.CookieHandler
import java.net.URI

class ShiyinApp : Application() {
    override fun onCreate() {
        super.onCreate()
        Api.init(this)
        installImageCookieBridge()
    }

    /**
     * Coil 2 走 HttpURLConnection，不会用 Api 的 OkHttp CookieJar。
     * 这里装一个全局 CookieHandler，只对当前服务端 host 注入登录 Cookie，
     * 这样 /api/cover 的封面请求不会 401，也不会把 token 发给第三方 CDN。
     */
    private fun installImageCookieBridge() {
        CookieHandler.setDefault(object : CookieHandler() {
            override fun get(
                uri: URI,
                requestHeaders: Map<String, List<String>>,
            ): Map<String, List<String>> {
                val host = runCatching { URI(Api.baseUrl).host }.getOrNull() ?: return emptyMap()
                if (!host.equals(uri.host, ignoreCase = true)) return emptyMap()
                val cookie = Api.cookieHeader()
                if (cookie.isBlank()) return emptyMap()
                return mapOf("Cookie" to listOf(cookie))
            }

            override fun put(uri: URI, responseHeaders: Map<String, List<String>>) {
                // 登录/登出由 Api 的 OkHttp CookieJar 处理
            }
        })
    }
}
