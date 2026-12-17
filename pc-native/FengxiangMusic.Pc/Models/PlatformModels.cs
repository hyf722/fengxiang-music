using System.Text.Json;
using System.Text.Json.Serialization;
using CommunityToolkit.Mvvm.ComponentModel;

namespace FengxiangMusic.Pc.Models;

/// <summary>第三方平台绑定状态（/api/accounts）。</summary>
public sealed class PlatformAccountsResponse
{
    [JsonPropertyName("accounts")] public List<PlatformAccount> Accounts { get; set; } = [];
}

public sealed class PlatformAccount : ObservableObject
{
    [JsonPropertyName("key")] public string Key { get; set; } = "";
    [JsonPropertyName("label")] public string Label { get; set; } = "";
    [JsonPropertyName("note")] public string Note { get; set; } = "";
    [JsonPropertyName("mode")] public string Mode { get; set; } = "";
    [JsonPropertyName("bound")] public bool Bound { get; set; }
    [JsonPropertyName("via")] public string Via { get; set; } = "";
    [JsonPropertyName("usable")] public bool Usable { get; set; }
    [JsonPropertyName("nickname")] public string Nickname { get; set; } = "";

    private bool _isSelected;
    [JsonIgnore] public bool IsSelected
    {
        get => _isSelected;
        set => SetProperty(ref _isSelected, value);
    }
    /// <summary>侧栏里使用的短平台名，与网页端保持一致。</summary>
    [JsonIgnore] public string SidebarLabel => Key switch
    {
        "wechat" or "qq" => "QQ音乐",
        "netease" => "网易云",
        "bilibili" => "B站",
        "soda" => "汽水音乐",
        _ => Label,
    };
}

public sealed class PlatformPlaylistsResponse
{
    [JsonPropertyName("provider")] public string Provider { get; set; } = "";
    [JsonPropertyName("count")] public int Count { get; set; }
    [JsonPropertyName("playlists")] public List<PlatformPlaylistInfo> Playlists { get; set; } = [];
}

public sealed class PlatformPlaylistInfo
{
    [JsonPropertyName("id")] public string Id { get; set; } = "";
    [JsonPropertyName("name")] public string Name { get; set; } = "";
    // QQ 接口有时返回字符串形式的数量，有时返回数字，保留原始 JSON 再宽松读取。
    [JsonPropertyName("count")] public JsonElement Count { get; set; }
    [JsonPropertyName("cover")] public string? Cover { get; set; } = "";
    [JsonPropertyName("creator")] public string? Creator { get; set; } = "";
    [JsonPropertyName("error")] public string? Error { get; set; }

    [JsonIgnore] public string Provider { get; set; } = "";
    [JsonIgnore] public int CountValue
    {
        get
        {
            if (Count.ValueKind == JsonValueKind.Number && Count.TryGetInt32(out var n)) return n;
            if (Count.ValueKind == JsonValueKind.String && int.TryParse(Count.GetString(), out var s)) return s;
            return 0;
        }
    }
    [JsonIgnore] public string CountText => CountValue > 0 ? $"{CountValue} 首" : "";
    [JsonIgnore] public string CoverUrl => string.IsNullOrWhiteSpace(Cover) ? "" : Cover;
}

public sealed class PlatformMatchStartResponse
{
    [JsonPropertyName("token")] public string Token { get; set; } = "";
    [JsonPropertyName("total")] public int Total { get; set; }
    [JsonPropertyName("reused")] public int Reused { get; set; }
    [JsonPropertyName("todo")] public int Todo { get; set; }
    [JsonPropertyName("rest")] public int Rest { get; set; }
    [JsonPropertyName("window")] public int Window { get; set; }
    [JsonPropertyName("error")] public string? Error { get; set; }
}

public sealed class PlatformMatchResultResponse
{
    [JsonPropertyName("status")] public string Status { get; set; } = "running";
    [JsonPropertyName("done")] public int Done { get; set; }
    [JsonPropertyName("total")] public int Total { get; set; }
    [JsonPropertyName("reused")] public int Reused { get; set; }
    [JsonPropertyName("window")] public int Window { get; set; }
    [JsonPropertyName("rest")] public int Rest { get; set; }
    [JsonPropertyName("matched")] public int Matched { get; set; }
    [JsonPropertyName("lossless")] public int Lossless { get; set; }
    [JsonPropertyName("tracks")] public List<Track> Tracks { get; set; } = [];
    [JsonPropertyName("error")] public string? Error { get; set; }
}

public sealed class PlatformMatchMoreResponse
{
    [JsonPropertyName("token")] public string Token { get; set; } = "";
    [JsonPropertyName("queued")] public int Queued { get; set; }
    [JsonPropertyName("rest")] public int Rest { get; set; }
    [JsonPropertyName("window")] public int Window { get; set; }
    [JsonPropertyName("reused")] public int Reused { get; set; }
}

public sealed class PlatformLoginStartResponse
{
    [JsonPropertyName("provider")] public string Provider { get; set; } = "";
    [JsonPropertyName("state")] public string State { get; set; } = "";
    [JsonPropertyName("image")] public string? Image { get; set; }
    [JsonPropertyName("qr")] public string? Qr { get; set; }
    [JsonPropertyName("uuid")] public string? Uuid { get; set; }
    [JsonPropertyName("error")] public string? Error { get; set; }
    [JsonPropertyName("message")] public string? Message { get; set; }
}

public sealed class PlatformLoginPollResponse
{
    [JsonPropertyName("provider")] public string Provider { get; set; } = "";
    [JsonPropertyName("state")] public string State { get; set; } = "";
    [JsonPropertyName("message")] public string? Message { get; set; }
}
