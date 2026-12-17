namespace FengxiangMusic.Pc.Models;

public sealed class DownloadItem
{
    public string Name { get; set; } = "";
    public string Title { get; set; } = "";
    public string Artists { get; set; } = "";
    public string LocalPath { get; set; } = "";
    public string SizeText { get; set; } = "";
    public long Size { get; set; }
    public string Cover { get; set; } = "";
}
