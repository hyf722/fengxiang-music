using System.Text.Json;
using System.IO;
using FengxiangMusic.Pc.Models;

namespace FengxiangMusic.Pc.Services;

public sealed class DownloadStore
{
    private readonly string _path;
    public List<DownloadItem> Items { get; private set; } = [];

    public DownloadStore()
    {
        _path = Path.Combine(AppPaths.DataDirectory, "downloads.json");
        try
        {
            if (File.Exists(_path))
                Items = JsonSerializer.Deserialize<List<DownloadItem>>(File.ReadAllText(_path)) ?? [];
        }
        catch { Items = []; }
    }

    public void Add(DownloadItem item)
    {
        Items.RemoveAll(x => x.Name == item.Name || x.LocalPath == item.LocalPath);
        Items.Insert(0, item);
        Save();
    }

    private void Save()
    {
        try { File.WriteAllText(_path, JsonSerializer.Serialize(Items)); } catch { }
    }
}
