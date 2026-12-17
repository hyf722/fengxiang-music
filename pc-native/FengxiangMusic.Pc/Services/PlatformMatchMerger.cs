using FengxiangMusic.Pc.Models;

namespace FengxiangMusic.Pc.Services;

/// <summary>
/// 平台歌单的匹配结果按「原曲名::原歌手」对齐；服务端返回的曲目 id 在匹配前后会变化，
/// 因此不能用 id 或结果数组下标来对应 UI 列表中的原始顺序。
/// </summary>
public static class PlatformMatchMerger
{
    public static string Key(Track track)
        => $"{(string.IsNullOrWhiteSpace(track.OriginTitle) ? track.Title : track.OriginTitle)}::{(string.IsNullOrWhiteSpace(track.OriginArtists) ? track.Artists : track.OriginArtists)}";

    public static List<Track> Merge(IReadOnlyList<Track> baseTracks, IEnumerable<Track> incoming, Func<string, string>? resolveCover = null)
    {
        var byKey = new Dictionary<string, Track>();
        foreach (var track in incoming)
        {
            var key = Key(track);
            if (!byKey.ContainsKey(key)) byKey[key] = track;
        }

        var result = new List<Track>(baseTracks.Count);
        foreach (var raw in baseTracks)
        {
            if (!byKey.TryGetValue(Key(raw), out var matched))
            {
                result.Add(raw);
                continue;
            }
            if (string.IsNullOrWhiteSpace(matched.OriginTitle)) matched.OriginTitle = raw.OriginTitle;
            if (string.IsNullOrWhiteSpace(matched.OriginArtists)) matched.OriginArtists = raw.OriginArtists;
            if (string.IsNullOrWhiteSpace(matched.OriginAlbumMid)) matched.OriginAlbumMid = raw.OriginAlbumMid;
            if (!string.IsNullOrWhiteSpace(matched.Cover) && resolveCover is not null)
                matched.Cover = resolveCover(matched.Cover);
            if (string.IsNullOrWhiteSpace(matched.Cover)) matched.Cover = raw.Cover;
            result.Add(matched);
        }
        return result;
    }
}
