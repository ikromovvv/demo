# Installs the DemoLens agent for the current Windows user. No administrator rights, nothing outside your own profile.
#   powershell -ExecutionPolicy Bypass -File install.ps1 [-ApiUrl https://api.example.com/api/v1] [-NoAutostart] [-InstallDir <dir>]
param(
  [string]$ApiUrl = "",
  [string]$InstallDir = (Join-Path $env:LOCALAPPDATA "Programs\DemoLensAgent"),
  [switch]$NoAutostart,
  [switch]$NoShortcut
)
$ErrorActionPreference = "Stop"
$src = $PSScriptRoot
if (-not (Test-Path (Join-Path $src "DemoLensAgent.exe"))) { throw "Run this script from the unzipped DemoLensAgent folder." }
New-Item -ItemType Directory -Force $InstallDir | Out-Null
$env_file = Join-Path $InstallDir ".env"
$keep = if (Test-Path $env_file) { Get-Content -Raw $env_file } else { $null }   # an upgrade keeps your settings
Copy-Item -Recurse -Force (Join-Path $src "*") $InstallDir
if ($keep) { Set-Content -Path $env_file -Value $keep -NoNewline }
elseif ($ApiUrl) { Set-Content -Path $env_file -Value "API_URL=$ApiUrl`r`nAGENT_NAME=$env:COMPUTERNAME`r`n" }
$exe = Join-Path $InstallDir "DemoLensAgent.exe"
if (-not $NoShortcut) {
  $menu = Join-Path ([Environment]::GetFolderPath("Programs")) "DemoLens Agent.lnk"
  $sh = (New-Object -ComObject WScript.Shell).CreateShortcut($menu)
  $sh.TargetPath = $exe; $sh.WorkingDirectory = $InstallDir; $sh.Description = "DemoLens render agent"; $sh.Save()
}
if (-not $NoAutostart) { & $exe --install-autostart }
Write-Host "Installed to $InstallDir (version $(& $exe --version))."
Write-Host "Next: run '$exe' once. It shows a code; enter it in the website under Settings -> Desktop agents."
