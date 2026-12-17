using FengxiangMusic.Pc.Models;

namespace FengxiangMusic.Pc.Services;

public sealed class PlayerQueue
{
    private readonly List<Track> _tracks = [];
    private int _index = -1;

    public PlayerQueue() { }
    public PlayerQueue(IEnumerable<Track> tracks) => SetTracks(tracks);

    public IReadOnlyList<Track> Tracks => _tracks;
    public int CurrentIndex => _index;
    public Track? Current => _index >= 0 && _index < _tracks.Count ? _tracks[_index] : null;
    public bool HasNext => _index + 1 < _tracks.Count;
    public bool HasPrevious => _index > 0;

    public void SetTracks(IEnumerable<Track> tracks)
    {
        _tracks.Clear();
        _tracks.AddRange(tracks);
        _index = _tracks.Count == 0 ? -1 : 0;
    }

    public void SetCurrent(Track track)
    {
        var found = IndexOf(track);
        _index = found >= 0 ? found : (_tracks.Count > 0 ? 0 : -1);
    }

    /// <summary>按对象引用、歌曲 Id、原始歌名/歌手依次定位队列项。</summary>
    public int IndexOf(Track track)
    {
        for (var i = 0; i < _tracks.Count; i++)
            if (ReferenceEquals(_tracks[i], track)) return i;
        if (!string.IsNullOrWhiteSpace(track.Id))
        {
            var byId = _tracks.FindIndex(t => t.Id == track.Id);
            if (byId >= 0) return byId;
        }
        if (!string.IsNullOrWhiteSpace(track.OriginTitle))
        {
            var byOrigin = _tracks.FindIndex(t =>
                t.OriginTitle == track.OriginTitle && t.OriginArtists == track.OriginArtists);
            if (byOrigin >= 0) return byOrigin;
        }
        return -1;
    }

    public bool ReplaceAt(int index, Track fresh)
    {
        if (index < 0 || index >= _tracks.Count) return false;
        _tracks[index] = fresh;
        return true;
    }

    public bool TryNext(out Track? track)
    {
        if (!HasNext)
        {
            track = null;
            return false;
        }
        _index++;
        track = Current;
        return true;
    }

    public bool TryPrevious(out Track? track)
    {
        if (!HasPrevious)
        {
            track = null;
            return false;
        }
        _index--;
        track = Current;
        return true;
    }

    public Track? ReplaceCurrent(Track fresh)
    {
        if (_index < 0 || _index >= _tracks.Count) return null;
        _tracks[_index] = fresh;
        return fresh;
    }
}
