using System.IO;
using System.Net;
using System.Net.Http;
using System.Net.Sockets;
using System.Text;

namespace FengxiangMusic.Pc.Services;

/// <summary>
/// 本地回环 HTTP 代理：给 LibVLC 的中转 URL 补上登录 Cookie，并转发 Range 请求。
/// 只监听 127.0.0.1 随机端口，不对外暴露。
/// </summary>
public sealed class StreamProxy : IDisposable
{
    private readonly ApiClient _api;
    private readonly TcpListener _listener;
    private readonly CancellationTokenSource _cts = new();
    private readonly HttpClient _http;
    private readonly int _port;

    public StreamProxy(ApiClient api)
    {
        _api = api;
        _listener = new TcpListener(IPAddress.Loopback, 0);
        _listener.Start();
        _port = ((IPEndPoint)_listener.LocalEndpoint).Port;
        _http = new HttpClient(new SocketsHttpHandler
        {
            AutomaticDecompression = DecompressionMethods.None,
            UseCookies = false,
        })
        { Timeout = Timeout.InfiniteTimeSpan };
        _ = Task.Run(AcceptLoopAsync);
    }

    public Uri ProxyFor(Uri remote)
    {
        if (remote.Scheme is "file" or "content") return remote;
        return new Uri($"http://127.0.0.1:{_port}/proxy?u={Uri.EscapeDataString(remote.ToString())}");
    }

    private async Task AcceptLoopAsync()
    {
        while (!_cts.IsCancellationRequested)
        {
            try
            {
                var client = await _listener.AcceptTcpClientAsync(_cts.Token).ConfigureAwait(false);
                _ = Task.Run(() => HandleAsync(client));
            }
            catch (OperationCanceledException) { break; }
            catch (ObjectDisposedException) { break; }
            catch { /* 单个连接失败不应结束代理 */ }
        }
    }

    private async Task HandleAsync(TcpClient client)
    {
        using var _ = client;
        try
        {
            using var net = client.GetStream();
            using var reader = new StreamReader(net, Encoding.ASCII, false, 8192, leaveOpen: true);
            var requestLine = await reader.ReadLineAsync().ConfigureAwait(false);
            if (string.IsNullOrWhiteSpace(requestLine)) return;
            var parts = requestLine.Split(' ');
            if (parts.Length < 2) return;
            var method = parts[0];
            var target = parts[1];
            string? range = null;
            string? line;
            while (!string.IsNullOrEmpty(line = await reader.ReadLineAsync().ConfigureAwait(false)))
            {
                if (line.StartsWith("Range:", StringComparison.OrdinalIgnoreCase))
                    range = line["Range:".Length..].Trim();
            }
            if (!Uri.TryCreate("http://localhost" + target, UriKind.Absolute, out var localUri))
            {
                await WriteErrorAsync(net, "400 Bad Request").ConfigureAwait(false);
                return;
            }
            var query = System.Web.HttpUtility.ParseQueryString(localUri.Query);
            var remoteText = query["u"];
            if (!Uri.TryCreate(remoteText, UriKind.Absolute, out var remote) ||
                remote.Scheme is not ("http" or "https"))
            {
                await WriteErrorAsync(net, "400 Bad Request").ConfigureAwait(false);
                return;
            }
            using var request = new HttpRequestMessage(HttpMethod.Get, remote);
            request.Headers.TryAddWithoutValidation("Cookie", _api.CookieHeader());
            request.Headers.TryAddWithoutValidation("User-Agent", "FengxiangMusic-PC/1.0");
            if (!string.IsNullOrWhiteSpace(range)) request.Headers.TryAddWithoutValidation("Range", range);
            using var response = await _http.SendAsync(request, HttpCompletionOption.ResponseHeadersRead, _cts.Token).ConfigureAwait(false);
            var code = (int)response.StatusCode;
            var reason = response.ReasonPhrase ?? "OK";
            var head = new StringBuilder();
            head.Append($"HTTP/1.1 {code} {reason}\r\n");
            head.Append($"Content-Type: {response.Content.Headers.ContentType?.ToString() ?? "application/octet-stream"}\r\n");
            if (response.Content.Headers.ContentLength is long length) head.Append($"Content-Length: {length}\r\n");
            if (response.Content.Headers.ContentRange is not null) head.Append($"Content-Range: {response.Content.Headers.ContentRange}\r\n");
            head.Append("Accept-Ranges: bytes\r\nConnection: close\r\n\r\n");
            var headBytes = Encoding.ASCII.GetBytes(head.ToString());
            await net.WriteAsync(headBytes, _cts.Token).ConfigureAwait(false);
            if (!string.Equals(method, "HEAD", StringComparison.OrdinalIgnoreCase) && response.IsSuccessStatusCode)
            {
                await using var body = await response.Content.ReadAsStreamAsync(_cts.Token).ConfigureAwait(false);
                await body.CopyToAsync(net, 64 * 1024, _cts.Token).ConfigureAwait(false);
            }
        }
        catch
        {
            // 连接中断/seek 取消是常态，不记录为全局错误
        }
    }

    private static async Task WriteErrorAsync(Stream net, string status)
    {
        var bytes = Encoding.ASCII.GetBytes($"HTTP/1.1 {status}\r\nContent-Length: 0\r\nConnection: close\r\n\r\n");
        await net.WriteAsync(bytes).ConfigureAwait(false);
    }

    public void Dispose()
    {
        _cts.Cancel();
        _listener.Stop();
        _http.Dispose();
        _cts.Dispose();
    }
}
