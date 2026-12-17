using FengxiangMusic.Pc.Models;

namespace FengxiangMusic.Pc.Services;

public static class LyricParser
{
    public static List<LrcLine> Parse(string? lrc)
    {
        if (string.IsNullOrWhiteSpace(lrc)) return [];
        var result = new List<LrcLine>();
        foreach (var raw in lrc.Split('\n'))
        {
            var line = raw.Trim();
            if (!line.StartsWith('[')) continue;
            var end = line.IndexOf(']');
            if (end <= 1) continue;
            var stamp = line[1..end];
            var parts = stamp.Split(':');
            if (parts.Length != 2 || !int.TryParse(parts[0], out var min) || !double.TryParse(parts[1], out var sec)) continue;
            var text = line[(end + 1)..].Trim();
            if (text.Length == 0) continue;
            result.Add(new LrcLine { Time = (long)((min * 60 + sec) * 1000), Text = text });
        }
        return result.OrderBy(x => x.Time).ToList();
    }
}
