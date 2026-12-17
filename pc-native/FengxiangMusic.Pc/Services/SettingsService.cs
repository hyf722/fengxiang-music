using System.Text.Json;
using System.Text.Json.Serialization;
using System.IO;
using FengxiangMusic.Pc.Models;

namespace FengxiangMusic.Pc.Services;

public sealed class SettingsService
{
    private readonly string _path;
    private static readonly JsonSerializerOptions Options = new()
    {
        WriteIndented = true,
        // 初始窗口位置用 NaN 表示“未设置”，默认序列化器会拒绝该值。
        NumberHandling = JsonNumberHandling.AllowNamedFloatingPointLiterals,
    };

    public AppSettings Current { get; private set; } = new();

    public SettingsService()
    {
        _path = Path.Combine(AppPaths.DataDirectory, "settings.json");
        Load();
    }

    private void Load()
    {
        try
        {
            if (File.Exists(_path))
                Current = JsonSerializer.Deserialize<AppSettings>(File.ReadAllText(_path), Options) ?? new AppSettings();
        }
        catch { Current = new AppSettings(); }
    }

    public void Save()
    {
        try { File.WriteAllText(_path, JsonSerializer.Serialize(Current, Options)); } catch { }
    }
}
