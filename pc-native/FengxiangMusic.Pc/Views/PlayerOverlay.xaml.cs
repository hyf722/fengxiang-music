using System.Windows;
using System.Windows.Controls;
using System.Windows.Controls.Primitives;
using System.Windows.Data;
using System.Windows.Input;
using FengxiangMusic.Pc.ViewModels;

namespace FengxiangMusic.Pc.Views;

public partial class PlayerOverlay : System.Windows.Controls.UserControl
{
    public PlayerOverlay()
    {
        InitializeComponent();
    }

    private void TitleBar_MouseLeftButtonDown(object sender, MouseButtonEventArgs e)
    {
        var window = Window.GetWindow(this);
        if (window is null) return;
        if (e.ClickCount == 2)
        {
            window.WindowState = window.WindowState == WindowState.Maximized ? WindowState.Normal : WindowState.Maximized;
            return;
        }
        if (e.LeftButton == MouseButtonState.Pressed) window.DragMove();
    }

    private void Minimize_Click(object sender, RoutedEventArgs e)
    {
        if (Window.GetWindow(this) is { } window) window.WindowState = WindowState.Minimized;
    }

    private void Maximize_Click(object sender, RoutedEventArgs e)
    {
        if (Window.GetWindow(this) is { } window)
            window.WindowState = window.WindowState == WindowState.Maximized ? WindowState.Normal : WindowState.Maximized;
    }

    private void Close_Click(object sender, RoutedEventArgs e) => Window.GetWindow(this)?.Close();

    private void Lyrics_Click(object sender, RoutedEventArgs e) => (Window.GetWindow(this) as MainWindow)?.ToggleLyrics();

    private void Mini_Click(object sender, RoutedEventArgs e) => (Window.GetWindow(this) as MainWindow)?.ToggleMini();

    private async void OverlaySearch_KeyDown(object sender, System.Windows.Input.KeyEventArgs e)
    {
        if (e.Key != Key.Enter) return;
        if (DataContext is MainViewModel vm) await vm.SearchCommand.ExecuteAsync(null);
        e.Handled = true;
    }

    private void SeekLight_PreviewMouseLeftButtonDown(object sender, MouseButtonEventArgs e)
    {
        if (sender is not Slider slider) return;
        var current = slider.Value;
        BindingOperations.ClearBinding(slider, RangeBase.ValueProperty);
        slider.Value = current;
    }

    private void SeekLight_PreviewMouseLeftButtonUp(object sender, MouseButtonEventArgs e)
    {
        if (sender is not Slider slider || DataContext is not MainViewModel vm) return;
        var target = Math.Clamp(slider.Value, slider.Minimum, slider.Maximum);
        vm.SeekCommand.Execute(((long)target).ToString());
        slider.SetBinding(RangeBase.ValueProperty,
            new System.Windows.Data.Binding(nameof(MainViewModel.Position)) { Source = vm, Mode = BindingMode.OneWay });
    }
}
