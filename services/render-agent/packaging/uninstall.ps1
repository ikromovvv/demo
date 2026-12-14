# Removes the DemoLens agent for the current user: auto-start entry, Start menu shortcut and the program folder.
# Your linked-device token (in the work folder) and rendered clips are NOT touched; delete <work dir> yourself if you want them gone,
# and remove the device under Settings -> Desktop agents on the website to cut the link on the server side.
param([string]$InstallDir = (Join-Path $env:LOCALAPPDATA "Programs\DemoLensAgent"))
$ErrorActionPreference = "Stop"
$exe = Join-Path $InstallDir "DemoLensAgent.exe"
if (Test-Path $exe) { & $exe --uninstall-autostart }
Get-Process DemoLensAgent, DemoLensAgentBg -ErrorAction SilentlyContinue | Where-Object { $_.Path -like "$InstallDir*" } | Stop-Process -Force
Remove-Item -Force (Join-Path ([Environment]::GetFolderPath("Programs")) "DemoLens Agent.lnk") -ErrorAction SilentlyContinue
Remove-Item -Recurse -Force $InstallDir -ErrorAction SilentlyContinue
Write-Host "Removed."
