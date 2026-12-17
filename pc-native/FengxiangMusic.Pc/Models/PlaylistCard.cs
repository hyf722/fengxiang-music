using System.Text.Json.Serialization;

namespace FengxiangMusic.Pc.Models;

public sealed class PlaylistCard
{
    [JsonPropertyName("provider")] public string Provider { get; set; } = "";
    [JsonPropertyName("id")] public string Id { get; set; } = "";
    [JsonPropertyName("name")] public string Name { get; set; } = "";
    [JsonPropertyName("cover")] public string Cover { get; set; } = "";
    [JsonPropertyName("play_count")] public long PlayCount { get; set; }
    [JsonPropertyName("track_count")] public int TrackCount { get; set; }
    [JsonPropertyName("creator")] public string Creator { get; set; } = "";
    [JsonIgnore] public string CoverUrl => Cover;
    [JsonIgnore] public string Subtitle => $"{TrackCount} 首" + (string.IsNullOrWhiteSpace(Creator) ? "" : $" · {Creator}");
    [JsonIgnore] public string PlayCountText => PlayCount > 10000 ? $"{PlayCount / 10000.0:0.#} 万" : PlayCount.ToString();
}
