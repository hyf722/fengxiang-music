using System.Windows;
using System.Windows.Controls;
using System.Windows.Data;
using System.Windows.Input;
using System.Windows.Media;
using System.Runtime.InteropServices;
using System.Windows.Interop;
using FengxiangMusic.Pc.ViewModels;
using FengxiangMusic.Pc.Services;
using FengxiangMusic.Pc.Windows;

namespace FengxiangMusic.Pc;

public partial class MainWindow : Window
{
    private readonly MainViewModel _vm;
    private bool _reallyExit;
    private System.Windows.Forms.NotifyIcon? _tray;
    private System.Drawing.Icon? _trayIcon;
    private MiniPlayerWindow? _mini;
    private DesktopLyricsWindow? _lyrics;
    private HwndSource? _hotkeySource;
    private IntPtr _hwnd;

    private const int WmHotkey = 0x0312;
    private const uint ModAlt = 0x0001;
    private const uint ModControl = 0x0002;
    private const uint ModNoRepeat = 0x4000;
    private const uint VkSpace = 0x20;
    private const uint VkLeft = 0x25;
    private const uint VkUp = 0x26;
    private const uint VkRight = 0x27;
    private const uint VkDown = 0x28;

    [DllImport("user32.dll")] private static extern bool RegisterHotKey(IntPtr hWnd, int id, uint fsModifiers, uint vk);
    [DllImport("user32.dll")] private static extern bool UnregisterHotKey(IntPtr hWnd, int id);
    [DllImport("user32.dll")] private static extern uint GetDpiForWindow(IntPtr hWnd);
    [DllImport("user32.dll")] private static extern int GetSystemMetrics(int nIndex);

    public MainWindow()
    {
        InitializeComponent();
        _vm = new MainViewModel();
        DataContext = _vm;
        _vm.PropertyChanged += (_, e) =>
        {
            // 退出登录或会话过期后，不把上一次的密码留在 PasswordBox 中。
            if (e.PropertyName == nameof(MainViewModel.ShowLogin) && _vm.ShowLogin)
                LoginPasswordBox.Password = "";
            if ((e.PropertyName == nameof(MainViewModel.HeroPlaylist) || e.PropertyName == nameof(MainViewModel.IsDiscover)) && _vm.IsDiscover)
                Dispatcher.BeginInvoke(() => DiscoverScrollViewer.ScrollToTop());
        };
        Loaded += MainWindow_Loaded;
        Closing += MainWindow_Closing;
        SourceInitialized += MainWindow_SourceInitialized;
        Closed += MainWindow_Closed;
    }

    private async void MainWindow_Loaded(object sender, RoutedEventArgs e)
    {
        _vm.ApplyWindowSettings(this);
        FitToScreen();
        _ = Dispatcher.BeginInvoke(new Action(FitToScreen), System.Windows.Threading.DispatcherPriority.ApplicationIdle);
        await _vm.InitializeCommand.ExecuteAsync(null);
    }

    private void FitToScreen()
    {
        var handle = new WindowInteropHelper(this).Handle;
        var dpi = handle == IntPtr.Zero ? 96 : GetDpiForWindow(handle);
        if (dpi == 0) dpi = 96;
        var scaleX = dpi / 96.0;
        var scaleY = scaleX;
        var area = SystemParameters.WorkArea;
        var maxWidth = area.Width / scaleX;
        var maxHeight = area.Height / scaleY;
        MaxWidth = maxWidth;
        MaxHeight = maxHeight;
        if (Width > maxWidth) Width = maxWidth;
        if (Height > maxHeight) Height = maxHeight;
        var left = area.Left / scaleX;
        var top = area.Top / scaleY;
        if (Left < left || Left + Width > left + maxWidth) Left = left + (maxWidth - Width) / 2;
        if (Top < top || Top + Height > top + maxHeight) Top = top + (maxHeight - Height) / 2;
    }

    private void MainWindow_Closing(object? sender, System.ComponentModel.CancelEventArgs e)
    {
        _vm.SaveWindowSettings(this);
        if (!_reallyExit && _vm.CloseToTray)
        {
            e.Cancel = true;
            Hide();
            return;
        }
        _mini?.Close();
        _lyrics?.Close();
        _tray?.Dispose();
        _tray = null;
        _trayIcon?.Dispose();
        _trayIcon = null;
    }

    private void TitleBar_MouseLeftButtonDown(object sender, MouseButtonEventArgs e)
    {
        if (e.ClickCount == 2)
        {
            ToggleMaximize();
            return;
        }
        if (e.LeftButton == MouseButtonState.Pressed) DragMove();
    }

    private void Minimize_Click(object sender, RoutedEventArgs e) => WindowState = WindowState.Minimized;

    private void Maximize_Click(object sender, RoutedEventArgs e) => ToggleMaximize();

    private void ToggleMaximize()
    {
        WindowState = WindowState == WindowState.Maximized ? WindowState.Normal : WindowState.Maximized;
    }

    private void Close_Click(object sender, RoutedEventArgs e) => Close();

    private void MainWindow_SourceInitialized(object? sender, EventArgs e)
    {
        _hwnd = new WindowInteropHelper(this).Handle;
        _hotkeySource = HwndSource.FromHwnd(_hwnd);
        _hotkeySource?.AddHook(WndProc);
        DpiChanged += (_, _) => Dispatcher.BeginInvoke(new Action(FitToScreen), System.Windows.Threading.DispatcherPriority.ApplicationIdle);
        var mods = ModControl | ModAlt | ModNoRepeat;
        RegisterHotKey(_hwnd, 1, mods, VkSpace);
        RegisterHotKey(_hwnd, 2, mods, VkLeft);
        RegisterHotKey(_hwnd, 3, mods, VkRight);
        RegisterHotKey(_hwnd, 4, mods, VkUp);
        RegisterHotKey(_hwnd, 5, mods, VkDown);
        CreateTray();
    }

    private IntPtr WndProc(IntPtr hwnd, int msg, IntPtr wParam, IntPtr lParam, ref bool handled)
    {
        if (msg != WmHotkey) return IntPtr.Zero;
        switch (wParam.ToInt32())
        {
            case 1: _vm.ToggleCommand.Execute(null); break;
            case 2: _vm.PreviousCommand.Execute(null); break;
            case 3: _vm.NextCommand.Execute(null); break;
            case 4: _vm.Volume = Math.Min(100, _vm.Volume + 5); break;
            case 5: _vm.Volume = Math.Max(0, _vm.Volume - 5); break;
        }
        handled = true;
        return IntPtr.Zero;
    }

    private void CreateTray()
    {
        if (_tray is not null) return;
        var menu = new System.Windows.Forms.ContextMenuStrip();
        menu.Items.Add("显示主窗口", null, (_, _) => Ui(ShowFromTray));
        menu.Items.Add("播放 / 暂停", null, (_, _) => Ui(() => _vm.ToggleCommand.Execute(null)));
        menu.Items.Add("上一首", null, (_, _) => Ui(() => _vm.PreviousCommand.Execute(null)));
        menu.Items.Add("下一首", null, (_, _) => Ui(() => _vm.NextCommand.Execute(null)));
        menu.Items.Add(new System.Windows.Forms.ToolStripSeparator());
        menu.Items.Add("迷你播放器", null, (_, _) => Ui(ToggleMini));
        menu.Items.Add("桌面歌词", null, (_, _) => Ui(ToggleLyrics));
        menu.Items.Add("桌面歌词鼠标穿透", null, (_, _) =>
        {
            Ui(() =>
            {
                if (_lyrics is null) ToggleLyrics();
                _lyrics?.ApplyClickThrough(!_lyrics.ClickThrough);
            });
        });
        menu.Items.Add(new System.Windows.Forms.ToolStripSeparator());
        menu.Items.Add("退出蜂享音乐", null, (_, _) => Ui(ExitApp));
        _trayIcon = System.Drawing.Icon.ExtractAssociatedIcon(Environment.ProcessPath!);
        _tray = new System.Windows.Forms.NotifyIcon
        {
            Icon = _trayIcon ?? System.Drawing.SystemIcons.Application,
            Text = "蜂享音乐",
            Visible = true,
            ContextMenuStrip = menu,
        };
        _tray.DoubleClick += (_, _) => Ui(ShowFromTray);
    }

    private void Ui(Action action)
    {
        if (Dispatcher.CheckAccess()) action();
        else Dispatcher.BeginInvoke(action);
    }

    private void ShowFromTray()
    {
        if (!IsVisible) Show();
        if (WindowState == WindowState.Minimized) WindowState = WindowState.Normal;
        Activate();
    }

    internal void ToggleMini()
    {
        if (_mini is null)
        {
            _mini = new MiniPlayerWindow(_vm) { OwnerWindowShow = ShowFromTray };
            _mini.Closed += (_, _) => _mini = null;
            _mini.Show();
        }
        else if (_mini.IsVisible) _mini.Hide();
        else _mini.Show();
    }

    internal void ToggleLyrics()
    {
        if (_lyrics is null)
        {
            _lyrics = new DesktopLyricsWindow { DataContext = _vm };
            _lyrics.Closed += (_, _) => _lyrics = null;
            _lyrics.Show();
        }
        else if (_lyrics.IsVisible) _lyrics.Hide();
        else _lyrics.Show();
    }

    private void ExitApp()
    {
        _reallyExit = true;
        _mini?.Close();
        _lyrics?.Close();
        Close();
    }

    private void Mini_Click(object sender, RoutedEventArgs e) => ToggleMini();

    private void Lyrics_Click(object sender, RoutedEventArgs e) => ToggleLyrics();

    private void MainWindow_Closed(object? sender, EventArgs e)
    {
        if (_hwnd != IntPtr.Zero)
        {
            for (var i = 1; i <= 5; i++) UnregisterHotKey(_hwnd, i);
        }
        _hotkeySource?.RemoveHook(WndProc);
        _tray?.Dispose();
        _tray = null;
        _trayIcon?.Dispose();
        _trayIcon = null;
        _mini?.Close();
        _lyrics?.Close();
    }

    private void LoginPasswordBox_PasswordChanged(object sender, RoutedEventArgs e)
    {
        if (DataContext is MainViewModel vm) vm.LoginPassword = LoginPasswordBox.Password;
    }

    private async void SearchBox_KeyDown(object sender, System.Windows.Input.KeyEventArgs e)
    {
        if (e.Key != Key.Enter) return;
        await _vm.SearchCommand.ExecuteAsync(null);
        e.Handled = true;
    }

    private void SeekSlider_PreviewMouseLeftButtonDown(object sender, MouseButtonEventArgs e)
    {
        if (sender is not Slider slider) return;
        // 拖动期间暂时解除 OneWay 位置绑定，避免定时刷新把滑块拉回原位。
        var current = slider.Value;
        BindingOperations.ClearBinding(slider, System.Windows.Controls.Primitives.RangeBase.ValueProperty);
        slider.Value = current;
    }

    private void SeekSlider_PreviewMouseLeftButtonUp(object sender, MouseButtonEventArgs e)
    {
        if (sender is not Slider slider) return;
        var target = Math.Clamp(slider.Value, slider.Minimum, slider.Maximum);
        _vm.SeekCommand.Execute(((long)target).ToString());
        slider.SetBinding(System.Windows.Controls.Primitives.RangeBase.ValueProperty,
            new System.Windows.Data.Binding(nameof(MainViewModel.Position)) { Source = _vm, Mode = BindingMode.OneWay });
    }
}
