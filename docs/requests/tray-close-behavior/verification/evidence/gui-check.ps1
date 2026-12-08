# VoiceSmith 关闭行为 / 托盘 实机检查脚本
# 用法：
#   .\gui-check.ps1 launch     启动应用并等待主窗口
#   .\gui-check.ps1 probe      打印当前窗口 / 进程 / 日志
#   .\gui-check.ps1 close      向主窗口发送 WM_CLOSE
#   .\gui-check.ps1 dblclick   向托盘消息窗口模拟双击（Shell 通知消息 6002 + WM_LBUTTONDBLCLK）
#   .\gui-check.ps1 kill       结束 VoiceSmith 进程
#   .\gui-check.ps1 quit-test  写入 quit 设置后重启，再发送 WM_CLOSE，观察进程是否退出

param(
    [Parameter(Mandatory = $true)]
    [ValidateSet('launch', 'probe', 'close', 'dblclick', 'kill', 'quit-test')]
    [string]$Action,
    [string]$Exe = 'C:\Users\yangjianlin\AppData\Local\Temp\dsh-pSZTmR\voicesmith-target\debug\voice-smith.exe'
)

$ErrorActionPreference = 'Stop'
$logDir = Join-Path $PSScriptRoot 'gui-logs'
$cfgDir = Join-Path $env:APPDATA 'com.voicesmith.desktop'
$cfgFile = Join-Path $cfgDir 'settings.json'
$pidFile = Join-Path $logDir 'app.pid'
New-Item -ItemType Directory -Force -Path $logDir | Out-Null

Add-Type @"
using System;
using System.Text;
using System.Collections.Generic;
using System.Runtime.InteropServices;
public static class W {
    public delegate bool EnumProc(IntPtr h, IntPtr l);
    [DllImport("user32.dll")] public static extern bool EnumWindows(EnumProc cb, IntPtr l);
    [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr h, out uint pid);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] public static extern int GetClassName(IntPtr h, StringBuilder sb, int n);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] public static extern int GetWindowText(IntPtr h, StringBuilder sb, int n);
    [DllImport("user32.dll")] public static extern bool IsWindowVisible(IntPtr h);
    [DllImport("user32.dll")] public static extern bool PostMessage(IntPtr h, uint msg, IntPtr w, IntPtr l);
    public static List<IntPtr> ByPid(uint pid) {
        var list = new List<IntPtr>();
        EnumWindows((h, l) => { uint p; GetWindowThreadProcessId(h, out p); if (p == pid) { list.Add(h); } return true; }, IntPtr.Zero);
        return list;
    }
    public static string Cls(IntPtr h) { var sb = new StringBuilder(256); GetClassName(h, sb, 256); return sb.ToString(); }
    public static string Txt(IntPtr h) { var sb = new StringBuilder(512); GetWindowText(h, sb, 512); return sb.ToString(); }
}
"@ -ErrorAction SilentlyContinue

function Get-AppProcess {
    if (Test-Path $pidFile) {
        $recorded = 0
        [int]::TryParse((Get-Content $pidFile -ErrorAction SilentlyContinue), [ref]$recorded) | Out-Null
        if ($recorded -gt 0) {
            $byId = Get-Process -Id $recorded -ErrorAction SilentlyContinue
            if ($byId) { return $byId }
        }
    }
    Get-Process -Name 'voice-smith' -ErrorAction SilentlyContinue | Select-Object -First 1
}

function Get-WindowTable([int]$ProcessId) {
    [W]::ByPid([uint32]$ProcessId) | ForEach-Object {
        [pscustomobject]@{
            Handle  = ('0x{0:X}' -f $_.ToInt64())
            Class   = [W]::Cls($_)
            Title   = [W]::Txt($_)
            Visible = [W]::IsWindowVisible($_)
            Raw     = $_
        }
    }
}

function Get-MainWindow([int]$ProcessId) {
    Get-WindowTable $ProcessId |
        Where-Object { $_.Visible -and $_.Title -ne '' -and $_.Class -ne 'tray_icon_app' } |
        Select-Object -First 1
}

function Get-TrayWindow([int]$ProcessId) {
    Get-WindowTable $ProcessId | Where-Object { $_.Class -eq 'tray_icon_app' } | Select-Object -First 1
}

function Show-State([string]$Label) {
    $p = Get-AppProcess
    Write-Host "── $Label ──"
    if (-not $p) { Write-Host 'PROCESS: not running'; return }
    $main = Get-MainWindow $p.Id
    $tray = Get-TrayWindow $p.Id
    Write-Host ("PROCESS: pid={0} responding={1}" -f $p.Id, $p.Responding)
    if ($main) {
        Write-Host ("MAIN WINDOW: {0} visible={1} title='{2}'" -f $main.Handle, $main.Visible, $main.Title)
    } else {
        Write-Host 'MAIN WINDOW: not found (hidden or not created)'
    }
    if ($tray) { Write-Host ("TRAY WINDOW: {0} exists" -f $tray.Handle) } else { Write-Host 'TRAY WINDOW: missing' }
    Write-Host ("SETTINGS FILE: {0}" -f (Test-Path $cfgFile))
    $err = Join-Path $logDir 'app.err.log'
    if (Test-Path $err) {
        $tail = Get-Content $err -Tail 8
        if ($tail) { Write-Host 'STDERR tail:'; $tail | ForEach-Object { Write-Host "  $_" } }
    }
}

function Start-App {
    # 单实例前提：先清掉历史实例，避免 Get-Process 打到旧进程造成串台
    Get-Process -Name 'voice-smith' -ErrorAction SilentlyContinue | ForEach-Object {
        Write-Host ("KILL PREVIOUS pid={0}" -f $_.Id)
        Stop-Process -Id $_.Id -Force -ErrorAction SilentlyContinue
    }
    Start-Sleep -Milliseconds 600
    Remove-Item $pidFile -ErrorAction SilentlyContinue
    $out = Join-Path $logDir 'app.out.log'
    $err = Join-Path $logDir 'app.err.log'
    Remove-Item $out, $err -ErrorAction SilentlyContinue
    $proc = Start-Process -FilePath $Exe -PassThru -RedirectStandardOutput $out -RedirectStandardError $err
    Set-Content -LiteralPath $pidFile -Value $proc.Id
    Write-Host ("STARTED pid={0}" -f $proc.Id)
    for ($i = 0; $i -lt 40; $i++) {
        Start-Sleep -Milliseconds 500
        $p = Get-AppProcess
        if (-not $p) { Write-Host 'PROCESS EXITED during startup'; return }
        if (Get-MainWindow $p.Id) { Write-Host ("MAIN WINDOW READY after {0:N1}s" -f (($i + 1) * 0.5)); return }
    }
    Write-Host 'MAIN WINDOW TIMEOUT'
}

switch ($Action) {
    'launch' {
        Start-App
        Show-State 'after launch'
    }
    'probe' {
        Show-State 'probe'
    }
    'close' {
        $p = Get-AppProcess
        if (-not $p) { Write-Host 'PROCESS: not running'; break }
        $main = Get-MainWindow $p.Id
        if (-not $main) { Write-Host 'MAIN WINDOW: not found'; break }
        $ok = [W]::PostMessage($main.Raw, 0x0010, [IntPtr]::Zero, [IntPtr]::Zero)
        Write-Host ("POST WM_CLOSE -> {0} (ok={1})" -f $main.Handle, $ok)
        Start-Sleep -Milliseconds 1500
        Show-State 'after WM_CLOSE'
    }
    'dblclick' {
        $p = Get-AppProcess
        if (-not $p) { Write-Host 'PROCESS: not running'; break }
        $tray = Get-TrayWindow $p.Id
        if (-not $tray) { Write-Host 'TRAY WINDOW: missing'; break }
        $ok = [W]::PostMessage($tray.Raw, 6002, [IntPtr]1, [IntPtr]0x0203)
        Write-Host ("POST TrayIcon msg 6002/WM_LBUTTONDBLCLK -> {0} (ok={1})" -f $tray.Handle, $ok)
        Start-Sleep -Milliseconds 1500
        Show-State 'after simulated tray double click'
    }
    'kill' {
        Get-AppProcess | ForEach-Object { Stop-Process -Id $_.Id -Force; Write-Host ("KILLED pid={0}" -f $_.Id) }
    }
    'quit-test' {
        Get-AppProcess | ForEach-Object { Stop-Process -Id $_.Id -Force }
        Start-Sleep -Milliseconds 800
        New-Item -ItemType Directory -Force -Path $cfgDir | Out-Null
        $noBom = New-Object System.Text.UTF8Encoding($false)
        [System.IO.File]::WriteAllText($cfgFile, '{ "close_behavior": "quit" }', $noBom)
        Write-Host ("WROTE (no BOM): {0}" -f $cfgFile)
        Start-App
        Show-State 'after relaunch with quit setting'
        $p = Get-AppProcess
        if (-not $p) { break }
        $main = Get-MainWindow $p.Id
        if (-not $main) { Write-Host 'MAIN WINDOW: not found'; break }
        $ok = [W]::PostMessage($main.Raw, 0x0010, [IntPtr]::Zero, [IntPtr]::Zero)
        Write-Host ("POST WM_CLOSE -> {0} (ok={1})" -f $main.Handle, $ok)
        for ($i = 0; $i -lt 20; $i++) {
            Start-Sleep -Milliseconds 300
            if (-not (Get-AppProcess)) { Write-Host ("PROCESS EXITED after {0:N1}s" -f (($i + 1) * 0.3)); break }
        }
        if (Get-AppProcess) { Write-Host 'PROCESS STILL RUNNING (quit branch did not exit)' }
        Show-State 'after quit-branch close'
    }
}
