using System.Text.Json;
using System.IO;
using FengxiangMusic.Pc.Models;

namespace FengxiangMusic.Pc.Services;

public sealed class HistoryService
{
    private sealed class Entry
    {
        public Track Track { get; set; } = new();
        public DateTime PlayedAt { get; set; }
    }

    private readonly string _path;
    private readonly List<Entry> _entries = [];

    public HistoryService()
    {
        _path = Path.Combine(AppPaths.DataDirectory, "history.json");
        try
        {
            if (File.Exists(_path))
                _entries = JsonSerializer.Deserialize<List<Entry>>(File.ReadAllText(_path)) ?? [];
        }
        catch { _entries = []; }
    }

    public IReadOnlyList<Track> Items => _entries
        .OrderByDescending(e => e.PlayedAt)
        .Select(e => e.Track)
        .ToList();

    public void Remember(Track track)
    {
        _entries.RemoveAll(e => e.Track.Id == track.Id ||
            (e.Track.Title == track.Title && e.Track.Artists == track.Artists));
        _entries.Add(new Entry { Track = track.Cloned(), PlayedAt = DateTime.Now });
        if (_entries.Count > 200)
            _entries.RemoveRange(0, _entries.Count - 200);
        Save();
    }

    public void Clear()
    {
        _entries.Clear();
        Save();
    }

    private void Save()
    {
        try { File.WriteAllText(_path, JsonSerializer.Serialize(_entries)); } catch { }
    }
}
