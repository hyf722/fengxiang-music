using System.Text.Json;
using FengxiangMusic.Pc.Models;

namespace FengxiangMusic.Pc.Tests;

public class TrackQualityTests
{
    private static readonly JsonSerializerOptions Options = new() { PropertyNameCaseInsensitive = true };

    [Fact]
    public void TrackQualityFields_AreDeserializedFromServerPayload()
    {
        const string json = """
            {"id":"t1","title":"晴天","artists":"周杰伦","lossless":true,"lossless_verified":true,
             "hi_res":true,"quality_rank":3,"quality_label":"Hi-Res 24bit/96kHz",
             "sample_rate":96000,"bit_depth":24,"real_format":"FLAC","quality_pref":"high"}
            """;
        var track = JsonSerializer.Deserialize<Track>(json, Options)!;
        Assert.True(track.HiRes);
        Assert.True(track.LosslessVerified);
        Assert.Equal(3, track.QualityRank);
        Assert.Equal(96000, track.SampleRate);
        Assert.Equal(24, track.BitDepth);
        Assert.Equal("Hi-Res 24bit/96kHz", track.QualityLabel);
        Assert.Equal("周杰伦 · Hi-Res 24bit/96kHz", track.ArtistsWithQuality);
        Assert.Equal("high", track.QualityPref);
    }

    [Fact]
    public void OldCacheWithoutQualityFields_IsShownAsUnverifiedLossless()
    {
        var track = JsonSerializer.Deserialize<Track>(
            """{"id":"t2","title":"以父之名","artists":"周杰伦","lossless":true}""", Options)!;
        Assert.False(track.LosslessVerified);
        Assert.False(track.HiRes);
        Assert.Equal("周杰伦 · 无损（未校验）", track.ArtistsWithQuality);
    }

    [Fact]
    public void LossyTrack_DoesNotGetLosslessLabel()
    {
        var track = new Track { Artists = "周杰伦", Lossless = false, Ext = "MP3", QualityLabel = "MP3" };
        Assert.Equal("周杰伦 · MP3", track.ArtistsWithQuality);
    }
}
