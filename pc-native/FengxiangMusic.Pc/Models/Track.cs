using System.Text.Json.Serialization;
using System.IO;

namespace FengxiangMusic.Pc.Models;

public sealed class Track
{
    [JsonPropertyName("id")] public string Id { get; set; } = "";
    [JsonPropertyName("title")] public string Title { get; set; } = "";
    [JsonPropertyName("artists")] public string Artists { get; set; } = "";
    [JsonPropertyName("album")] public string Album { get; set; } = "";
    [JsonPropertyName("source")] public string Source { get; set; } = "";
    [JsonPropertyName("source_label")] public string SourceLabel { get; set; } = "";
    [JsonPropertyName("ext")] public string Ext { get; set; } = "";
    [JsonPropertyName("lossless")] public bool Lossless { get; set; }
    [JsonPropertyName("size")] public string Size { get; set; } = "";
    [JsonPropertyName("duration")] public int Duration { get; set; }
    [JsonPropertyName("duration_text")] public string DurationText { get; set; } = "";
    [JsonPropertyName("cover")] public string Cover { get; set; } = "";
    [JsonPropertyName("lrc")] public List<LrcLine> Lrc { get; set; } = [];
    [JsonPropertyName("url")] public string? Url { get; set; }
    [JsonPropertyName("headers")] public Dictionary<string, string> Headers { get; set; } = [];
    [JsonPropertyName("origin_title")] public string OriginTitle { get; set; } = "";
    [JsonPropertyName("origin_artists")] public string OriginArtists { get; set; } = "";
    [JsonPropertyName("origin_album_mid")] public string OriginAlbumMid { get; set; } = "";
    [JsonPropertyName("mid")] public string Mid { get; set; } = "";
    [JsonPropertyName("unresolved")] public bool Unresolved { get; set; }
    [JsonPropertyName("matched_by")] public string MatchedBy { get; set; } = "";
    [JsonPropertyName("real_format")] public string? RealFormat { get; set; }
    [JsonPropertyName("verified")] public bool Verified { get; set; }
    [JsonPropertyName("lossless_verified")] public bool LosslessVerified { get; set; }
    [JsonPropertyName("audio_checked")] public bool AudioChecked { get; set; }
    [JsonPropertyName("hi_res")] public bool HiRes { get; set; }
    [JsonPropertyName("quality_rank")] public int QualityRank { get; set; }
    [JsonPropertyName("quality_label")] public string QualityLabel { get; set; } = "";
    [JsonPropertyName("sample_rate")] public int SampleRate { get; set; }
    [JsonPropertyName("bit_depth")] public int BitDepth { get; set; }
    [JsonPropertyName("channels")] public int Channels { get; set; }
    [JsonPropertyName("quality_pref")] public string QualityPref { get; set; } = "";
    [JsonPropertyName("error")] public string? Error { get; set; }
    [JsonPropertyName("local_path")] public string LocalPath { get; set; } = "";

    [JsonIgnore] public bool HasLocalFile => !string.IsNullOrWhiteSpace(LocalPath) && File.Exists(LocalPath);
    [JsonIgnore] public bool ForceFresh { get; set; }
    [JsonIgnore] public string DisplayDuration => Duration > 0 ? $"{Duration / 60:00}:{Duration % 60:00}" : (DurationText ?? "");
    [JsonIgnore] public string FavoriteKey => $"{Title}::{Artists}";
    [JsonIgnore] public string CoverUrl => Cover;
    [JsonIgnore] public string ArtistsWithQuality
    {
        get
        {
            var label = !string.IsNullOrWhiteSpace(QualityLabel)
                ? QualityLabel
                : HiRes ? "Hi-Res" : LosslessVerified ? "无损" : Lossless ? "无损（未校验）" : "";
            return string.IsNullOrWhiteSpace(label) ? Artists : $"{Artists} · {label}";
        }
    }

    public Track Cloned() => (Track)MemberwiseClone();
}

public sealed class LrcLine
{
    [JsonPropertyName("time")] public long Time { get; set; }
    [JsonPropertyName("text")] public string Text { get; set; } = "";
}
