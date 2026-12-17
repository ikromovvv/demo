$ErrorActionPreference = 'Stop'
$source = Split-Path -Parent $PSScriptRoot
$temp = [IO.Path]::GetTempPath()
if ($temp.StartsWith('/var/')) { $temp = '/private' + $temp }
$root = Join-Path $temp ('demolens-package-tests-' + [Guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $root | Out-Null

function Assert-PackageTest([bool]$Condition, [string]$Message) {
    if (!$Condition) { throw $Message }
}
function Assert-PackageFailure([scriptblock]$Action, [string]$Pattern) {
    try { & $Action } catch {
        if ($_.Exception.Message -match $Pattern) { return }
        throw
    }
    throw "Expected failure matching $Pattern"
}

function Update-TestInventory([string]$Package) {
    $entries = @{}
    Get-ChildItem -LiteralPath $Package -Recurse -File | ForEach-Object {
        if ($_.Name -ne 'package-inventory.json') {
            $relative = $_.FullName.Substring($Package.Length + 1).Replace('\', '/')
            $entries[$relative] = (Get-FileHash -LiteralPath $_.FullName).Hash
        }
    }
    $entries | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $Package 'package-inventory.json')
}

# Intercept the registry provider in this test process. No real Run key is read or written.
. (Join-Path $source 'package-files.ps1')
$mockRun = @{ DemoLensAgent = $null; OtherApp = 'keep' }
function Get-ItemProperty {
    param($LiteralPath, $Name)
    if ($LiteralPath -ne $script:WindowsRunKey -or $Name -ne 'DemoLensAgent') { throw 'Unexpected registry read' }
    [pscustomobject]@{ DemoLensAgent = $mockRun.DemoLensAgent }
}
function New-ItemProperty {
    param($LiteralPath, $Name, $PropertyType, $Value, [switch]$Force)
    if ($LiteralPath -ne $script:WindowsRunKey -or $Name -ne 'DemoLensAgent') { throw 'Unexpected registry write' }
    $mockRun.DemoLensAgent = $Value
}
function Remove-ItemProperty {
    param($LiteralPath, $Name)
    if ($LiteralPath -ne $script:WindowsRunKey -or $Name -ne 'DemoLensAgent') { throw 'Unexpected registry removal' }
    $mockRun.DemoLensAgent = $null
}
function Test-Path {
    param($LiteralPath)
    if ($LiteralPath -eq $script:WindowsRunKey) { return $true }
    if ([IO.Path]::GetFileName($LiteralPath) -eq 'DemoLens Agent.lnk') { return $false }
    Microsoft.PowerShell.Management\Test-Path -LiteralPath $LiteralPath
}

try {
    $pkg = Join-Path $root 'extracted'
    $runtime = Join-Path $pkg '_internal'
    $null = New-Item -ItemType Directory -Path $runtime -Force
    foreach ($name in @('install.ps1', 'uninstall.ps1', 'package-files.ps1')) {
        Copy-Item -LiteralPath (Join-Path $source $name) -Destination $pkg
    }
    foreach ($name in @('DemoLensAgent.exe', 'DemoLensAgentBg.exe', 'README.md', '_internal/old.dll', '_internal/python312.dll', '_internal/base_library.zip')) {
        Set-Content -LiteralPath (Join-Path $pkg $name) -Value 'v1'
    }
    Update-TestInventory $pkg
    $install = Join-Path $pkg 'install.ps1'
    $uninstall = Join-Path $pkg 'uninstall.ps1'
    $target = Join-Path $root 'agent[1]'
    $sibling = Join-Path $root 'agent[1]-backup'
    $null = New-Item -ItemType Directory -Path $target, $sibling
    $sentinel = Join-Path $target 'personal.txt'
    $other = Join-Path $sibling 'DemoLensAgent.exe'
    Set-Content -LiteralPath $sentinel -Value 'keep'
    Set-Content -LiteralPath $other -Value 'other install'

    Assert-PackageFailure { & $uninstall } 'No package manifest'
    Assert-PackageFailure { & $uninstall -InstallDir $target } 'No package manifest'
    Assert-PackageFailure { & $uninstall -InstallDir ([IO.Path]::GetPathRoot($root)) } 'filesystem root'
    & $install -InstallDir $target -ApiUrl 'https://example.test/api/v1' -NoAutostart -NoShortcut
    Assert-PackageTest (Test-Path -LiteralPath (Join-Path $target 'DemoLensAgent.exe')) 'Agent missing'
    Assert-PackageTest (Test-Path -LiteralPath (Join-Path $target 'package-files.ps1')) 'Support script missing'
    $settings = Join-Path $target '.env'
    Set-Content -LiteralPath $settings -Value 'MY_SETTINGS=preserve'

    $missingRuntime = Join-Path $pkg '_internal/python312.dll'
    [IO.File]::Delete($missingRuntime)
    Assert-PackageFailure { & $install -InstallDir $target -NoAutostart -NoShortcut } 'Package file missing: _internal/python312.dll'
    Assert-PackageTest (Test-Path -LiteralPath (Join-Path $target '_internal/old.dll')) 'Incomplete upgrade removed the original runtime'
    Set-Content -LiteralPath $missingRuntime -Value 'v1'

    $workerStartup = '"{0}" "--worker"' -f (Join-Path $target 'DemoLensAgentBg.exe')
    $mockRun.DemoLensAgent = $workerStartup
    Set-AgentStartup $target
    Assert-PackageTest ($mockRun.DemoLensAgent -eq $workerStartup) 'Upgrade changed worker startup'
    Remove-AgentStartup $sibling
    Assert-PackageTest ($mockRun.DemoLensAgent -eq $workerStartup) 'Sibling removed startup'
    Remove-AgentStartup $target
    Assert-PackageTest (!$mockRun.DemoLensAgent -and $mockRun.OtherApp -eq 'keep') 'Startup cleanup affected another entry'

    $old = Join-Path $pkg '_internal/old.dll'
    [IO.File]::Delete($old)
    Set-Content -LiteralPath (Join-Path $pkg '_internal/new.dll') -Value 'v2'
    Set-Content -LiteralPath (Join-Path $pkg 'DemoLensAgent.exe') -Value 'v2'
    Update-TestInventory $pkg
    $collision = Join-Path $target '_internal/new.dll'
    Set-Content -LiteralPath $collision -Value 'local'
    Assert-PackageFailure { & $install -InstallDir $target -NoAutostart -NoShortcut } 'untracked or changed'
    Assert-PackageTest ((Get-Content -LiteralPath (Join-Path $target 'DemoLensAgent.exe')) -eq 'v1') 'Failed upgrade replaced the original'
    Assert-PackageTest ((Get-Content -LiteralPath $collision) -eq 'local') 'Collision was overwritten'
    [IO.File]::Delete($collision)
    $moduleDir = Join-Path $runtime 'extension'
    $null = New-Item -ItemType Directory -Path $moduleDir
    Set-Content -LiteralPath (Join-Path $moduleDir 'nested.dll') -Value 'v2'
    Update-TestInventory $pkg
    $blocker = Join-Path $target '_internal/extension'
    Set-Content -LiteralPath $blocker -Value 'unrelated file'
    Assert-PackageFailure { & $install -InstallDir $target -NoAutostart -NoShortcut } 'CreateDirectory'
    Assert-PackageTest ((Get-Content -LiteralPath (Join-Path $target 'DemoLensAgent.exe')) -eq 'v1') 'Rollback failed to restore executable'
    Assert-PackageTest (Test-Path -LiteralPath (Join-Path $target '_internal/old.dll')) 'Rollback failed to restore obsolete file'
    [IO.File]::Delete($blocker)
    & $install -InstallDir $target -NoAutostart -NoShortcut
    Assert-PackageTest ((Get-Content -LiteralPath (Join-Path $target 'DemoLensAgent.exe')) -eq 'v2') 'Upgrade missing'
    Assert-PackageTest (!(Test-Path -LiteralPath (Join-Path $target '_internal/old.dll'))) 'Obsolete runtime file remains'

    $ownedManifest = Join-Path $target '.demolens-package.json'
    $savedManifest = Get-Content -LiteralPath $ownedManifest -Raw
    $forged = $savedManifest | ConvertFrom-Json
    $forged.files | Add-Member -Name '_internal/../../agent[1]-backup/DemoLensAgent.exe' -Value ('a' * 64) -MemberType NoteProperty
    $forged | ConvertTo-Json | Set-Content -LiteralPath $ownedManifest
    Assert-PackageFailure { & $uninstall -InstallDir $target } 'Invalid package path'
    Set-Content -LiteralPath $ownedManifest -Value $savedManifest

    $second = Join-Path $root 'second-install'
    & $install -InstallDir $second -NoAutostart -NoShortcut
    $link = Join-Path $root 'linked'
    $linkType = if ([Environment]::OSVersion.Platform -eq 'Win32NT') { 'Junction' } else { 'SymbolicLink' }
    # Windows PowerShell 5.1 interprets junction targets as wildcard paths.
    $null = New-Item -ItemType $linkType -Path $link -Target $second
    Assert-PackageFailure { & $uninstall -InstallDir $link } 'link or junction'
    Assert-PackageFailure { & $install -InstallDir (Join-Path $link 'child') -NoAutostart -NoShortcut } 'link or junction'
    [IO.Directory]::Delete($link)

    $modified = Join-Path $target 'README.md'
    Set-Content -LiteralPath $modified -Value 'my personal notes'
    $installedUninstaller = Join-Path $target 'uninstall.ps1'
    & $installedUninstaller
    Assert-PackageTest (Test-Path -LiteralPath (Join-Path $second 'DemoLensAgent.exe')) 'Removing first installation removed second one'
    Assert-PackageTest (!(Test-Path -LiteralPath (Join-Path $target 'DemoLensAgent.exe'))) 'Agent still installed'
    Assert-PackageTest (!(Test-Path -LiteralPath $ownedManifest)) 'Manifest still present'
    Assert-PackageTest ((Get-Content -LiteralPath $modified) -eq 'my personal notes') 'User-modified file was removed'
    Assert-PackageTest ((Get-Content -LiteralPath $settings) -eq 'MY_SETTINGS=preserve') 'Settings were lost'
    Assert-PackageTest ((Get-Content -LiteralPath $sentinel) -eq 'keep') 'Unrelated file was lost'
    Assert-PackageTest ((Get-Content -LiteralPath $other) -eq 'other install') 'Sibling installation was affected'
    Write-Host 'Windows package lifecycle tests passed.'
} finally {
    [IO.Directory]::Delete($root, $true)
}
