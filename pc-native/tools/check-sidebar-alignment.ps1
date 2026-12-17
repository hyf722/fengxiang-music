# UI 布局冒烟检查：确认侧栏各列表项文字的左边界一致。
# 需要客户端已登录并运行。用法：pwsh -File .\check-sidebar-alignment.ps1
$ErrorActionPreference = "Stop"
Add-Type -AssemblyName UIAutomationClient
Add-Type -AssemblyName UIAutomationTypes

$proc = Get-Process "FengxiangMusic.Pc" -ErrorAction Stop | Select-Object -First 1
$root = [System.Windows.Automation.AutomationElement]::RootElement
$cond = New-Object System.Windows.Automation.PropertyCondition(
    [System.Windows.Automation.AutomationElement]::ProcessIdProperty, [int]$proc.Id)
$window = $root.FindFirst([System.Windows.Automation.TreeScope]::Children, $cond)
if (-not $window) { throw "未找到蜂享音乐窗口" }

$names = @("推荐", "听歌模式", "我喜欢的音乐", "历史播放", "下载中心", "设置", "退出登录")
$lefts = @()
foreach ($name in $names) {
    $nameCond = New-Object System.Windows.Automation.PropertyCondition(
        [System.Windows.Automation.AutomationElement]::NameProperty, $name)
    $typeCond = New-Object System.Windows.Automation.PropertyCondition(
        [System.Windows.Automation.AutomationElement]::ControlTypeProperty,
        [System.Windows.Automation.ControlType]::Text)
    $element = $window.FindFirst(
        [System.Windows.Automation.TreeScope]::Descendants,
        (New-Object System.Windows.Automation.AndCondition($nameCond, $typeCond)))
    if (-not $element) { throw "未找到侧栏项：$name" }
    $lefts += [double]$element.Current.BoundingRectangle.Left
    "{0,-8} left={1}" -f $name, $element.Current.BoundingRectangle.Left
}

$min = ($lefts | Measure-Object -Minimum).Minimum
$max = ($lefts | Measure-Object -Maximum).Maximum
if (($max - $min) -gt 1) {
    throw "侧栏文字未对齐：左边界范围 $min .. $max px"
}
Write-Host "PASS：7 个侧栏项文字左边界一致（$min px）"
