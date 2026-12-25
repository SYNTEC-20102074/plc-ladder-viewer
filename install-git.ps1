param(
    [string]$PlctoolRoot = "",
    [ValidateSet("", "CHT", "CHS")][string]$Lang = "",
    [string]$Repo = "",
    [switch]$Global,
    [switch]$SetDefault
)

$ErrorActionPreference = "Stop"
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$vbs = Join-Path $here "lad-diff-gui.vbs"
$configPath = Join-Path $here "ladview.config.json"
$helper = Join-Path $here "bin\LadToXml\LadToXml.dll"
$appDll = Join-Path $here "bin\LadDiffGui\SyntecLadDiffGui.dll"

if (-not (Test-Path -LiteralPath $vbs)) {
    throw "lad-diff-gui.vbs not found next to this script: $vbs"
}
if (-not (Test-Path -LiteralPath $appDll)) {
    throw "Desktop viewer not found: $appDll"
}
if (-not (Test-Path -LiteralPath $helper)) {
    throw "LadToXml helper not found: $helper. Build with: dotnet publish src\LadToXml\LadToXml.csproj -c Release -o bin\LadToXml"
}
$git = Get-Command git -ErrorAction SilentlyContinue
if (-not $git) {
    throw "git was not found on PATH."
}

# Work out whether we are configuring one repository or the global Git config.
if ($Repo) {
    $repoPath = (Resolve-Path -LiteralPath $Repo).Path
    $local = $true
} elseif ($Global) {
    $local = $false
    $repoPath = ""
} else {
    $top = (& git rev-parse --show-toplevel 2>$null)
    if ($LASTEXITCODE -ne 0 -or -not $top) {
        throw "Not inside a Git repository. Pass -Repo <path> to configure one repository, or -Global to configure the user's Git config."
    }
    $repoPath = ($top | Select-Object -First 1).Trim()
    $local = $true
}

function Invoke-GitConfig {
    param([string]$Key, [string]$Value)
    if ($local) {
        & git -C $repoPath config --local $Key $Value
    } else {
        & git config --global $Key $Value
    }
    if ($LASTEXITCODE -ne 0) { throw "git config failed for $Key" }
}

# Read/update the per-installation tool config.
$config = @{}
if (Test-Path -LiteralPath $configPath) {
    try {
        $raw = Get-Content -LiteralPath $configPath -Raw -Encoding UTF8
        if ($raw.Trim()) {
            $obj = $raw | ConvertFrom-Json
            foreach ($prop in $obj.PSObject.Properties) {
                $config[$prop.Name] = $prop.Value
            }
        }
    } catch {
        $config = @{}
    }
}

if ($PlctoolRoot) {
    $resolved = (Resolve-Path -LiteralPath $PlctoolRoot).Path
    if (-not (Test-Path -LiteralPath (Join-Path $resolved "bin\PLC_Switch.dll"))) {
        throw "PLC_Switch.dll not found under $resolved\bin. Point -PlctoolRoot at the plctool-2.0.0 directory."
    }
    $config["plctool_root"] = $resolved
}
if (-not $config["plctool_root"]) {
    # Let the Python side try PATH / %USERPROFILE%\.usertools / neighbours.
    $python = Get-Command python -ErrorAction SilentlyContinue
    if ($python) {
        $detected = & $python.Source -c "import sys; sys.path.insert(0, sys.argv[1]); from ladview.convert import find_plctool_root; print(find_plctool_root() or '')" $here
        if ($detected) {
            $config["plctool_root"] = ($detected | Select-Object -First 1).Trim()
        }
    }
}
if ($Lang) { $config["lang"] = $Lang }
if (-not $config["lang"]) { $config["lang"] = "CHT" }
$config | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath $configPath -Encoding UTF8

if (-not $config["plctool_root"]) {
    Write-Warning "plctool_root is not set. Re-run with -PlctoolRoot <plctool-2.0.0 directory>."
}

# Git stores the command in sh syntax; forward slashes are safest on Windows.
$vbsGit = $vbs.Replace("\", "/")
$wscript = Join-Path $env:WINDIR "System32\wscript.exe"
if (-not (Test-Path -LiteralPath $wscript)) { $wscript = "wscript.exe" }
$wscriptGit = $wscript.Replace("\", "/")
$cmd = '"' + $wscriptGit + '" //nologo "' + $vbsGit + '" "$LOCAL" "$REMOTE"'

if ($SetDefault) {
    Invoke-GitConfig "diff.tool" "ladview"
    Invoke-GitConfig "diff.guitool" "ladview"
}
Invoke-GitConfig "difftool.ladview.cmd" $cmd
Invoke-GitConfig "difftool.prompt" "false"

$scope = if ($local) { "repository $repoPath" } else { "global Git config" }
Write-Host "Configured ladview for $scope."
Write-Host "  plctool_root: $($config['plctool_root'])"
Write-Host "  lang:         $($config['lang'])"
Write-Host ""
Write-Host "Usage:"
Write-Host "  git difftool --tool=ladview -- path\to\file.lad"
Write-Host "  git difftool --tool=ladview --cached -- path\to\file.lad"
Write-Host "  git difftool --tool=ladview HEAD~1 -- path\to\file.lad"
Write-Host "  (or add -SetDefault to make ladview the default difftool)"
