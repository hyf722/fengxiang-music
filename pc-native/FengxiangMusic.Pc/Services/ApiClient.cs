using System.Net;
using System.Net.Http;
using System.Net.Http.Json;
using System.IO;
using System.Text;
using System.Text.Json;
using FengxiangMusic.Pc.Models;

namespace FengxiangMusic.Pc.Services;

public sealed class ApiUnauthorizedException : Exception
{
    public ApiUnauthorizedException() : base("登录已过期，请重新登录") { }
}

public sealed class ApiException : Exception
{
    public ApiException(string message) : base(message) { }
}

public sealed class ApiClient : IDisposable
{
    public static readonly Uri DefaultBase = new("http://127.0.0.1:8765/");
    private static readonly JsonSerializerOptions JsonOptions = new()
    {
        PropertyNameCaseInsensitive = true,
        NumberHandling = System.Text.Json.Serialization.JsonNumberHandling.AllowReadingFromString,
    };

    private readonly HttpClient _http;
    private readonly CookieContainer _cookies;
    private readonly SessionStore _sessionStore;

    public Uri BaseUri { get; }
    /// <summary>音质偏好：smart / high / lossless / hires。由设置页写入，随搜索、点播和平台歌单匹配请求发送。</summary>
    public string AudioQuality { get; set; } = "smart";

    public ApiClient(SessionStore sessionStore, Uri? baseUri = null)
    {
        _sessionStore = sessionStore;
        BaseUri = baseUri ?? DefaultBase;
        _cookies = sessionStore.Load();
        var handler = new HttpClientHandler
        {
            CookieContainer = _cookies,
            AutomaticDecompression = DecompressionMethods.All,
            UseCookies = true,
        };
        _http = new HttpClient(handler)
        {
            BaseAddress = BaseUri,
            Timeout = TimeSpan.FromSeconds(120),
        };
        _http.DefaultRequestHeaders.UserAgent.ParseAdd("FengxiangMusic-PC/1.0 (Windows)");
    }

    public void SaveSession() => _sessionStore.Save(_cookies, BaseUri);
    public void ClearSession() => _sessionStore.Clear();
    public bool HasSessionCookie => _cookies.GetCookies(BaseUri).Any(c => c.Name.Contains("token", StringComparison.OrdinalIgnoreCase));

    public async Task<AuthStatus> GetAuthStatusAsync(CancellationToken ct = default)
        => await GetAsync<AuthStatus>("api/auth/status", ct).ConfigureAwait(false);

    public async Task<User> LoginAsync(string name, string password, CancellationToken ct = default)
    {
        var res = await PostJsonAsync<LoginResponse>("api/auth/login", new { name, password }, ct).ConfigureAwait(false);
        if (res.User is null) throw new ApiException(res.Error ?? "登录失败");
        if (!string.IsNullOrWhiteSpace(res.User.Token))
        {
            _cookies.Add(BaseUri, new Cookie("shiyin_token", res.User.Token) { Path = "/", Expires = DateTime.Now.AddDays(90) });
        }
        SaveSession();
        return res.User;
    }

    public async Task<User> RegisterAsync(string name, string password, string invite, CancellationToken ct = default)
    {
        var res = await PostJsonAsync<LoginResponse>("api/auth/register", new { name, password, invite }, ct).ConfigureAwait(false);
        if (res.User is null) throw new ApiException(res.Error ?? "注册失败");
        if (!string.IsNullOrWhiteSpace(res.User.Token))
        {
            _cookies.Add(BaseUri, new Cookie("shiyin_token", res.User.Token) { Path = "/", Expires = DateTime.Now.AddDays(90) });
        }
        SaveSession();
        return res.User;
    }

    public async Task LogoutAsync(CancellationToken ct = default)
    {
        using var timeout = CancellationTokenSource.CreateLinkedTokenSource(ct);
        timeout.CancelAfter(TimeSpan.FromSeconds(2));
        try { await PostJsonAsync<JsonElement>("api/auth/logout", new { }, timeout.Token).ConfigureAwait(false); }
        catch { }
        finally { ClearSession(); }
    }

    public async Task<DiscoverPlaylistResponse> GetDiscoverPlaylistsAsync(
        string cat = "全部", int offset = 0, int limit = 18, CancellationToken ct = default)
    {
        var url = $"api/discover/playlists?cat={Uri.EscapeDataString(cat)}&offset={offset}&limit={limit}";
        return await GetAsync<DiscoverPlaylistResponse>(url, ct).ConfigureAwait(false);
    }

    public async Task<PlaylistTracksResponse> GetPlaylistAsync(string provider, string id, CancellationToken ct = default)
        => await GetAsync<PlaylistTracksResponse>($"api/playlist/{Uri.EscapeDataString(provider)}/{Uri.EscapeDataString(id)}", ct).ConfigureAwait(false);

    // ---- 平台账号与平台歌单 ----
    public async Task<PlatformAccountsResponse> GetPlatformAccountsAsync(CancellationToken ct = default)
        => await GetAsync<PlatformAccountsResponse>("api/accounts", ct).ConfigureAwait(false);

    public async Task<PlatformPlaylistsResponse> GetPlatformPlaylistsAsync(string provider, CancellationToken ct = default)
        => await GetAsync<PlatformPlaylistsResponse>($"api/playlists/{Uri.EscapeDataString(provider)}", ct).ConfigureAwait(false);

    public async Task<PlatformMatchStartResponse> StartPlatformPlaylistMatchAsync(
        string provider, string playlistId, bool force = false, int limit = 24, CancellationToken ct = default)
    {
        var url = $"api/playlist/{Uri.EscapeDataString(provider)}/{Uri.EscapeDataString(playlistId)}/match?limit={limit}{(force ? "&force=1" : "")}&quality={Uri.EscapeDataString(AudioQuality)}";
        return await PostJsonAsync<PlatformMatchStartResponse>(url, new { }, ct).ConfigureAwait(false);
    }

    public async Task<PlatformMatchResultResponse> GetPlatformMatchResultAsync(string token, CancellationToken ct = default)
    {
        using var res = await _http.GetAsync($"api/playlist/match/{Uri.EscapeDataString(token)}", HttpCompletionOption.ResponseHeadersRead, ct).ConfigureAwait(false);
        await EnsureSuccessAsync(res, ct).ConfigureAwait(false);
        var payload = await res.Content.ReadFromJsonAsync<PlatformMatchResultResponse>(JsonOptions, ct).ConfigureAwait(false)
            ?? throw new ApiException("服务器返回为空");
        // 后端 202 + running 表示本轮还没齐，200 表示这一窗口已经完成。
        if ((int)res.StatusCode == 202) payload.Status = "running";
        else if (string.IsNullOrWhiteSpace(payload.Status) || payload.Status == "running") payload.Status = "done";
        return payload;
    }

    public async Task<PlatformMatchMoreResponse> RequestMorePlatformMatchesAsync(string token, int limit = 24, CancellationToken ct = default)
        => await PostJsonAsync<PlatformMatchMoreResponse>($"api/playlist/match/{Uri.EscapeDataString(token)}/more?limit={limit}", new { }, ct).ConfigureAwait(false);

    public async Task<PlatformLoginStartResponse> StartPlatformLoginAsync(string provider, CancellationToken ct = default)
        => await PostJsonAsync<PlatformLoginStartResponse>($"api/login/{Uri.EscapeDataString(provider)}", new { }, ct).ConfigureAwait(false);

    public async Task<PlatformLoginPollResponse> PollPlatformLoginAsync(string provider, CancellationToken ct = default)
        => await GetAsync<PlatformLoginPollResponse>($"api/login/{Uri.EscapeDataString(provider)}/poll", ct).ConfigureAwait(false);

    public async Task DeletePlatformSessionAsync(string provider, CancellationToken ct = default)
    {
        using var res = await _http.DeleteAsync($"api/session/{Uri.EscapeDataString(provider)}", ct).ConfigureAwait(false);
        await EnsureSuccessAsync(res, ct).ConfigureAwait(false);
    }

    public async Task<SearchStartResponse> StartSearchAsync(string query, bool more = false, CancellationToken ct = default, string? quality = null)
        => await GetAsync<SearchStartResponse>($"api/search?q={Uri.EscapeDataString(query)}{(more ? "&more=1" : "")}&quality={Uri.EscapeDataString(quality ?? AudioQuality)}", ct).ConfigureAwait(false);

    public async Task<SearchPayload> GetSearchResultAsync(string token, CancellationToken ct = default)
    {
        using var req = new HttpRequestMessage(HttpMethod.Get, $"api/search/result?token={Uri.EscapeDataString(token)}");
        using var res = await _http.SendAsync(req, HttpCompletionOption.ResponseHeadersRead, ct).ConfigureAwait(false);
        await EnsureSuccessAsync(res, ct).ConfigureAwait(false);
        var payload = await res.Content.ReadFromJsonAsync<SearchPayload>(JsonOptions, ct).ConfigureAwait(false) ?? new SearchPayload();
        payload.Status = (int)res.StatusCode == 202 ? "running" : "done";
        return payload;
    }

    public async Task<MatchOneResponse> MatchOneAsync(Track track, bool fresh = false, CancellationToken ct = default)
    {
        var body = new
        {
            title = string.IsNullOrWhiteSpace(track.OriginTitle) ? track.Title : track.OriginTitle,
            artists = string.IsNullOrWhiteSpace(track.OriginArtists) ? track.Artists : track.OriginArtists,
            album = track.Album,
            mid = track.Mid,
            origin_album_mid = track.OriginAlbumMid,
            fresh = fresh ? 1 : 0,
            quality = AudioQuality,
        };
        return await PostJsonAsync<MatchOneResponse>("api/match/one", body, ct).ConfigureAwait(false);
    }

    public async Task<MatchOneResponse> MatchOneStatusAsync(Track track, CancellationToken ct = default)
    {
        var title = Uri.EscapeDataString(string.IsNullOrWhiteSpace(track.OriginTitle) ? track.Title : track.OriginTitle);
        var artists = Uri.EscapeDataString(string.IsNullOrWhiteSpace(track.OriginArtists) ? track.Artists : track.OriginArtists);
        return await GetAsync<MatchOneResponse>($"api/match/one?title={title}&artists={artists}&quality={Uri.EscapeDataString(AudioQuality)}", ct).ConfigureAwait(false);
    }

    public async Task<FavoritesResponse> GetFavoritesAsync(CancellationToken ct = default)
        => await GetAsync<FavoritesResponse>("api/favorites", ct).ConfigureAwait(false);

    public async Task AddFavoriteAsync(Track track, CancellationToken ct = default)
        => await PostJsonAsync<JsonElement>("api/favorites", new { track }, ct).ConfigureAwait(false);

    public async Task RemoveFavoriteAsync(Track track, CancellationToken ct = default)
    {
        using var req = new HttpRequestMessage(HttpMethod.Delete, "api/favorites")
        {
            Content = JsonContent.Create(new { key = track.FavoriteKey }),
        };
        using var res = await _http.SendAsync(req, ct).ConfigureAwait(false);
        await EnsureSuccessAsync(res, ct).ConfigureAwait(false);
    }

    public async Task<LocalPlaylistsResponse> GetLocalPlaylistsAsync(CancellationToken ct = default)
        => await GetAsync<LocalPlaylistsResponse>("api/local/playlists", ct).ConfigureAwait(false);

    public async Task<DownloadJobResponse> StartDownloadAsync(Track track, CancellationToken ct = default)
        => await PostJsonAsync<DownloadJobResponse>("api/download", track, ct).ConfigureAwait(false);

    public async Task<DownloadStatusResponse> GetDownloadStatusAsync(string job, CancellationToken ct = default)
        => await GetAsync<DownloadStatusResponse>($"api/download/{Uri.EscapeDataString(job)}", ct).ConfigureAwait(false);

    public async Task<LyricResponse> GetLyricAsync(string title, string artists, CancellationToken ct = default)
        => await GetAsync<LyricResponse>($"api/lyric?title={Uri.EscapeDataString(title)}&artists={Uri.EscapeDataString(artists)}", ct).ConfigureAwait(false);

    public async Task DownloadFileAsync(string name, string destination, CancellationToken ct = default)
    {
        using var res = await _http.GetAsync($"api/downloads/{Uri.EscapeDataString(name)}", HttpCompletionOption.ResponseHeadersRead, ct).ConfigureAwait(false);
        await EnsureSuccessAsync(res, ct).ConfigureAwait(false);
        Directory.CreateDirectory(Path.GetDirectoryName(destination)!);
        await using var source = await res.Content.ReadAsStreamAsync(ct).ConfigureAwait(false);
        await using var target = File.Create(destination);
        await source.CopyToAsync(target, 128 * 1024, ct).ConfigureAwait(false);
    }

    public Uri StreamUri(Track track)
    {
        if (!string.IsNullOrWhiteSpace(track.LocalPath) && File.Exists(track.LocalPath))
            return new Uri(Path.GetFullPath(track.LocalPath));
        var url = track.Url ?? "";
        if (url.StartsWith('/')) return new Uri(BaseUri, url.TrimStart('/'));
        var headers = Convert.ToBase64String(Encoding.UTF8.GetBytes(JsonSerializer.Serialize(track.Headers)))
            .Replace('+', '-').Replace('/', '_').TrimEnd('=');
        return new Uri(BaseUri, $"api/stream/{Uri.EscapeDataString(track.Id)}?u={Uri.EscapeDataString(url)}&h={headers}");
    }

    public string ResolveImageUrl(string? url)
    {
        if (string.IsNullOrWhiteSpace(url)) return "";
        if (url.StartsWith("http", StringComparison.OrdinalIgnoreCase))
            return new Uri(BaseUri, $"api/cover?u={Uri.EscapeDataString(url)}").ToString();
        return new Uri(BaseUri, url.TrimStart('/')).ToString();
    }

    public string CookieHeader()
        => string.Join("; ", _cookies.GetCookies(BaseUri).Cast<Cookie>().Select(c => $"{c.Name}={c.Value}"));

    private async Task<T> GetAsync<T>(string url, CancellationToken ct)
    {
        using var res = await _http.GetAsync(url, ct).ConfigureAwait(false);
        await EnsureSuccessAsync(res, ct).ConfigureAwait(false);
        var value = await res.Content.ReadFromJsonAsync<T>(JsonOptions, ct).ConfigureAwait(false);
        return value ?? throw new ApiException("服务器返回为空");
    }

    private async Task<T> PostJsonAsync<T>(string url, object body, CancellationToken ct)
    {
        using var res = await _http.PostAsJsonAsync(url, body, JsonOptions, ct).ConfigureAwait(false);
        await EnsureSuccessAsync(res, ct).ConfigureAwait(false);
        var value = await res.Content.ReadFromJsonAsync<T>(JsonOptions, ct).ConfigureAwait(false);
        return value ?? throw new ApiException("服务器返回为空");
    }

    private static async Task EnsureSuccessAsync(HttpResponseMessage res, CancellationToken ct)
    {
        if (res.IsSuccessStatusCode) return;
        if (res.StatusCode == HttpStatusCode.Unauthorized) throw new ApiUnauthorizedException();
        var text = await res.Content.ReadAsStringAsync(ct).ConfigureAwait(false);
        try
        {
            using var doc = JsonDocument.Parse(text);
            if (doc.RootElement.TryGetProperty("error", out var err) && err.ValueKind == JsonValueKind.String)
                throw new ApiException(err.GetString() ?? "请求失败");
        }
        catch (JsonException) { }
        throw new ApiException($"服务器返回 {(int)res.StatusCode}: {text[..Math.Min(text.Length, 180)]}");
    }

    public void Dispose() => _http.Dispose();
}
