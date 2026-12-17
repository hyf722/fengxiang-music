using System.Runtime.InteropServices;
using System.Windows;
using System.Windows.Input;
using System.Windows.Interop;

namespace FengxiangMusic.Pc.Windows;

public partial class DesktopLyricsWindow : Window
{
    private const int GwlExStyle = -20;
    private const int WsExTransparent = 0x20;
    private const int WsExToolWindow = 0x80;
    private const int WsExNoActivate = 0x08000000;

    [DllImport("user32.dll")] private static extern int GetWindowLong(IntPtr h, int index);
    [DllImport("user32.dll")] private static extern int SetWindowLong(IntPtr h, int index, int value);

    public bool ClickThrough { get; private set; } = true;

    public DesktopLyricsWindow()
    {
        InitializeComponent();
        SourceInitialized += (_, _) => ApplyClickThrough(true);
    }

    public void ApplyClickThrough(bool on)
    {
        ClickThrough = on;
        var handle = new WindowInteropHelper(this).Handle;
        if (handle == IntPtr.Zero) return;
        var ex = GetWindowLong(handle, GwlExStyle);
        ex |= WsExToolWindow;
        if (on) ex |= WsExTransparent | WsExNoActivate;
        else ex &= ~(WsExTransparent | WsExNoActivate);
        SetWindowLong(handle, GwlExStyle, ex);
    }

    private void Window_MouseLeftButtonDown(object sender, MouseButtonEventArgs e)
    {
        if (ClickThrough) return;
        if (e.LeftButton == MouseButtonState.Pressed) DragMove();
    }
}
