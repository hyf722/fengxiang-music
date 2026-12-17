using System.Text.Json.Serialization;

namespace FengxiangMusic.Pc.Models;

public sealed class AuthStatus
{
    [JsonPropertyName("needs_setup")] public bool NeedsSetup { get; set; }
    [JsonPropertyName("invite_required")] public bool InviteRequired { get; set; }
    [JsonPropertyName("user")] public User? User { get; set; }
}

public sealed class User
{
    [JsonPropertyName("uid")] public string Uid { get; set; } = "";
    [JsonPropertyName("name")] public string Name { get; set; } = "";
    [JsonPropertyName("role")] public string Role { get; set; } = "";
    [JsonPropertyName("token")] public string? Token { get; set; }
}

public sealed class LoginResponse
{
    [JsonPropertyName("user")] public User? User { get; set; }
    [JsonPropertyName("error")] public string? Error { get; set; }
}

public sealed class DiscoverPlaylistResponse
{
    [JsonPropertyName("cat")] public string Cat { get; set; } = "";
    [JsonPropertyName("total")] public int Total { get; set; }
    [JsonPropertyName("has_more")] public bool HasMore { get; set; }
    [JsonPropertyName("cats")] public List<string> Cats { get; set; } = [];
    [JsonPropertyName("playlists")] public List<PlaylistCard> Playlists { get; set; } = [];
}

public sealed class PlaylistTracksResponse
{
    [JsonPropertyName("count")] public int Count { get; set; }
    [JsonPropertyName("tracks")] public List<Track> Tracks { get; set; } = [];
}

public sealed class SearchStartResponse
{
    [JsonPropertyName("token")] public string Token { get; set; } = "";
    [JsonPropertyName("sources")] public List<string> Sources { get; set; } = [];
}

public sealed class SearchPayload
{
    [JsonPropertyName("status")] public string Status { get; set; } = "running";
    [JsonPropertyName("count")] public int Count { get; set; }
    [JsonPropertyName("lossless_count")] public int LosslessCount { get; set; }
    [JsonPropertyName("tracks")] public List<Track> Tracks { get; set; } = [];
}

public sealed class MatchOneResponse
{
    [JsonPropertyName("state")] public string State { get; set; } = "";
    [JsonPropertyName("key")] public string Key { get; set; } = "";
    [JsonPropertyName("track")] public Track? Track { get; set; }
}

public sealed class FavoritesResponse
{
    [JsonPropertyName("tracks")] public List<Track> Tracks { get; set; } = [];
    [JsonPropertyName("count")] public int Count { get; set; }
}

public sealed class LocalPlaylistsResponse
{
    [JsonPropertyName("playlists")] public List<CloudPlaylist> Playlists { get; set; } = [];
}

public sealed class CloudPlaylist
{
    [JsonPropertyName("id")] public string Id { get; set; } = "";
    [JsonPropertyName("name")] public string Name { get; set; } = "";
    [JsonPropertyName("tracks")] public List<Track> Tracks { get; set; } = [];
    [JsonPropertyName("createdAt")] public long CreatedAt { get; set; }
    [JsonPropertyName("updatedAt")] public long? UpdatedAt { get; set; }
}

public sealed class DownloadJobResponse
{
    [JsonPropertyName("job")] public string Job { get; set; } = "";
}

public sealed class DownloadStatusResponse
{
    [JsonPropertyName("state")] public string State { get; set; } = "";
    [JsonPropertyName("done")] public long Done { get; set; }
    [JsonPropertyName("total")] public long Total { get; set; }
    [JsonPropertyName("file")] public string? File { get; set; }
    [JsonPropertyName("error")] public string? Error { get; set; }
}

public sealed class LyricResponse
{
    [JsonPropertyName("lrc")] public List<LrcLine> Lrc { get; set; } = [];
    [JsonPropertyName("error")] public string? Error { get; set; }
}
