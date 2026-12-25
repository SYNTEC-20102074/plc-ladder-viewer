param(
    [switch]$Remove
)

$ErrorActionPreference = "Stop"
$key = "HKCU:\Software\TortoiseGit\DiffTools"
$valueName = ".lad"

if (-not (Test-Path $key)) {
    throw "TortoiseGit DiffTools registry key not found. Install/run TortoiseGit once, then rerun this script."
}

if ($Remove) {
    $existing = Get-ItemProperty -Path $key -Name $valueName -ErrorAction SilentlyContinue
    if ($existing) {
        Remove-ItemProperty -Path $key -Name $valueName
        Write-Host "Removed TortoiseGit .lad diff tool."
    } else {
        Write-Host "No TortoiseGit .lad diff tool is registered."
    }
    exit 0
}

$wrapper = Join-Path $PSScriptRoot "lad-diff.cmd"
$vbs = Join-Path $PSScriptRoot "lad-diff-gui.vbs"
$appDll = Join-Path $PSScriptRoot "bin\LadDiffGui\SyntecLadDiffGui.dll"
foreach ($required in @($vbs, $appDll)) {
    if (-not (Test-Path -LiteralPath $required)) {
        throw "Required desktop viewer file not found: $required"
    }
}
$wscript = Join-Path $env:WINDIR "System32\wscript.exe"
if (-not (Test-Path -LiteralPath $wscript)) {
    $wscript = "wscript.exe"
}

$previous = (Get-ItemProperty -Path $key -Name $valueName -ErrorAction SilentlyContinue).$valueName
$command = '"' + $wscript + '" //nologo "' + $vbs + '" "%base" "%mine"'
Set-ItemProperty -Path $key -Name $valueName -Value $command

Write-Host "Configured TortoiseGit diff viewer for .lad files (desktop window)."
if ($previous) { Write-Host "Previous value: $previous" }
Write-Host "Command: $command"
Write-Host ""
Write-Host "Usage:"
Write-Host "  - In the TortoiseGit commit dialog, double-click a modified .lad file."
Write-Host "  - Or right-click a .lad file -> TortoiseGit -> Diff."
Write-Host "  To remove this per-user setting: .\install-tortoisegit.ps1 -Remove"
