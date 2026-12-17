using System.Windows;
using System.Windows.Input;
using System.Windows.Media;
using FengxiangMusic.Pc.ViewModels;

namespace FengxiangMusic.Pc.Windows;

public partial class MiniPlayerWindow : Window
{
    private readonly MainViewModel _vm;

    public MiniPlayerWindow(MainViewModel vm)
    {
        InitializeComponent();
        _vm = vm;
        DataContext = vm;
        Loaded += (_, _) =>
        {
            var area = SystemParameters.WorkArea;
            var dpi = VisualTreeHelper.GetDpi(this);
            Left = area.Right / dpi.DpiScaleX - Width - 16;
            Top = area.Bottom / dpi.DpiScaleY - 160;
        };
    }

    private void Window_MouseLeftButtonDown(object sender, MouseButtonEventArgs e)
    {
        if (e.ClickCount == 2)
        {
            _vm.NavigateCommand.Execute("player");
            OwnerWindowShow?.Invoke();
            return;
        }
        if (e.LeftButton == MouseButtonState.Pressed) DragMove();
    }

    public Action? OwnerWindowShow { get; set; }

    private void Expand_Click(object sender, RoutedEventArgs e) => OwnerWindowShow?.Invoke();

    private void Close_Click(object sender, RoutedEventArgs e) => Hide();
}
