using FengxiangMusic.Pc.Models;
using FengxiangMusic.Pc.Services;

namespace FengxiangMusic.Pc.Tests;

public class PlayerQueueTests
{
    private static Track T(string id, string title = "x") => new() { Id = id, Title = title, Artists = "a" };

    [Fact]
    public void Next_FromMiddle_ReturnsFollowingTrack()
    {
        var q = new PlayerQueue([T("a"), T("b"), T("c")]);
        q.SetCurrent(T("a"));
        Assert.True(q.TryNext(out var next));
        Assert.Equal("b", next!.Id);
        Assert.Equal(1, q.CurrentIndex);
    }

    [Fact]
    public void Next_AtEnd_ReturnsFalse()
    {
        var q = new PlayerQueue([T("a")]);
        q.SetCurrent(T("a"));
        Assert.False(q.TryNext(out _));
        Assert.Equal("a", q.Current!.Id);
    }

    [Fact]
    public void Previous_AtStart_ReturnsFalse()
    {
        var q = new PlayerQueue([T("a"), T("b")]);
        q.SetCurrent(T("a"));
        Assert.False(q.TryPrevious(out _));
    }

    [Fact]
    public void SetCurrent_ByOrigin_WhenIdIsFresh()
    {
        var q = new PlayerQueue([
            new Track { Id = "1", OriginTitle = "X", OriginArtists = "Y" },
            new Track { Id = "2", OriginTitle = "Z", OriginArtists = "W" },
        ]);
        q.SetCurrent(new Track { Id = "fresh", OriginTitle = "Z", OriginArtists = "W" });
        Assert.Equal("2", q.Current?.Id);
    }

    [Fact]
    public void ReplaceCurrent_UpdatesQueueInPlace()
    {
        var q = new PlayerQueue([T("a"), T("b")]);
        q.SetCurrent(T("b"));
        var fresh = new Track { Id = "fresh", Title = "new", Artists = "x", Url = "https://example.invalid/a.flac" };
        var result = q.ReplaceCurrent(fresh);
        Assert.Same(fresh, result);
        Assert.Equal("fresh", q.Current!.Id);
        Assert.Equal(2, q.Tracks.Count);
    }

    [Fact]
    public void FreshMatch_KeepsOriginalSlot_WhenIdChangesAndOriginIsMissing()
    {
        var first = T("first", "first");
        var second = T("old-id", "second");
        var q = new PlayerQueue([first, second]);
        q.SetCurrent(second);
        var fresh = new Track { Id = "new-id", Title = "second", Artists = "a" };

        // 真实播放流程：先按原始队列项定位 slot，再替换为重新匹配的结果。
        var slot = q.IndexOf(second);
        Assert.Equal(1, slot);
        Assert.True(q.ReplaceAt(slot, fresh));
        q.SetCurrent(fresh);

        Assert.Equal(1, q.CurrentIndex);
        Assert.Same(fresh, q.Current);
        Assert.True(q.TryPrevious(out var previous));
        Assert.Same(first, previous);
        Assert.True(q.TryNext(out var next));
        Assert.Same(fresh, next);
        Assert.False(q.TryNext(out _));
    }

    [Fact]
    public void IndexOf_PrefersReference_WhenTwoTracksShareAnId()
    {
        var first = T("same", "first");
        var second = T("same", "second");
        var q = new PlayerQueue([first, second]);
        Assert.Equal(1, q.IndexOf(second));
    }

    [Fact]
    public void ReplaceAt_OutOfRange_ReturnsFalse()
    {
        var q = new PlayerQueue([T("a")]);
        Assert.False(q.ReplaceAt(-1, T("x")));
        Assert.False(q.ReplaceAt(1, T("x")));
        Assert.Equal("a", q.Tracks[0].Id);
    }
}
