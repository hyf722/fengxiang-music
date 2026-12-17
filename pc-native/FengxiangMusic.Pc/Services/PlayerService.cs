using System.Windows.Threading;
using FengxiangMusic.Pc.Models;
using LibVLCSharp.Shared;

namespace FengxiangMusic.Pc.Services;

public enum PlaybackStatus { Stopped, Playing, Paused, Buffering, Error }

public sealed class PlayerService : IDisposable
{
    private readonly ApiClient _api;
    private readonly Dispatcher _dispatcher;
    private readonly LibVLC _vlc;
    private readonly MediaPlayer _player;
    private readonly StreamProxy _proxy;
    private readonly SemaphoreSlim _resolveLock = new(1, 1);
    private Media? _media;
    private bool _freshRetried;

    public PlayerQueue Queue { get; } = new();
    public PlaybackStatus Status { get; private set; } = PlaybackStatus.Stopped;
    public bool IsPlaying => _player.IsPlaying;
    public long PositionMs => Math.Max(0, _player.Time);
    public long DurationMs => Math.Max(0, _player.Length);
    public int Volume
    {
        get => _player.Volume;
        set => _player.Volume = Math.Clamp(value, 0, 100);
    }

    public event EventHandler<Track?>? TrackChanged;
    public event EventHandler? StateChanged;
    public event EventHandler? PositionChanged;
    public event EventHandler<string>? Error;

    public PlayerService(ApiClient api)
    {
        _api = api;
        _dispatcher = Dispatcher.CurrentDispatcher;
        Core.Initialize();
        _vlc = new LibVLC("--no-video", "--quiet");
        _player = new MediaPlayer(_vlc);
        _proxy = new StreamProxy(api);
        _player.PositionChanged += (_, _) => _dispatcher.BeginInvoke(() => PositionChanged?.Invoke(this, EventArgs.Empty));
        _player.TimeChanged += (_, _) => _dispatcher.BeginInvoke(() => PositionChanged?.Invoke(this, EventArgs.Empty));
        _player.LengthChanged += (_, _) => _dispatcher.BeginInvoke(() => PositionChanged?.Invoke(this, EventArgs.Empty));
        _player.Playing += (_, _) => SetStatus(PlaybackStatus.Playing);
        _player.Paused += (_, _) => SetStatus(PlaybackStatus.Paused);
        _player.Stopped += (_, _) => SetStatus(PlaybackStatus.Stopped);
        _player.Buffering += (_, _) => SetStatus(PlaybackStatus.Buffering);
        _player.EndReached += (_, _) => _dispatcher.BeginInvoke(async () =>
        {
            SetStatus(PlaybackStatus.Stopped);
            await NextAsync().ConfigureAwait(true);
        });
        _player.EncounteredError += (_, _) =>
        {
            var failed = Queue.Current;
            if (!_freshRetried && failed is not null && !failed.HasLocalFile)
            {
                _freshRetried = true;
                _dispatcher.BeginInvoke(async () =>
                {
                    failed.ForceFresh = true;
                    await PlayAsync(failed, isFreshRetry: true);
                });
                return;
            }
            SetStatus(PlaybackStatus.Error);
            Error?.Invoke(this, "播放失败，可能是音源过期");
        };
    }

    public void SetQueue(IEnumerable<Track> tracks)
    {
        Queue.SetTracks(tracks);
        TrackChanged?.Invoke(this, Queue.Current);
    }

    public async Task PlayAsync(Track track, CancellationToken ct = default, bool isFreshRetry = false)
    {
        if (!isFreshRetry) _freshRetried = false;
        // 先记下“用户点的原始队列项”的位置；重新匹配后歌曲 Id 会变化，
        // 不能让它默认落到队列第 0 项。
        var slot = Queue.IndexOf(track);
        var resolved = await ResolveAsync(track, ct).ConfigureAwait(true);
        if (resolved is null) return;
        resolved.Cover = _api.ResolveImageUrl(resolved.Cover);
        if (string.IsNullOrWhiteSpace(resolved.Cover)) resolved.Cover = track.Cover;
        if (slot >= 0) Queue.ReplaceAt(slot, resolved);
        Queue.SetCurrent(resolved);
        TrackChanged?.Invoke(this, Queue.Current);
        var uri = _proxy.ProxyFor(_api.StreamUri(resolved));
        _media?.Dispose();
        _media = new Media(_vlc, uri);
        _player.Play(_media);
    }

    public void Pause() => _player.Pause();

    public void Toggle()
    {
        if (_player.IsPlaying) _player.Pause();
        else if (_player.Media is not null) _player.Play();
    }

    public async Task NextAsync(CancellationToken ct = default)
    {
        if (Queue.TryNext(out var next) && next is not null)
            await PlayAsync(next, ct).ConfigureAwait(true);
    }

    public async Task PreviousAsync(CancellationToken ct = default)
    {
        if (Queue.TryPrevious(out var previous) && previous is not null)
            await PlayAsync(previous, ct).ConfigureAwait(true);
    }

    public void SeekTo(long ms)
    {
        if (DurationMs > 0) _player.Time = Math.Clamp(ms, 0, DurationMs);
    }

    private async Task<Track?> ResolveAsync(Track track, CancellationToken ct)
    {
        if (track.HasLocalFile) return track;
        if (!track.Unresolved && !string.IsNullOrWhiteSpace(track.Url)) return track;
        await _resolveLock.WaitAsync(ct).ConfigureAwait(true);
        try
        {
            var first = await _api.MatchOneAsync(track, track.ForceFresh, ct).ConfigureAwait(true);
            if (first.State == "ready" && first.Track is not null && !string.IsNullOrWhiteSpace(first.Track.Url))
            {
                first.Track.ForceFresh = false;
                return first.Track;
            }
            for (var i = 0; i < 20; i++)
            {
                await Task.Delay(1000, ct).ConfigureAwait(true);
                var status = await _api.MatchOneStatusAsync(track, ct).ConfigureAwait(true);
                if (status.State == "ready" && status.Track is not null && !string.IsNullOrWhiteSpace(status.Track.Url))
                {
                    status.Track.ForceFresh = false;
                    return status.Track;
                }
                if (status.State == "unknown") break;
            }
            Error?.Invoke(this, "没有找到可播放的音源");
            return null;
        }
        catch (Exception ex)
        {
            Error?.Invoke(this, ex.Message);
            return null;
        }
        finally { _resolveLock.Release(); }
    }

    private void SetStatus(PlaybackStatus status)
    {
        _dispatcher.BeginInvoke(() =>
        {
            Status = status;
            StateChanged?.Invoke(this, EventArgs.Empty);
        });
    }

    public void Dispose()
    {
        _media?.Dispose();
        _proxy.Dispose();
        _player.Dispose();
        _vlc.Dispose();
        _resolveLock.Dispose();
    }
}
