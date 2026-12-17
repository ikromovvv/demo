# Installs the DemoLens agent for the current Windows user.
param(
    [string]$ApiUrl = '',
    [string]$InstallDir = (Join-Path $env:LOCALAPPDATA 'Programs\DemoLensAgent'),
    [switch]$NoAutostart,
    [switch]$NoShortcut
)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'package-files.ps1')

$source = Get-PackageRoot $PSScriptRoot
$root = Get-PackageRoot $InstallDir
$separator = [IO.Path]::DirectorySeparatorChar
if ($source -eq $root -or $root.StartsWith("$source$separator", [StringComparison]::OrdinalIgnoreCase) -or
    $source.StartsWith("$root$separator", [StringComparison]::OrdinalIgnoreCase)) {
    throw 'Install from a separate extracted package directory.'
}
if ($ApiUrl -and ($ApiUrl -match '\s' -or $ApiUrl -notmatch '^https?://[^/]+')) {
    throw 'Supply an HTTP or HTTPS API URL.'
}

Use-PackageLock $root {
    Assert-AgentStopped $root
    $owned = Get-OwnedPackageFiles $root
    $files = Get-SourcePackageFiles $source
    foreach ($name in @($files.Keys) + @($owned.Keys)) {
        $file = Get-PackageFile $root $name
        if ([IO.Directory]::Exists($file) -or
            ([IO.File]::Exists($file) -and (!$owned.ContainsKey($name) -or (Get-FileChecksum $file) -ne $owned[$name]))) {
            throw "Installation would overwrite or remove an untracked or changed file: $name. Choose a new directory."
        }
    }
    if (!$NoShortcut) {
        $menu = Get-AgentShortcut $root
        if ($menu.Shortcut -and !$menu.Owned) {
            throw 'The Start menu shortcut points to another installation. Use -NoShortcut to leave it in place.'
        }
    }
    if (!$NoAutostart) {
        $startup = Get-AgentStartup $root
        if ($startup.Current -and !$startup.Owned) {
            throw 'Sign-in startup points to another installation. Use -NoAutostart to leave it in place.'
        }
    }
    $settings = Join-Path $root '.env'
    Assert-NoPackageLink $settings
    $manifest = Join-Path $root $script:OwnershipFile
    if ([IO.Directory]::Exists($manifest)) { throw 'A directory occupies the package manifest path.' }
    if ($ApiUrl -and [IO.Directory]::Exists($settings)) { throw 'A directory occupies the settings path.' }

    New-Item -ItemType Directory -Path $root -Force | Out-Null
    $stage = Join-Path $root ('.demolens-install-' + [Guid]::NewGuid().ToString('N'))
    New-Item -ItemType Directory -Path $stage | Out-Null
    $journal = New-Object 'System.Collections.Generic.Stack[object]'
    $keepStage = $false

    function Move-PreviousPackageFile([string]$Path) {
        if (![IO.File]::Exists($Path)) { return }
        $backup = Join-Path $stage ([Guid]::NewGuid().ToString('N'))
        [IO.File]::Move($Path, $backup)
        $journal.Push(@{ Path = $Path; Backup = $backup })
    }
    function Write-PackageReplacement([string]$Path, [string]$Staged) {
        Move-PreviousPackageFile $Path
        [IO.File]::Move($Staged, $Path)
        $journal.Push(@{ Path = $Path; Backup = $null })
    }

    try {
        $staged = @{}
        foreach ($name in $files.Keys) {
            $copy = Join-Path $stage ([Guid]::NewGuid().ToString('N'))
            [IO.File]::Copy((Get-PackageFile $source $name), $copy)
            if ((Get-FileChecksum $copy) -ne $files[$name]) { throw "Package changed during installation: $name" }
            $staged[$name] = $copy
        }
        foreach ($name in @($files.Keys) + @($owned.Keys)) {
            $file = Get-PackageFile $root $name
            if ([IO.File]::Exists($file) -and (!$owned.ContainsKey($name) -or (Get-FileChecksum $file) -ne $owned[$name])) {
                throw "Package destination changed during installation: $name"
            }
        }
        foreach ($name in $owned.Keys) {
            if (!$files.ContainsKey($name)) { Move-PreviousPackageFile (Get-PackageFile $root $name) }
        }
        foreach ($name in $files.Keys) {
            $file = Get-PackageFile $root $name
            [IO.Directory]::CreateDirectory([IO.Path]::GetDirectoryName($file)) | Out-Null
            Write-PackageReplacement $file $staged[$name]
        }
        if ($ApiUrl -and ![IO.File]::Exists($settings)) {
            $initial = Join-Path $stage 'initial-settings'
            [IO.File]::WriteAllText($initial, "API_URL=$ApiUrl" + [Environment]::NewLine)
            [IO.File]::Move($initial, $settings)
            $journal.Push(@{ Path = $settings; Backup = $null })
        }
        $record = Join-Path $stage 'manifest'
        @{version = 1; root = $root; files = $files} | ConvertTo-Json -Depth 4 |
            Set-Content -LiteralPath $record -Encoding UTF8
        Write-PackageReplacement $manifest $record
    } catch {
        while ($journal.Count) {
            $entry = $journal.Pop()
            try {
                Assert-NoPackageLink $entry.Path
                if ($entry.Backup) { [IO.File]::Move($entry.Backup, $entry.Path) }
                else { [IO.File]::Delete($entry.Path) }
            } catch {
                $keepStage = $true
                Write-Warning "Could not roll back a package file. Recovery files are in $stage."
            }
        }
        throw
    } finally {
        if (!$keepStage) { [IO.Directory]::Delete($stage, $true) }
    }

    if (!$NoShortcut) {
        $menu = Get-AgentShortcut $root
        if ($menu.Shortcut -and !$menu.Owned) {
            throw 'The shortcut changed during installation. The agent files are installed.'
        }
        $shortcut = (New-Object -ComObject WScript.Shell).CreateShortcut($menu.Menu)
        $shortcut.TargetPath = $menu.Exe
        $shortcut.WorkingDirectory = $root
        $shortcut.Description = 'DemoLens render agent'
        $shortcut.Save()
    }
    if (!$NoAutostart) { Set-AgentStartup $root }
    Write-Host "Installed to $root. Run DemoLensAgent.exe and enter its code in Settings."
}
