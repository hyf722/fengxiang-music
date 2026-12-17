using FengxiangMusic.Pc.Services;

namespace FengxiangMusic.Pc.Tests;

public class LyricParserTests
{
    [Fact]
    public void ParsesAndSortsLrcLines()
    {
        var lines = LyricParser.Parse("[00:02.00]second\n[00:01.50]first\n[ar:someone]\n");
        Assert.Equal(2, lines.Count);
        Assert.Equal(1500, lines[0].Time);
        Assert.Equal("first", lines[0].Text);
        Assert.Equal(2000, lines[1].Time);
    }

    [Fact]
    public void EmptyInput_ReturnsEmpty()
    {
        Assert.Empty(LyricParser.Parse(""));
        Assert.Empty(LyricParser.Parse(null));
    }
}
