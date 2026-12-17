using System.Net;
using System.IO;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;

namespace FengxiangMusic.Pc.Services;

/// <summary>把登录 Cookie 以 DPAPI 加密形式保存在当前 Windows 用户下。</summary>
public sealed class SessionStore
{
    private sealed class CookieDto
    {
        public string Name { get; set; } = "";
        public string Value { get; set; } = "";
        public string Domain { get; set; } = "";
        public string Path { get; set; } = "/";
        public DateTime Expires { get; set; }
    }

    private readonly string _path;
    private static readonly byte[] Entropy = Encoding.UTF8.GetBytes("FengxiangMusic.Pc.Session.v1");

    public SessionStore()
    {
        _path = Path.Combine(AppPaths.DataDirectory, "session.dat");
    }

    public CookieContainer Load()
    {
        var container = new CookieContainer();
        if (!File.Exists(_path)) return container;
        try
        {
            var encrypted = File.ReadAllBytes(_path);
            var plain = ProtectedData.Unprotect(encrypted, Entropy, DataProtectionScope.CurrentUser);
            var cookies = JsonSerializer.Deserialize<List<CookieDto>>(plain) ?? [];
            foreach (var c in cookies)
            {
                if (string.IsNullOrWhiteSpace(c.Name) || string.IsNullOrWhiteSpace(c.Domain)) continue;
                try
                {
                    var cookie = new Cookie(c.Name, c.Value, c.Path, c.Domain)
                    {
                        Expires = c.Expires <= DateTime.Now ? DateTime.Now.AddDays(30) : c.Expires,
                    };
                    container.Add(cookie);
                }
                catch
                {
                    // 单条损坏 Cookie 不影响其它登录态
                }
            }
        }
        catch
        {
            // 文件损坏或换了 Windows 用户：当作未登录
        }
        return container;
    }

    public void Save(CookieContainer container, Uri scope)
    {
        try
        {
            var cookies = container.GetCookies(scope).Cast<Cookie>()
                .Select(c => new CookieDto
                {
                    Name = c.Name,
                    Value = c.Value,
                    Domain = c.Domain,
                    Path = c.Path,
                    Expires = c.Expires,
                })
                .ToList();
            var plain = JsonSerializer.SerializeToUtf8Bytes(cookies);
            var encrypted = ProtectedData.Protect(plain, Entropy, DataProtectionScope.CurrentUser);
            File.WriteAllBytes(_path, encrypted);
        }
        catch
        {
            // 保存失败不能影响当前登录；下次启动重新登录即可
        }
    }

    public void Clear()
    {
        try { File.Delete(_path); } catch { }
    }
}
