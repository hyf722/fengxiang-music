using System.Collections.ObjectModel;
using System.IO;
using System.Windows.Threading;
using System.Windows.Media.Imaging;
using CommunityToolkit.Mvvm.ComponentModel;
using CommunityToolkit.Mvvm.Input;
using FengxiangMusic.Pc.Models;
using FengxiangMusic.Pc.Services;

namespace FengxiangMusic.Pc.ViewModels;

public enum AppPage { Discover, Playlist, Search, Favorites, History, Downloads, Settings, Player, Modes, Platform, HiRes }

public sealed class MainViewModel : ObservableObject
{
    private readonly SessionStore _sessionStore;
    private readonly AuthService _auth;
    private readonly SettingsService _settings;
    private readonly HistoryService _history;
    private readonly DownloadStore _downloadStore;
    private readonly PlayerService _player;
    private readonly DispatcherTimer _timer;
    private readonly HashSet<string> _favoriteKeys = [];
    private List<Track> _currentList = [];
    private int _searchSeq;
    private int _discoverOffset;
    private readonly List<Track> _platformBaseTracks = [];
    private CancellationTokenSource? _platformBindCts;
    private string? _bindingProvider;
    private PlatformAccount? _selectedPlatformAccount;
    private string _platformPlaylistsMessage = "";
    private string _platformBindTitle = "";
    private string _platformBindMessage = "";
    private System.Windows.Media.ImageSource? _platformBindImage;
    private string _platformMatchToken = "";
    private string _platformPlaylistProvider = "";
    private string _platformPlaylistId = "";
    private string _platformPlaylistCoverRaw = "";
    private string _platformMatchSummary = "";
    private int _platformMatchRest;
    private int _platformMatchSeq;
    private bool _platformMatching;
    private bool _isPlatformPlaylistActive;

    public ApiClient Api { get; }
    public PlayerQueue Queue => _player.Queue;

    public ObservableCollection<PlaylistCard> DiscoverPlaylists { get; } = [];
    public ObservableCollection<PlaylistCard> RecommendedPlaylists { get; } = [];
    private PlaylistCard? _heroPlaylist;
    public PlaylistCard? HeroPlaylist
    {
        get => _heroPlaylist;
        private set
        {
            if (SetProperty(ref _heroPlaylist, value)) OnPropertyChanged(nameof(HasHero));
        }
    }
    public bool HasHero => HeroPlaylist is not null;
    public ObservableCollection<CloudPlaylist> LocalPlaylists { get; } = [];
    public ObservableCollection<Track> PlaylistTracks { get; } = [];
    public ObservableCollection<Track> SearchResults { get; } = [];
    public ObservableCollection<Track> SearchSuggestions { get; } = [];
    public ObservableCollection<Track> HiResResults { get; } = [];
    public ObservableCollection<Track> Favorites { get; } = [];
    public ObservableCollection<Track> History { get; } = [];
    public ObservableCollection<DownloadItem> Downloads { get; } = [];
    public ObservableCollection<PlatformAccount> PlatformAccounts { get; } = [];
    public ObservableCollection<PlatformAccount> BoundPlatformAccounts { get; } = [];
    public ObservableCollection<PlatformPlaylistInfo> PlatformPlaylists { get; } = [];

    public string LoginName { get; set; } = "";
    public string LoginPassword { get; set; } = "";
    public string LoginInvite { get; set; } = "";

    private bool _showLogin = true;
    public bool ShowLogin { get => _showLogin; private set => SetProperty(ref _showLogin, value); }
    private bool _isRegister;
    public bool IsRegister
    {
        get => _isRegister;
        set
        {
            if (!SetProperty(ref _isRegister, value)) return;
            OnPropertyChanged(nameof(LoginButtonText));
            OnPropertyChanged(nameof(LoginModeLinkText));
        }
    }
    public string LoginButtonText => IsRegister ? "注册并进入" : "登录";
    public string LoginModeLinkText => IsRegister ? "已有账号？返回登录" : "没有账号？用邀请码注册";
    private string _loginError = "";
    public string LoginError { get => _loginError; private set => SetProperty(ref _loginError, value); }

    private AppPage _page = AppPage.Discover;
    public AppPage Page
    {
        get => _page;
        private set
        {
            if (!SetProperty(ref _page, value)) return;
            OnPropertyChanged(nameof(IsDiscover));
            OnPropertyChanged(nameof(IsPlaylist));
            OnPropertyChanged(nameof(IsSearch));
            OnPropertyChanged(nameof(IsFavorites));
            OnPropertyChanged(nameof(IsHistory));
            OnPropertyChanged(nameof(IsDownloads));
            OnPropertyChanged(nameof(IsSettings));
            OnPropertyChanged(nameof(IsPlayer));
            OnPropertyChanged(nameof(IsModes));
            OnPropertyChanged(nameof(IsPlatform));
            OnPropertyChanged(nameof(IsHiRes));
        }
    }
    public bool IsDiscover => Page == AppPage.Discover;
    public bool IsPlaylist => Page == AppPage.Playlist;
    public bool IsSearch => Page == AppPage.Search;
    public bool IsFavorites => Page == AppPage.Favorites;
    public bool IsHistory => Page == AppPage.History;
    public bool IsDownloads => Page == AppPage.Downloads;
    public bool IsSettings => Page == AppPage.Settings;
    public bool IsPlayer => Page == AppPage.Player;
    public bool IsModes => Page == AppPage.Modes;
    public bool IsPlatform => Page == AppPage.Platform;
    public bool IsHiRes => Page == AppPage.HiRes;

    // ---- 平台账号 / 平台歌单 UI 状态 ----
    public string PlatformPlaylistsMessage
    {
        get => _platformPlaylistsMessage;
        private set
        {
            if (SetProperty(ref _platformPlaylistsMessage, value)) OnPropertyChanged(nameof(HasPlatformPlaylistsMessage));
        }
    }
    public bool HasPlatformPlaylistsMessage => !string.IsNullOrWhiteSpace(PlatformPlaylistsMessage);
    public bool HasBoundPlatforms => BoundPlatformAccounts.Count > 0;
    public bool HasNoBoundPlatforms => !HasBoundPlatforms;
    public bool ShowPlatformProviderTabs => BoundPlatformAccounts.Count > 1;

    private void NotifyPlatformSidebarChanged()
    {
        OnPropertyChanged(nameof(HasBoundPlatforms));
        OnPropertyChanged(nameof(HasNoBoundPlatforms));
        OnPropertyChanged(nameof(ShowPlatformProviderTabs));
    }
    public bool IsPlatformBindActive => !string.IsNullOrWhiteSpace(_bindingProvider);
    public string PlatformBindTitle { get => _platformBindTitle; private set => SetProperty(ref _platformBindTitle, value); }
    public string PlatformBindMessage { get => _platformBindMessage; private set => SetProperty(ref _platformBindMessage, value); }
    public System.Windows.Media.ImageSource? PlatformBindImage { get => _platformBindImage; private set => SetProperty(ref _platformBindImage, value); }
    public bool IsSelectedPlatformBound => _selectedPlatformAccount?.Usable == true;
    public bool IsSelectedPlatformUnbound => _selectedPlatformAccount is not null && !IsSelectedPlatformBound;
    public bool CanQrBindSelectedPlatform => IsSelectedPlatformUnbound && _selectedPlatformAccount?.Mode == "qr";
    public string SelectedPlatformTitle => _selectedPlatformAccount is null ? "" :
        $"{_selectedPlatformAccount.Label} · {(IsSelectedPlatformBound ? "已绑定" : "未绑定")}";
    public string SelectedPlatformHint
    {
        get
        {
            var account = _selectedPlatformAccount;
            if (account is null) return "选择一个平台查看或绑定它的歌单";
            if (IsSelectedPlatformBound)
                return string.IsNullOrWhiteSpace(account.Nickname)
                    ? "已绑定，可读取该平台歌单"
                    : $"{account.Nickname} · 可读取该平台歌单";
            if (account.Key == "soda")
                return "汽水音乐凭证需要从 App 抓取，暂不支持 PC 端直接导入；可在网页端绑定后回到这里刷新。";
            if (account.Via == "wechat") return "微信绑定后已自动可用，无需单独扫码";
            return string.IsNullOrWhiteSpace(account.Note) ? "绑定后即可读取该平台歌单" : account.Note;
        }
    }
    public bool IsPlatformPlaylistActive { get => _isPlatformPlaylistActive; private set { if (SetProperty(ref _isPlatformPlaylistActive, value)) OnPropertyChanged(nameof(HasMorePlatformMatches)); } }
    public string PlatformMatchSummary { get => _platformMatchSummary; private set => SetProperty(ref _platformMatchSummary, value); }
    public bool HasMorePlatformMatches => IsPlatformPlaylistActive && _platformMatchRest > 0 && !_platformMatching && !string.IsNullOrWhiteSpace(_platformMatchToken);

    private void NotifySelectedPlatformChanged()
    {
        OnPropertyChanged(nameof(IsSelectedPlatformBound));
        OnPropertyChanged(nameof(IsSelectedPlatformUnbound));
        OnPropertyChanged(nameof(CanQrBindSelectedPlatform));
        OnPropertyChanged(nameof(SelectedPlatformTitle));
        OnPropertyChanged(nameof(SelectedPlatformHint));
    }

    private string _playlistTitle = "歌单";
    public string PlaylistTitle { get => _playlistTitle; private set => SetProperty(ref _playlistTitle, value); }
    private string _playlistCover = "";
    public string PlaylistCover { get => _playlistCover; private set => SetProperty(ref _playlistCover, value); }
    private string _searchText = "";
    public string SearchText { get => _searchText; set => SetProperty(ref _searchText, value); }
    private bool _busy;
    public bool Busy { get => _busy; private set { if (SetProperty(ref _busy, value)) OnPropertyChanged(nameof(IsIdle)); } }
    public bool IsIdle => !Busy;
    private string _statusText = "正在连接蜂享音乐…";
    public string StatusText { get => _statusText; private set => SetProperty(ref _statusText, value); }

    private Track? _currentTrack;
    public Track? CurrentTrack
    {
        get => _currentTrack;
        private set
        {
            if (!SetProperty(ref _currentTrack, value)) return;
            OnPropertyChanged(nameof(CurrentTitle));
            OnPropertyChanged(nameof(CurrentArtist));
            OnPropertyChanged(nameof(CurrentCover));
            OnPropertyChanged(nameof(IsFavorite));
            OnPropertyChanged(nameof(HasTrack));
        }
    }
    public string CurrentTitle => CurrentTrack?.Title ?? "还没有播放的歌";
    public string CurrentArtist => CurrentTrack?.Artists ?? "选择一首歌开始";
    public string CurrentCover => CurrentTrack?.CoverUrl ?? "";
    private bool _isPlaying;
    public bool IsPlaying
    {
        get => _isPlaying;
        private set
        {
            if (SetProperty(ref _isPlaying, value)) OnPropertyChanged(nameof(PlayPauseGlyph));
        }
    }
    public string PlayPauseGlyph => IsPlaying ? "⏸" : "▶";
    public bool CloseToTray
    {
        get => _settings.Current.CloseToTray;
        set
        {
            if (_settings.Current.CloseToTray == value) return;
            _settings.Current.CloseToTray = value;
            _settings.Save();
            OnPropertyChanged();
        }
    }
    private static readonly string[] AudioQualityKeys = ["smart", "high", "lossless", "hires"];
    public IReadOnlyList<string> AudioQualityOptions { get; } =
        ["智能（速度优先）", "音质优先（实测选优）", "仅无损（真 FLAC/PCM）", "仅 Hi-Res（24bit/高采样率）"];
    private static string NormalizeAudioQuality(string? value)
    {
        var key = (value ?? "").Trim().ToLowerInvariant();
        return AudioQualityKeys.Contains(key) ? key : "smart";
    }
    public int AudioQualityIndex
    {
        get => Array.IndexOf(AudioQualityKeys, NormalizeAudioQuality(_settings.Current.AudioQuality));
        set
        {
            if (value < 0 || value >= AudioQualityKeys.Length) return;
            var next = AudioQualityKeys[value];
            if (NormalizeAudioQuality(_settings.Current.AudioQuality) == next) return;
            _settings.Current.AudioQuality = next;
            _settings.Save();
            Api.AudioQuality = next;
            OnPropertyChanged();
            StatusText = $"音质偏好已切换为「{AudioQualityOptions[value]}」；已打开的歌单可点「重新匹配」按新偏好重跑";
        }
    }
    private string _hiResKeyword = "周杰伦";
    public string HiResKeyword { get => _hiResKeyword; set => SetProperty(ref _hiResKeyword, value); }
    public IReadOnlyList<string> HiResScopeOptions { get; } = ["仅 Hi-Res（高于 CD）", "真无损（含 Hi-Res）"];
    private int _hiResScopeIndex;
    public int HiResScopeIndex
    {
        get => _hiResScopeIndex;
        set { if (SetProperty(ref _hiResScopeIndex, value)) OnPropertyChanged(nameof(HiResSearchText)); }
    }
    private bool _hiResBusy;
    public bool HiResBusy
    {
        get => _hiResBusy;
        private set { if (SetProperty(ref _hiResBusy, value)) OnPropertyChanged(nameof(HiResSearchText)); }
    }
    public string HiResSearchText => _hiResBusy ? "校验中…" : _hiResScopeIndex == 0 ? "搜索 Hi-Res" : "搜索真无损";
    private string _hiResStatus = "";
    public string HiResStatus { get => _hiResStatus; private set => SetProperty(ref _hiResStatus, value); }
    private int _hiResSeq;
    private bool _hiResLoaded;
    private long _position;
    public long Position { get => _position; private set { if (SetProperty(ref _position, value)) OnPropertyChanged(nameof(PositionText)); } }
    private long _duration;
    public long Duration
    {
        get => _duration;
        private set
        {
            if (!SetProperty(ref _duration, value)) return;
            OnPropertyChanged(nameof(DurationText));
            OnPropertyChanged(nameof(SliderMaximum));
            OnPropertyChanged(nameof(HasTrack));
        }
    }
    public long SliderMaximum => Duration > 0 ? Duration : 1;
    public bool HasTrack => CurrentTrack is not null;
    public string PositionText => FormatTime(Position);
    public string DurationText => FormatTime(Duration);
    private int _volume = 75;
    public int Volume { get => _volume; set { if (SetProperty(ref _volume, value)) _player.Volume = value; } }
    public bool IsFavorite => CurrentTrack is not null && _favoriteKeys.Contains(CurrentTrack.FavoriteKey);

    private string _activeLyric = "";
    public string ActiveLyric { get => _activeLyric; private set => SetProperty(ref _activeLyric, value); }
    public ObservableCollection<LrcLine> Lyrics { get; } = [];

    public IAsyncRelayCommand InitializeCommand { get; }
    public IAsyncRelayCommand LoginCommand { get; }
    public IAsyncRelayCommand RegisterCommand { get; }
    public IAsyncRelayCommand LogoutCommand { get; }
    public IAsyncRelayCommand RefreshDiscoverCommand { get; }
    public IAsyncRelayCommand<PlaylistCard> OpenPlaylistCommand { get; }
    public IAsyncRelayCommand<CloudPlaylist> OpenLocalPlaylistCommand { get; }
    public IAsyncRelayCommand<PlatformAccount> SelectPlatformProviderCommand { get; }
    public IAsyncRelayCommand RefreshPlatformCommand { get; }
    public IAsyncRelayCommand<PlatformPlaylistInfo> OpenPlatformPlaylistCommand { get; }
    public IAsyncRelayCommand StartPlatformBindCommand { get; }
    public IRelayCommand CancelPlatformBindCommand { get; }
    public IAsyncRelayCommand UnbindPlatformCommand { get; }
    public IAsyncRelayCommand LoadMorePlatformMatchesCommand { get; }
    public IAsyncRelayCommand RematchPlatformPlaylistCommand { get; }
    public IAsyncRelayCommand SearchCommand { get; }
    public IAsyncRelayCommand OpenHiResCommand { get; }
    public IAsyncRelayCommand HiResSearchCommand { get; }
    public IAsyncRelayCommand<Track> PlayTrackCommand { get; }
    public IAsyncRelayCommand PlayAllCommand { get; }
    public IAsyncRelayCommand ToggleCommand { get; }
    public IAsyncRelayCommand NextCommand { get; }
    public IAsyncRelayCommand PreviousCommand { get; }
    public IAsyncRelayCommand ToggleFavoriteCommand { get; }
    public IAsyncRelayCommand<Track> DownloadCommand { get; }
    public IAsyncRelayCommand<DownloadItem> PlayDownloadCommand { get; }
    public IRelayCommand<string> NavigateCommand { get; }
    public IRelayCommand<string> SeekCommand { get; }
    public IRelayCommand<string> OpenModeCommand { get; }
    public IRelayCommand ShowLoginCommand { get; }
    public IRelayCommand ToggleRegisterCommand { get; }

    public MainViewModel()
    {
        _sessionStore = new SessionStore();
        var baseArg = Environment.GetCommandLineArgs()
            .FirstOrDefault(a => a.StartsWith("--base-url=", StringComparison.OrdinalIgnoreCase));
        var baseText = baseArg?["--base-url=".Length..]
            ?? Environment.GetEnvironmentVariable("FENGXIANG_BASE_URL");
        Uri? baseUri = Uri.TryCreate(baseText, UriKind.Absolute, out var parsed) ? parsed : null;
        Api = new ApiClient(_sessionStore, baseUri);
        _auth = new AuthService(Api);
        _settings = new SettingsService();
        Api.AudioQuality = NormalizeAudioQuality(_settings.Current.AudioQuality);
        _history = new HistoryService();
        _downloadStore = new DownloadStore();
        _player = new PlayerService(Api);

        InitializeCommand = new AsyncRelayCommand(InitializeAsync);
        LoginCommand = new AsyncRelayCommand(LoginAsync);
        RegisterCommand = new AsyncRelayCommand(RegisterAsync);
        LogoutCommand = new AsyncRelayCommand(LogoutAsync);
        RefreshDiscoverCommand = new AsyncRelayCommand(() => LoadDiscoverAsync(nextPage: true));
        OpenPlaylistCommand = new AsyncRelayCommand<PlaylistCard>(OpenPlaylistAsync);
        OpenLocalPlaylistCommand = new AsyncRelayCommand<CloudPlaylist>(OpenLocalPlaylistAsync);
        SelectPlatformProviderCommand = new AsyncRelayCommand<PlatformAccount>(SelectPlatformProviderAsync);
        RefreshPlatformCommand = new AsyncRelayCommand(RefreshPlatformAsync);
        OpenPlatformPlaylistCommand = new AsyncRelayCommand<PlatformPlaylistInfo>(p => OpenPlatformPlaylistCoreAsync(p, false));
        StartPlatformBindCommand = new AsyncRelayCommand(StartPlatformBindAsync);
        CancelPlatformBindCommand = new RelayCommand(CancelPlatformBind);
        UnbindPlatformCommand = new AsyncRelayCommand(UnbindPlatformAsync);
        LoadMorePlatformMatchesCommand = new AsyncRelayCommand(LoadMorePlatformMatchesAsync);
        RematchPlatformPlaylistCommand = new AsyncRelayCommand(RematchPlatformPlaylistAsync);
        SearchCommand = new AsyncRelayCommand(SearchAsync);
        OpenHiResCommand = new AsyncRelayCommand(OpenHiResAsync);
        HiResSearchCommand = new AsyncRelayCommand(RunHiResSearchAsync);
        PlayTrackCommand = new AsyncRelayCommand<Track>(PlayTrackAsync);
        PlayAllCommand = new AsyncRelayCommand(PlayAllAsync);
        ToggleCommand = new AsyncRelayCommand(async () => { _player.Toggle(); await Task.CompletedTask; });
        NextCommand = new AsyncRelayCommand(async () => await _player.NextAsync());
        PreviousCommand = new AsyncRelayCommand(async () => await _player.PreviousAsync());
        ToggleFavoriteCommand = new AsyncRelayCommand(ToggleFavoriteAsync);
        DownloadCommand = new AsyncRelayCommand<Track>(DownloadAsync);
        PlayDownloadCommand = new AsyncRelayCommand<DownloadItem>(PlayDownloadAsync);
        NavigateCommand = new RelayCommand<string>(Navigate);
        SeekCommand = new RelayCommand<string>(Seek);
        OpenModeCommand = new RelayCommand<string>(OpenMode);
        ShowLoginCommand = new RelayCommand(() => ShowLogin = true);
        ToggleRegisterCommand = new RelayCommand(() => IsRegister = !IsRegister);

        _player.TrackChanged += (_, t) => CurrentTrack = t;
        _player.StateChanged += (_, _) =>
        {
            IsPlaying = _player.IsPlaying;
            if (_player.Status == PlaybackStatus.Error) StatusText = "播放失败";
        };
        _player.PositionChanged += (_, _) =>
        {
            Position = _player.PositionMs;
            Duration = _player.DurationMs;
            UpdateLyric();
        };
        _player.Error += (_, message) => StatusText = message;

        _timer = new DispatcherTimer { Interval = TimeSpan.FromMilliseconds(300) };
        _timer.Tick += (_, _) =>
        {
            Position = _player.PositionMs;
            Duration = _player.DurationMs;
            IsPlaying = _player.IsPlaying;
        };
        _timer.Start();
        foreach (var item in _downloadStore.Items) Downloads.Add(item);
    }

    public void ApplyWindowSettings(System.Windows.Window window)
    {
        if (!double.IsNaN(_settings.Current.MainLeft)) window.Left = _settings.Current.MainLeft;
        if (!double.IsNaN(_settings.Current.MainTop)) window.Top = _settings.Current.MainTop;
        if (_settings.Current.MainWidth > 600) window.Width = _settings.Current.MainWidth;
        if (_settings.Current.MainHeight > 400) window.Height = _settings.Current.MainHeight;
    }

    public void SaveWindowSettings(System.Windows.Window window)
    {
        _settings.Current.MainLeft = window.Left;
        _settings.Current.MainTop = window.Top;
        _settings.Current.MainWidth = window.Width;
        _settings.Current.MainHeight = window.Height;
        _settings.Save();
    }

    private async Task InitializeAsync()
    {
        Busy = true;
        try
        {
            var ok = await _auth.RestoreAsync();
            ShowLogin = !ok;
            if (ok) await OnLoggedInAsync();
            else StatusText = _auth.NeedsSetup ? "还没有账号，先创建管理员账号" : "登录后开始使用";
        }
        catch (Exception ex)
        {
            StatusText = ex.Message;
            ShowLogin = true;
        }
        finally { Busy = false; }
    }

    private async Task LoginAsync()
    {
        if (string.IsNullOrWhiteSpace(LoginName) || string.IsNullOrWhiteSpace(LoginPassword))
        {
            LoginError = "填写账号和密码";
            return;
        }
        Busy = true;
        LoginError = "";
        try
        {
            await _auth.LoginAsync(LoginName.Trim(), LoginPassword);
            ShowLogin = false;
            await OnLoggedInAsync();
        }
        catch (Exception ex) { LoginError = ex.Message; }
        finally { Busy = false; }
    }

    private async Task RegisterAsync()
    {
        if (string.IsNullOrWhiteSpace(LoginName) || LoginPassword.Length < 6)
        {
            LoginError = "账号不能为空，密码至少 6 位";
            return;
        }
        Busy = true;
        LoginError = "";
        try
        {
            await _auth.RegisterAsync(LoginName.Trim(), LoginPassword, LoginInvite.Trim());
            ShowLogin = false;
            await OnLoggedInAsync();
        }
        catch (Exception ex) { LoginError = ex.Message; }
        finally { Busy = false; }
    }

    private async Task OnLoggedInAsync()
    {
        LoginPassword = "";
        IsRegister = false;
        _discoverOffset = 0;
        await LoadFavoritesAsync();
        LoadHistory();
        await LoadLocalPlaylistsAsync();
        await LoadPlatformAccountsAsync();
        await LoadDiscoverAsync();
        Page = AppPage.Discover;
        StatusText = $"已登录 · {_auth.User?.Name}";
        if (_selectedPlatformAccount is { Usable: true } active && BoundPlatformAccounts.Any(a => a.Key == active.Key))
            await LoadPlatformPlaylistsAsync(active.Key);
    }

    private async Task LogoutAsync()
    {
        _favoriteKeys.Clear();
        DiscoverPlaylists.Clear();
        RecommendedPlaylists.Clear();
        HeroPlaylist = null;
        PlaylistTracks.Clear();
            SearchResults.Clear();
            SearchSuggestions.Clear();
        Favorites.Clear();
        LoginPassword = "";
        LoginInvite = "";
        _discoverOffset = 0;
        StopPlatformPlaylistContext();
        CancelPlatformBind();
        PlatformAccounts.Clear();
        BoundPlatformAccounts.Clear();
        PlatformPlaylists.Clear();
        PlatformPlaylistsMessage = "";
        NotifyPlatformSidebarChanged();
        _selectedPlatformAccount = null;
        NotifySelectedPlatformChanged();
        ShowLogin = true;
        StatusText = "已退出登录";
        try { await _auth.LogoutAsync(); } catch { }
    }

    private async Task LoadDiscoverAsync(bool nextPage = false)
    {
        if (nextPage) _discoverOffset += 18;
        Busy = true;
        try
        {
            var res = await Api.GetDiscoverPlaylistsAsync(offset: _discoverOffset, limit: 18);
            if (nextPage && (res.Playlists.Count == 0 || (res.Total > 0 && _discoverOffset >= res.Total)))
            {
                _discoverOffset = 0;
                res = await Api.GetDiscoverPlaylistsAsync(offset: 0, limit: 18);
            }
            DiscoverPlaylists.Clear();
            foreach (var item in res.Playlists)
            {
                item.Cover = Api.ResolveImageUrl(item.Cover);
                DiscoverPlaylists.Add(item);
            }
            HeroPlaylist = DiscoverPlaylists.FirstOrDefault();
            RecommendedPlaylists.Clear();
            foreach (var item in DiscoverPlaylists.Skip(1)) RecommendedPlaylists.Add(item);
            StatusText = $"为你推荐 {Math.Max(res.Total, res.Playlists.Count)} 个歌单";
        }
        catch (ApiUnauthorizedException) { ShowLogin = true; }
        catch (Exception ex) { StatusText = ex.Message; }
        finally { Busy = false; }
    }

    private async Task OpenPlaylistAsync(PlaylistCard? card)
    {
        if (card is null) return;
        StopPlatformPlaylistContext();
        CancelPlatformBind();
        Busy = true;
        try
        {
            var res = await Api.GetPlaylistAsync(card.Provider, card.Id);
            PlaylistTracks.Clear();
            foreach (var track in res.Tracks)
            {
                track.Cover = Api.ResolveImageUrl(track.Cover);
                if (string.IsNullOrWhiteSpace(track.Cover)) track.Cover = card.Cover;
                PlaylistTracks.Add(track);
            }
            _currentList = PlaylistTracks.ToList();
            PlaylistTitle = card.Name;
            PlaylistCover = card.Cover;
            Page = AppPage.Playlist;
            StatusText = $"{res.Count} 首歌";
        }
        catch (ApiUnauthorizedException) { ShowLogin = true; }
        catch (Exception ex) { StatusText = ex.Message; }
        finally { Busy = false; }
    }

    private async Task<int> LoadLocalPlaylistsAsync()
    {
        try
        {
            var res = await Api.GetLocalPlaylistsAsync();
            LocalPlaylists.Clear();
            foreach (var playlist in res.Playlists) LocalPlaylists.Add(playlist);
            return LocalPlaylists.Count;
        }
        catch (ApiUnauthorizedException) { ShowLogin = true; return 0; }
        catch { return 0; }
    }

    private async Task OpenLocalPlaylistAsync(CloudPlaylist? playlist)
    {
        if (playlist is null) return;
        StopPlatformPlaylistContext();
        CancelPlatformBind();
        PlaylistTracks.Clear();
            foreach (var track in playlist.Tracks)
            {
                track.Cover = Api.ResolveImageUrl(track.Cover);
                if (!track.HasLocalFile) { track.Unresolved = true; track.Url = null; track.ForceFresh = true; }
                PlaylistTracks.Add(track);
        }
        _currentList = PlaylistTracks.ToList();
        PlaylistTitle = playlist.Name;
        PlaylistCover = "";
        Page = AppPage.Playlist;
        StatusText = $"{playlist.Tracks.Count} 首歌";
        await Task.CompletedTask;
    }

    private async Task SearchAsync()
    {
        var q = SearchText.Trim();
        if (q.Length == 0)
        {
            StatusText = "请输入歌曲、歌手或专辑名称";
            return;
        }
        var seq = ++_searchSeq;
        Busy = true;
        StatusText = $"正在搜索「{q}」…";
        try
        {
            var start = await Api.StartSearchAsync(q);
            for (var i = 0; i < 60; i++)
            {
                await Task.Delay(400);
                if (seq != _searchSeq) return;
                var res = await Api.GetSearchResultAsync(start.Token);
                SearchResults.Clear();
                SearchSuggestions.Clear();
                foreach (var track in res.Tracks)
                {
                    track.Cover = Api.ResolveImageUrl(track.Cover);
                    SearchResults.Add(track);
                    if (SearchSuggestions.Count < 3) SearchSuggestions.Add(track);
                }
                if (res.Status == "done")
                {
                    _currentList = SearchResults.ToList();
                    Page = AppPage.Search;
                    StatusText = $"找到 {res.Count} 首";
                    return;
                }
            }
            StatusText = "搜索超时，请稍后重试";
        }
        catch (ApiUnauthorizedException) { ShowLogin = true; }
        catch (Exception ex) { StatusText = ex.Message; }
        finally { if (seq == _searchSeq) Busy = false; }
    }

    private async Task OpenHiResAsync()
    {
        Page = AppPage.HiRes;
        StatusText = "高规格在线音乐";
        if (!_hiResLoaded) await RunHiResSearchAsync();
    }

    /// <summary>高规格在线音乐入口：直接按搜索接口的严格 quality 模式拉取并展示，默认找周杰伦的 Hi-Res 样例。</summary>
    private async Task RunHiResSearchAsync()
    {
        var q = HiResKeyword.Trim();
        if (q.Length == 0) { HiResStatus = "请输入歌曲、歌手或专辑名称"; return; }
        var seq = ++_hiResSeq;
        HiResBusy = true;
        HiResStatus = HiResScopeIndex == 0 ? "正在寻找并通过文件头校验 Hi-Res 音源…" : "正在寻找并通过文件头校验真无损音源…";
        HiResResults.Clear();
        try
        {
            var quality = HiResScopeIndex == 0 ? "hires" : "lossless";
            var start = await Api.StartSearchAsync(q, false, CancellationToken.None, quality);
            for (var i = 0; i < 110; i++)
            {
                await Task.Delay(450);
                if (seq != _hiResSeq) return;
                var res = await Api.GetSearchResultAsync(start.Token);
                if (seq != _hiResSeq) return;
                if (res.Status != "done") continue;
                var hi = 0;
                var cd = 0;
                foreach (var track in res.Tracks)
                {
                    track.Cover = Api.ResolveImageUrl(track.Cover);
                    HiResResults.Add(track);
                    if (track.HiRes) hi++;
                    else if (track.LosslessVerified) cd++;
                }
                _hiResLoaded = true;
                if (HiResResults.Count > 0) _currentList = HiResResults.ToList();
                HiResStatus = HiResResults.Count == 0
                    ? (HiResScopeIndex == 0 ? "这次没有找到通过校验的 Hi-Res 音源，可切换「真无损」或换关键词" : "这次没有找到通过校验的真无损音源，可换关键词或稍后重试")
                    : $"找到 {HiResResults.Count} 首 · Hi-Res {hi} 首 · CD 真无损 {cd} 首";
                return;
            }
            HiResStatus = "搜索超时，可以点击「搜索」重试";
        }
        catch (ApiUnauthorizedException) { ShowLogin = true; }
        catch (Exception ex) { HiResStatus = ex.Message; }
        finally { if (seq == _hiResSeq) HiResBusy = false; }
    }

    private async Task PlayTrackAsync(Track? track)
    {
        if (track is null) return;
        var list = Page switch
        {
            AppPage.Search => SearchResults.ToList(),
            AppPage.HiRes => HiResResults.ToList(),
            AppPage.Favorites => Favorites.ToList(),
            AppPage.History => History.ToList(),
            _ => _currentList,
        };
        if (list.Count > 0) _player.SetQueue(list);
        try
        {
            await _player.PlayAsync(track);
            _history.Remember(_player.Queue.Current ?? track);
            LoadHistory();
            await LoadLyricsAsync(_player.Queue.Current ?? track);
        }
        catch (Exception ex) { StatusText = ex.Message; }
    }

    private async Task PlayAllAsync()
    {
        var first = Page switch
        {
            AppPage.Search => SearchResults.FirstOrDefault(),
            AppPage.HiRes => HiResResults.FirstOrDefault(),
            AppPage.Favorites => Favorites.FirstOrDefault(),
            AppPage.History => History.FirstOrDefault(),
            _ => _currentList.FirstOrDefault(),
        };
        if (first is not null) await PlayTrackAsync(first);
    }

    private async Task LoadFavoritesAsync()
    {
        try
        {
            var res = await Api.GetFavoritesAsync();
            Favorites.Clear();
            _favoriteKeys.Clear();
            foreach (var track in res.Tracks)
            {
                track.Cover = Api.ResolveImageUrl(track.Cover);
                // 收藏里可能保存着过期的上游地址；播放时重新匹配当前可用音源。
                track.Unresolved = true;
                track.Url = null;
                track.ForceFresh = true;
                Favorites.Add(track);
                _favoriteKeys.Add(track.FavoriteKey);
            }
            OnPropertyChanged(nameof(IsFavorite));
        }
        catch (ApiUnauthorizedException) { ShowLogin = true; }
        catch { }
    }

    private async Task ToggleFavoriteAsync()
    {
        var track = CurrentTrack;
        if (track is null) return;
        var key = track.FavoriteKey;
        var was = _favoriteKeys.Contains(key);
        if (was) _favoriteKeys.Remove(key); else _favoriteKeys.Add(key);
        OnPropertyChanged(nameof(IsFavorite));
        try
        {
            if (was) await Api.RemoveFavoriteAsync(track);
            else await Api.AddFavoriteAsync(track);
            await LoadFavoritesAsync();
        }
        catch (Exception ex)
        {
            if (was) _favoriteKeys.Add(key); else _favoriteKeys.Remove(key);
            OnPropertyChanged(nameof(IsFavorite));
            StatusText = ex.Message;
        }
    }

    private async Task DownloadAsync(Track? track)
    {
        if (track is null) return;
        try
        {
            StatusText = $"开始下载「{track.Title}」…";
            var payload = track;
            if (track.Unresolved || string.IsNullOrWhiteSpace(track.Url))
            {
                var first = await Api.MatchOneAsync(track, false);
                if (first.State == "ready" && first.Track is not null && !string.IsNullOrWhiteSpace(first.Track.Url))
                    payload = first.Track;
                else
                {
                    for (var i = 0; i < 30; i++)
                    {
                        await Task.Delay(1000);
                        var status = await Api.MatchOneStatusAsync(track);
                        if (status.State == "ready" && status.Track is not null && !string.IsNullOrWhiteSpace(status.Track.Url))
                        {
                            payload = status.Track;
                            break;
                        }
                        if (status.State == "unknown") break;
                    }
                }
                if (string.IsNullOrWhiteSpace(payload.Url))
                {
                    StatusText = "没有找到可下载的音源";
                    return;
                }
            }
            var job = await Api.StartDownloadAsync(payload);
            for (var i = 0; i < 120; i++)
            {
                await Task.Delay(1000);
                var status = await Api.GetDownloadStatusAsync(job.Job);
                if (status.State == "done")
                {
                    if (string.IsNullOrWhiteSpace(status.File)) { StatusText = "下载完成但没有文件名"; return; }
                    var dir = Path.Combine(AppPaths.DataDirectory, "downloads");
                    Directory.CreateDirectory(dir);
                    var destination = Path.Combine(dir, status.File);
                    StatusText = $"正在保存到本地：{status.File}";
                    await Api.DownloadFileAsync(status.File, destination);
                    var length = new FileInfo(destination).Length;
                    var item = new DownloadItem
                    {
                        Name = status.File,
                        Title = track.Title,
                        Artists = track.Artists,
                        LocalPath = destination,
                        Size = length,
                        SizeText = $"{length / 1024.0 / 1024.0:0.#} MB",
                        Cover = track.Cover,
                    };
                    _downloadStore.Add(item);
                    Downloads.Insert(0, item);
                    StatusText = $"已下载：{track.Title}";
                    return;
                }
                if (status.State == "error") { StatusText = status.Error ?? "下载失败"; return; }
                if (status.Total > 0) StatusText = $"下载中 {status.Done * 100 / status.Total}%";
            }
        }
        catch (ApiUnauthorizedException) { ShowLogin = true; }
        catch (Exception ex) { StatusText = ex.Message; }
    }

    private async Task PlayDownloadAsync(DownloadItem? item)
    {
        if (item is null || !File.Exists(item.LocalPath)) return;
        var track = new Track
        {
            Id = "local-" + item.Name,
            Title = item.Title,
            Artists = item.Artists,
            LocalPath = item.LocalPath,
            Cover = item.Cover,
        };
        _player.SetQueue([track]);
        await _player.PlayAsync(track);
        await LoadLyricsAsync(track);
    }

    private async Task LoadLyricsAsync(Track track)
    {
        Lyrics.Clear();
        ActiveLyric = "";
        try
        {
            var res = await Api.GetLyricAsync(track.Title, track.Artists);
            foreach (var line in res.Lrc) Lyrics.Add(line);
            UpdateLyric();
        }
        catch { }
    }

    private void UpdateLyric()
    {
        if (Lyrics.Count == 0) return;
        var current = Lyrics.LastOrDefault(l => l.Time <= Position);
        ActiveLyric = current?.Text ?? "";
    }

    private void LoadHistory()
    {
        History.Clear();
        foreach (var track in _history.Items)
        {
            track.Cover = Api.ResolveImageUrl(track.Cover);
            // 历史记录保存的播放地址会过期，不直接复用。
            track.Unresolved = true;
            track.Url = null;
            track.ForceFresh = true;
            History.Add(track);
        }
    }

    // -----------------------------------------------------------------
    // 平台账号与平台歌单（/api/accounts、/api/playlists、/api/playlist/...）
    // -----------------------------------------------------------------
    private async Task LoadPlatformAccountsAsync()
    {
        try
        {
            var previousKey = _selectedPlatformAccount?.Key;
            var res = await Api.GetPlatformAccountsAsync();
            PlatformAccounts.Clear();
            foreach (var account in res.Accounts)
            {
                account.IsSelected = false;
                PlatformAccounts.Add(account);
            }
            BoundPlatformAccounts.Clear();
            var usable = PlatformAccounts.Where(a => a.Usable).ToList();
            foreach (var account in usable)
            {
                if (account.Key == "soda") continue;
                // 微信登录会同时写入 qq 会话，侧栏只保留一个 QQ 音乐入口。
                if (account.Key == "qq" && usable.Any(a => a.Key == "wechat")) continue;
                BoundPlatformAccounts.Add(account);
            }
            NotifyPlatformSidebarChanged();
            var selected = !string.IsNullOrWhiteSpace(previousKey)
                ? BoundPlatformAccounts.FirstOrDefault(a => a.Key == previousKey)
                : null;
            selected ??= BoundPlatformAccounts.FirstOrDefault();
            if (selected is null && !string.IsNullOrWhiteSpace(previousKey))
                selected = PlatformAccounts.FirstOrDefault(a => a.Key == previousKey);
            selected ??= PlatformAccounts.FirstOrDefault(a => a.Usable) ?? PlatformAccounts.FirstOrDefault();
            if (selected is not null)
            {
                selected.IsSelected = true;
                _selectedPlatformAccount = selected;
            }
            else
            {
                _selectedPlatformAccount = null;
                PlatformPlaylistsMessage = "没有可用的平台账号，请重新登录后刷新";
            }
            NotifySelectedPlatformChanged();
        }
        catch (ApiUnauthorizedException) { ShowLogin = true; }
        catch (Exception ex) { PlatformPlaylistsMessage = $"读取平台账号失败：{ex.Message}"; }
    }

    private async Task EnterPlatformAsync()
    {
        try
        {
            if (PlatformAccounts.Count == 0)
            {
                PlatformPlaylistsMessage = "正在读取平台账号…";
                await LoadPlatformAccountsAsync();
            }
            var selected = _selectedPlatformAccount ?? PlatformAccounts.FirstOrDefault(a => a.Usable) ?? PlatformAccounts.FirstOrDefault();
            if (selected is null)
            {
                PlatformPlaylists.Clear();
                PlatformPlaylistsMessage = "没有可用的平台账号";
                return;
            }
            foreach (var account in PlatformAccounts) account.IsSelected = account.Key == selected.Key;
            _selectedPlatformAccount = selected;
            NotifySelectedPlatformChanged();
            StatusText = SelectedPlatformTitle;
            if (selected.Usable) await LoadPlatformPlaylistsAsync(selected.Key);
            else PlatformPlaylists.Clear();
        }
        catch (ApiUnauthorizedException) { ShowLogin = true; }
        catch (Exception ex) { PlatformPlaylistsMessage = ex.Message; }
    }

    private async Task SelectPlatformProviderAsync(PlatformAccount? account)
    {
        if (account is null) return;
        CancelPlatformBind();
        var selected = PlatformAccounts.FirstOrDefault(a => a.Key == account.Key) ?? account;
        foreach (var item in PlatformAccounts) item.IsSelected = item.Key == selected.Key;
        _selectedPlatformAccount = selected;
        NotifySelectedPlatformChanged();
        PlatformPlaylists.Clear();
        PlatformPlaylistsMessage = "";
        if (selected.Usable) await LoadPlatformPlaylistsAsync(selected.Key);
    }

    private async Task RefreshPlatformAsync()
    {
        await LoadPlatformAccountsAsync();
        if (_selectedPlatformAccount is { Usable: true } selected)
        {
            await LoadPlatformPlaylistsAsync(selected.Key);
        }
        else
        {
            PlatformPlaylists.Clear();
        }
    }

    private async Task LoadPlatformPlaylistsAsync(string provider)
    {
        PlatformPlaylists.Clear();
        PlatformPlaylistsMessage = "读取歌单中…";
        try
        {
            var res = await Api.GetPlatformPlaylistsAsync(provider);
            var failure = res.Playlists.FirstOrDefault(p => !string.IsNullOrWhiteSpace(p.Error));
            if (failure is not null)
            {
                PlatformPlaylistsMessage = failure.Error!;
                return;
            }
            foreach (var item in res.Playlists)
            {
                if (string.IsNullOrWhiteSpace(item.Id) || item.Id == "0") continue;
                item.Provider = provider;
                item.Cover = Api.ResolveImageUrl(item.Cover);
                PlatformPlaylists.Add(item);
            }
            PlatformPlaylistsMessage = PlatformPlaylists.Count == 0
                ? "这个平台没有可见歌单"
                : "";
        }
        catch (ApiUnauthorizedException) { ShowLogin = true; }
        catch (Exception ex) { PlatformPlaylistsMessage = $"读取平台歌单失败：{ex.Message}"; }
    }

    private void CancelPlatformBind()
    {
        try { _platformBindCts?.Cancel(); } catch { }
        _platformBindCts?.Dispose();
        _platformBindCts = null;
        if (_bindingProvider is null) return;
        _bindingProvider = null;
        PlatformBindImage = null;
        PlatformBindTitle = "";
        PlatformBindMessage = "";
        OnPropertyChanged(nameof(IsPlatformBindActive));
    }

    private async Task StartPlatformBindAsync()
    {
        var account = _selectedPlatformAccount;
        if (account is null || account.Usable || account.Mode != "qr") return;
        CancelPlatformBind();
        var cts = new CancellationTokenSource();
        _platformBindCts = cts;
        _bindingProvider = account.Key;
        PlatformBindTitle = $"绑定 {account.Label}";
        PlatformBindMessage = "正在获取二维码…";
        PlatformBindImage = null;
        OnPropertyChanged(nameof(IsPlatformBindActive));
        try
        {
            var start = await Api.StartPlatformLoginAsync(account.Key, cts.Token);
            if (cts.IsCancellationRequested || _bindingProvider != account.Key) return;
            PlatformBindImage = DecodePlatformQr(start.Image);
            PlatformBindMessage = start.Error ?? start.Message ?? "请使用手机 App 扫码";
            if (start.State is "failed" or "error" or "expired" or "denied" or "unsupported" or "blocked")
            {
                PlatformBindMessage = start.Error ?? PlatformLoginStateLabel(start.State);
                return;
            }
            _ = PollPlatformBindAsync(account, cts);
        }
        catch (OperationCanceledException) { }
        catch (ApiUnauthorizedException) { ShowLogin = true; CancelPlatformBind(); }
        catch (Exception ex) { if (!cts.IsCancellationRequested) PlatformBindMessage = $"获取二维码失败：{ex.Message}"; }
    }

    private async Task PollPlatformBindAsync(PlatformAccount account, CancellationTokenSource cts)
    {
        var ct = cts.Token;
        var ticks = 0;
        try
        {
            while (!ct.IsCancellationRequested && _bindingProvider == account.Key)
            {
                await Task.Delay(1600, ct);
                ticks++;
                var status = await Api.PollPlatformLoginAsync(account.Key, ct);
                if (ct.IsCancellationRequested || _bindingProvider != account.Key) return;
                switch (status.State)
                {
                    case "waiting":
                        PlatformBindMessage = $"等待扫码…已等待 {ticks * 16 / 10} 秒";
                        break;
                    case "scanned":
                        PlatformBindMessage = status.Message ?? "已扫码，请在手机上确认登录";
                        break;
                    case "success":
                        PlatformBindMessage = "绑定成功，正在同步平台歌单…";
                        await OnPlatformBoundAsync(account);
                        return;
                    default:
                        PlatformBindMessage = status.Message ?? PlatformLoginStateLabel(status.State);
                        return;
                }
            }
        }
        catch (OperationCanceledException) { }
        catch (ApiUnauthorizedException) { ShowLogin = true; }
        catch (Exception ex) { if (!ct.IsCancellationRequested) PlatformBindMessage = $"查询绑定状态失败：{ex.Message}"; }
    }

    private static string PlatformLoginStateLabel(string state) => state switch
    {
        "expired" => "二维码已过期，请重新出码",
        "denied" => "你在手机上取消了登录",
        "blocked" => "扫码被平台风控拒绝，请改用网页端绑定",
        "unsupported" => "该平台当前不支持扫码登录",
        "failed" or "error" => "绑定失败，请重试",
        _ => "登录状态异常",
    };

    private async Task OnPlatformBoundAsync(PlatformAccount account)
    {
        var key = account.Key;
        CancelPlatformBind();
        await LoadPlatformAccountsAsync();
        var selected = PlatformAccounts.FirstOrDefault(a => a.Key == key)
            ?? PlatformAccounts.FirstOrDefault(a => a.Usable);
        if (selected is null) return;
        foreach (var item in PlatformAccounts) item.IsSelected = item.Key == selected.Key;
        _selectedPlatformAccount = selected;
        NotifySelectedPlatformChanged();
        PlatformPlaylists.Clear();
        if (selected.Usable) await LoadPlatformPlaylistsAsync(selected.Key);
        PlatformPlaylistsMessage = "";
        StatusText = $"{selected.Label} 绑定成功 · {PlatformPlaylists.Count} 个歌单";
    }

    private async Task UnbindPlatformAsync()
    {
        var account = _selectedPlatformAccount;
        if (account is null) return;
        try
        {
            CancelPlatformBind();
            await Api.DeletePlatformSessionAsync(account.Key);
            if (account.Key == "wechat") await Api.DeletePlatformSessionAsync("qq");
            StatusText = $"{account.Label} 已解绑";
            await LoadPlatformAccountsAsync();
            PlatformPlaylists.Clear();
            if (_selectedPlatformAccount is { Usable: true } selected) await LoadPlatformPlaylistsAsync(selected.Key);
            else PlatformPlaylistsMessage = "已解绑，请选择平台重新绑定";
        }
        catch (ApiUnauthorizedException) { ShowLogin = true; }
        catch (Exception ex) { PlatformPlaylistsMessage = $"解绑失败：{ex.Message}"; }
    }

    private static System.Windows.Media.ImageSource? DecodePlatformQr(string? dataImage)
    {
        if (string.IsNullOrWhiteSpace(dataImage)) return null;
        var comma = dataImage.IndexOf(',');
        var payload = comma >= 0 ? dataImage[(comma + 1)..] : dataImage;
        try
        {
            var bytes = Convert.FromBase64String(payload);
            using var stream = new MemoryStream(bytes);
            var image = new BitmapImage();
            image.BeginInit();
            image.CacheOption = BitmapCacheOption.OnLoad;
            image.StreamSource = stream;
            image.EndInit();
            image.Freeze();
            return image;
        }
        catch { return null; }
    }

    private void StopPlatformPlaylistContext()
    {
        _platformMatchSeq++;
        _platformMatchToken = "";
        _platformPlaylistProvider = "";
        _platformPlaylistId = "";
        _platformPlaylistCoverRaw = "";
        _platformBaseTracks.Clear();
        _platformMatchRest = 0;
        _platformMatching = false;
        PlatformMatchSummary = "";
        IsPlatformPlaylistActive = false;
        OnPropertyChanged(nameof(HasMorePlatformMatches));
    }

    private async Task OpenPlatformPlaylistCoreAsync(PlatformPlaylistInfo? playlist, bool force)
    {
        if (playlist is null || string.IsNullOrWhiteSpace(playlist.Provider) || string.IsNullOrWhiteSpace(playlist.Id)) return;
        CancelPlatformBind();
        StopPlatformPlaylistContext();
        var seq = _platformMatchSeq;
        _platformPlaylistProvider = playlist.Provider;
        _platformPlaylistId = playlist.Id;
        _platformPlaylistCoverRaw = playlist.Cover ?? "";
        PlaylistTitle = playlist.Name;
        PlaylistCover = Api.ResolveImageUrl(_platformPlaylistCoverRaw);
        PlaylistTracks.Clear();
        _currentList = [];
        IsPlatformPlaylistActive = true;
        PlatformMatchSummary = force ? "正在重新匹配平台歌单…" : "正在载入平台歌单…";
        StatusText = "读取平台歌单…";
        Page = AppPage.Playlist;
        try
        {
            var res = await Api.GetPlaylistAsync(playlist.Provider, playlist.Id);
            if (seq != _platformMatchSeq) return;
            _platformBaseTracks.Clear();
            foreach (var track in res.Tracks)
            {
                track.Cover = Api.ResolveImageUrl(track.Cover);
                _platformBaseTracks.Add(track);
                PlaylistTracks.Add(track);
            }
            _currentList = PlaylistTracks.ToList();
            StatusText = $"{res.Tracks.Count} 首歌";
            if (res.Tracks.Count == 0)
            {
                PlatformMatchSummary = "这个平台歌单是空的";
                return;
            }
            PlatformMatchSummary = "正在启动匹配…";
            var job = await Api.StartPlatformPlaylistMatchAsync(playlist.Provider, playlist.Id, force, 24);
            if (seq != _platformMatchSeq) return;
            _platformMatchToken = job.Token;
            _platformMatchRest = job.Rest;
            _platformMatching = true;
            OnPropertyChanged(nameof(HasMorePlatformMatches));
            await PollPlatformMatchAsync(seq, job.Token);
        }
        catch (ApiUnauthorizedException) { ShowLogin = true; }
        catch (Exception ex)
        {
            if (seq != _platformMatchSeq) return;
            PlatformMatchSummary = $"打开平台歌单失败：{ex.Message}";
            StatusText = PlatformMatchSummary;
            _platformMatching = false;
            OnPropertyChanged(nameof(HasMorePlatformMatches));
        }
    }

    private void ApplyPlatformMatchResult(PlatformMatchResultResponse res)
    {
        if (res.Tracks.Count == 0) return;
        var next = PlatformMatchMerger.Merge(_platformBaseTracks, res.Tracks, Api.ResolveImageUrl);
        PlaylistTracks.Clear();
        foreach (var track in next) PlaylistTracks.Add(track);
        _currentList = next;
    }

    private async Task PollPlatformMatchAsync(int seq, string token)
    {
        while (seq == _platformMatchSeq && token == _platformMatchToken)
        {
            PlatformMatchResultResponse result;
            try
            {
                result = await Api.GetPlatformMatchResultAsync(token);
            }
            catch (ApiUnauthorizedException) { ShowLogin = true; return; }
            catch (Exception ex)
            {
                if (seq != _platformMatchSeq) return;
                PlatformMatchSummary = $"匹配状态读取失败：{ex.Message}";
                _platformMatching = false;
                OnPropertyChanged(nameof(HasMorePlatformMatches));
                return;
            }
            if (seq != _platformMatchSeq || token != _platformMatchToken) return;
            ApplyPlatformMatchResult(result);
            _platformMatchRest = result.Rest;
            if (result.Status == "done")
            {
                _platformMatching = false;
                PlatformMatchSummary = result.Total == 0 ? "这个平台歌单是空的"
                    : result.Rest > 0 ? $"{result.Done}/{result.Total} 首已就绪 · 剩余 {result.Rest} 首可继续匹配"
                    : $"{result.Total} 首 · 无损 {result.Lossless}";
                if (Page == AppPage.Playlist) StatusText = PlatformMatchSummary;
                OnPropertyChanged(nameof(HasMorePlatformMatches));
                return;
            }
            PlatformMatchSummary = $"已匹配 {result.Done}/{result.Total} · 无损 {result.Lossless}";
            _platformMatching = true;
            OnPropertyChanged(nameof(HasMorePlatformMatches));
            await Task.Delay(2000);
        }
    }

    private async Task LoadMorePlatformMatchesAsync()
    {
        if (string.IsNullOrWhiteSpace(_platformMatchToken) || _platformMatchRest <= 0 || _platformMatching) return;
        var seq = _platformMatchSeq;
        var token = _platformMatchToken;
        _platformMatching = true;
        OnPropertyChanged(nameof(HasMorePlatformMatches));
        PlatformMatchSummary = $"正在匹配下一批…（剩余 {_platformMatchRest} 首）";
        try
        {
            var more = await Api.RequestMorePlatformMatchesAsync(token, 24);
            if (seq != _platformMatchSeq || token != _platformMatchToken) return;
            _platformMatchRest = more.Rest;
            PlatformMatchSummary = $"已追加 {more.Queued} 首，正在匹配…";
            await PollPlatformMatchAsync(seq, token);
        }
        catch (ApiUnauthorizedException) { ShowLogin = true; }
        catch (Exception ex)
        {
            if (seq != _platformMatchSeq) return;
            PlatformMatchSummary = $"继续匹配失败：{ex.Message}";
            _platformMatching = false;
            OnPropertyChanged(nameof(HasMorePlatformMatches));
        }
    }

    private async Task RematchPlatformPlaylistAsync()
    {
        if (string.IsNullOrWhiteSpace(_platformPlaylistProvider) || string.IsNullOrWhiteSpace(_platformPlaylistId)) return;
        var info = new PlatformPlaylistInfo
        {
            Provider = _platformPlaylistProvider,
            Id = _platformPlaylistId,
            Name = PlaylistTitle,
            Cover = _platformPlaylistCoverRaw,
        };
        await OpenPlatformPlaylistCoreAsync(info, true);
    }

    private void Navigate(string? page)
    {
        CancelPlatformBind();
        switch (page)
        {
            case "discover": Page = AppPage.Discover; break;
            case "search": Page = AppPage.Search; break;
            case "hires": _ = OpenHiResAsync(); break;
            case "favorites": Page = AppPage.Favorites; break;
            case "history": Page = AppPage.History; LoadHistory(); break;
            case "downloads": Page = AppPage.Downloads; break;
            case "settings": Page = AppPage.Settings; break;
            case "player": Page = AppPage.Player; break;
            case "modes": Page = AppPage.Modes; break;
            case "platform":
                StopPlatformPlaylistContext();
                Page = AppPage.Platform;
                StatusText = "平台歌单";
                _ = EnterPlatformAsync();
                break;
            case "back": Page = AppPage.Discover; break;
        }
    }

    private void Seek(string? value)
    {
        if (long.TryParse(value, out var ms)) _player.SeekTo(ms);
    }

    private void OpenMode(string? name)
    {
        if (string.IsNullOrWhiteSpace(name)) return;
        StatusText = $"「{name}」选歌模式暂未接入，当前继续播放现有推荐";
    }

    private static string FormatTime(long ms)
        => ms <= 0 ? "00:00" : $"{ms / 60000:00}:{ms / 1000 % 60:00}";
}
