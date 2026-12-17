# Builds the Windows package of the DemoLens render agent: dist\DemoLensAgent-<version>-win64.zip (+ .sha256).
# Needs Python 3.12 on PATH. Uses its own virtual environment (packaging\.build-venv) so nothing else is touched.
#   powershell -ExecutionPolicy Bypass -File packaging\build.ps1
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
$venv = Join-Path $PSScriptRoot ".build-venv"
if (-not (Test-Path "$venv\Scripts\python.exe")) {
    python -m venv $venv
    if ($LASTEXITCODE) { throw "Could not create the build environment." }
}
& "$venv\Scripts\python.exe" -m pip install --quiet --upgrade pip pyinstaller
if ($LASTEXITCODE) { throw "Could not install PyInstaller." }
& "$venv\Scripts\python.exe" -m pip install --quiet -r requirements.txt
if ($LASTEXITCODE) { throw "Could not install agent dependencies." }
$versionOutput = & "$venv\Scripts\python.exe" agent.py --version
if ($LASTEXITCODE -or !$versionOutput) { throw "Could not read the agent version." }
$version = $versionOutput.Trim()
$work = Join-Path $PSScriptRoot "build"; $dist = Join-Path $PSScriptRoot "dist"
Remove-Item -Recurse -Force $work, $dist -ErrorAction SilentlyContinue
# Console build (linking code, --status, --preflight) and a windowless twin for auto-start at sign-in.
& "$venv\Scripts\pyinstaller.exe" --noconfirm --onedir --name DemoLensAgent --workpath $work --distpath $dist --specpath $work agent.py
if ($LASTEXITCODE) { throw "PyInstaller failed." }
& "$venv\Scripts\pyinstaller.exe" --noconfirm --onedir --noconsole --name DemoLensAgentBg --workpath $work --distpath $dist --specpath $work agent.py
if ($LASTEXITCODE) { throw "PyInstaller failed." }
$pkg = Join-Path $dist "DemoLensAgent"
Copy-Item (Join-Path $dist "DemoLensAgentBg\DemoLensAgentBg.exe") $pkg   # same modules, same _internal folder
Copy-Item (Join-Path $PSScriptRoot "install.ps1"), (Join-Path $PSScriptRoot "uninstall.ps1"), (Join-Path $PSScriptRoot "package-files.ps1") $pkg
Copy-Item (Join-Path $root "README.md") (Join-Path $pkg "README.md")
$inventory = @{}
$pkgRoot = [IO.Path]::GetFullPath($pkg)
Get-ChildItem -LiteralPath $pkgRoot -Recurse -File | ForEach-Object {
    $relative = $_.FullName.Substring($pkgRoot.Length + 1).Replace('\', '/')
    $inventory[$relative] = (Get-FileHash -LiteralPath $_.FullName -Algorithm SHA256).Hash
}
$inventory | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $pkgRoot 'package-inventory.json') -Encoding UTF8
$zip = Join-Path $dist "DemoLensAgent-$version-win64.zip"
Compress-Archive -Path "$pkg\*" -DestinationPath $zip
$hash = (Get-FileHash $zip -Algorithm SHA256).Hash.ToLower()
"$hash  $(Split-Path -Leaf $zip)" | Set-Content -Encoding ascii "$zip.sha256"
Write-Host "built $zip`nsha256 $hash"
