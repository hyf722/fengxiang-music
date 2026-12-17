using System.Text.Json;
using FengxiangMusic.Pc.Models;
using FengxiangMusic.Pc.Services;

namespace FengxiangMusic.Pc.Tests;

public class PlatformPlaylistTests
{
    private static Track Raw(string id, string title, string artist) => new()
    {
        Id = id, Title = title, Artists = artist,
        OriginTitle = title, OriginArtists = artist,
        Unresolved = true,
    };

    [Fact]
    public void Merge_RealignsByOrigin_WhenIdsAndResultOrderChange()
    {
        var raw1 = Raw("raw-1", "A 原版", "x");
        var raw2 = Raw("raw-2", "B 原版", "y");
        var raw3 = Raw("raw-3", "C 未匹配", "z");
        var matched2 = new Track
        {
            Id = "new-2", Title = "B 匹配结果", Artists = "y", OriginTitle = "B 原版", OriginArtists = "y",
            Cover = "https://img/b.jpg", DurationText = "03:00", Unresolved = false,
        };
        var matched1 = new Track
        {
            Id = "new-1", Title = "A 匹配结果", Artists = "x", OriginTitle = "A 原版", OriginArtists = "x",
            Unresolved = false,
        };

        // 服务端只返回已有结果，而且顺序不是 UI 原始顺序；必须按原曲名+原歌手放回原槽位。
        var merged = PlatformMatchMerger.Merge([raw1, raw2, raw3], [matched2, matched1], u => "proxy:" + u);

        Assert.Equal(3, merged.Count);
        Assert.Equal("new-1", merged[0].Id);
        Assert.Equal("proxy:https://img/b.jpg", merged[1].Cover);
        Assert.Equal("new-2", merged[1].Id);
        Assert.Equal("raw-3", merged[2].Id);
        Assert.True(merged[2].Unresolved);
        Assert.Equal("A 原版", merged[0].OriginTitle);
    }

    [Fact]
    public void Key_FallsBackToCurrentFields_WhenOriginFieldsAreMissing()
    {
        var raw = Raw("1", "晴天", "周杰伦");
        raw.OriginTitle = "";
        raw.OriginArtists = "";
        var result = new Track { Title = "晴天", Artists = "周杰伦", OriginTitle = "晴天", OriginArtists = "周杰伦" };
        Assert.Equal(PlatformMatchMerger.Key(result), PlatformMatchMerger.Key(raw));
        Assert.Equal("晴天::周杰伦", PlatformMatchMerger.Key(raw));
    }

    [Fact]
    public void PlatformPlaylists_ParseNumericAndStringCounts_AndErrorEntry()
    {
        const string json = """
        {
          "provider": "wechat",
          "count": 3,
          "playlists": [
            { "id": "1", "name": "numeric", "count": 167, "cover": "", "creator": "me" },
            { "id": "2", "name": "string", "count": "105" },
            { "error": "网易云 cookie 已失效，请重新扫码" }
          ]
        }
        """;
        var res = JsonSerializer.Deserialize<PlatformPlaylistsResponse>(json)!;
        Assert.Equal(3, res.Playlists.Count);
        Assert.Equal(167, res.Playlists[0].CountValue);
        Assert.Equal("167 首", res.Playlists[0].CountText);
        Assert.Equal(105, res.Playlists[1].CountValue);
        Assert.Null(res.Playlists[0].Error);
        Assert.Contains("cookie", res.Playlists[2].Error);
    }
}
