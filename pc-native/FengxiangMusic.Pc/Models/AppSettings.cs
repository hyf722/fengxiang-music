namespace FengxiangMusic.Pc.Models;

public sealed class AppSettings
{
    public bool CloseToTray { get; set; } = true;
    public bool MiniPlayerTopmost { get; set; } = true;
    public double LyricFontSize { get; set; } = 24;
    public string LyricColor { get; set; } = "#00CB64";
    public bool DesktopLyricsLocked { get; set; } = true;
    public string AudioQuality { get; set; } = "smart";
    public double MainLeft { get; set; } = double.NaN;
    public double MainTop { get; set; } = double.NaN;
    public double MainWidth { get; set; } = 1280;
    public double MainHeight { get; set; } = 800;
}
