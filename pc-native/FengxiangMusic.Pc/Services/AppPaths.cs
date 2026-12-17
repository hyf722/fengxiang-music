using System.IO;

namespace FengxiangMusic.Pc.Services;

/// <summary>应用的本地数据目录。优先 LocalAppData；受限环境下回退到程序目录旁的 data。</summary>
public static class AppPaths
{
    public static void Log(string message)
    {
        try { File.AppendAllText(Path.Combine(DataDirectory, "boot.log"), $"[{DateTime.Now:HH:mm:ss}] {message}\n"); }
        catch { }
    }

    public static string DataDirectory
    {
        get
        {
            var forced = Environment.GetEnvironmentVariable("FENGXIANG_DATA_DIR");
            if (!string.IsNullOrWhiteSpace(forced))
            {
                Directory.CreateDirectory(forced);
                return forced;
            }
            var preferred = Path.Combine(
                Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
                "FengxiangMusic");
            try
            {
                Directory.CreateDirectory(preferred);
                var probe = Path.Combine(preferred, ".write-test");
                File.WriteAllText(probe, "");
                File.Delete(probe);
                return preferred;
            }
            catch
            {
                var fallback = Path.Combine(AppContext.BaseDirectory, "data");
                Directory.CreateDirectory(fallback);
                return fallback;
            }
        }
    }
}
