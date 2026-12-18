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
    Repair-PackageInstallation $root
    $manifest = Join-Path $root $script:OwnershipFile
    $manifestHash = Get-PackageState $manifest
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
    if ($ApiUrl -and [IO.Directory]::Exists($settings)) { throw 'A directory occupies the settings path.' }

    New-Item -ItemType Directory -Path $root -Force | Out-Null
    $stage = Join-Path $root $script:RecoveryDirectory
    $prepare = Join-Path $root ('.demolens-install-' + [Guid]::NewGuid().ToString('N'))
    [IO.Directory]::CreateDirectory($prepare) | Out-Null
    try {
        $previous = Join-Path $prepare 'previous.json'
        $next = Join-Path $prepare 'next.json'
        if ($manifestHash) {
            [IO.File]::Copy($manifest, $previous)
            if ((Get-FileChecksum $previous) -ne $manifestHash) { throw 'Package manifest changed during installation.' }
        }
        @{version = 1; root = $root; files = $files} | ConvertTo-Json -Depth 4 |
            Set-Content -LiteralPath $next -Encoding UTF8
        $present = @(
            foreach ($name in $owned.Keys) {
                $current = Get-PackageState (Get-PackageFile $root $name)
                if ($current -and $current -ne $owned[$name]) { throw "Package destination changed during installation: $name" }
                if ($current) { $name }
            }
        )
        @{
            version = 1; root = $root; present = $present; previous = $manifestHash; next = (Get-FileChecksum $next)
        } | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath (Join-Path $prepare 'journal.json') -Encoding UTF8

        $entries = @(Get-InstallEntries $root $prepare)
        foreach ($entry in $entries) {
            if ((Get-PackageState $entry.File) -ne $entry.Before) { throw "Package destination changed: $($entry.File)" }
            if ($entry.After) {
                # Fail on blocked parents before publishing a transaction.
                [IO.Directory]::CreateDirectory([IO.Path]::GetDirectoryName($entry.File)) | Out-Null
                $name = $entry.Name
                $payload = if ($name -eq $script:OwnershipFile) { $next } else { Get-PackageFile $source $name }
                [IO.File]::Copy($payload, $entry.Incoming)
                if ((Get-FileChecksum $entry.Incoming) -ne $entry.After) { throw "Package changed during installation: $name" }
            }
        }
        [IO.Directory]::Move($prepare, $stage)
    } finally {
        if ([IO.Directory]::Exists($prepare)) { [IO.Directory]::Delete($prepare, $true) }
    }

    try {
        foreach ($entry in (Get-InstallEntries $root $stage)) {
            if ((Get-PackageState $entry.File) -ne $entry.Before) { throw "Package destination changed: $($entry.File)" }
            if ($entry.Before -eq $entry.After) { continue }
            if ($entry.Before) { [IO.File]::Move($entry.File, $entry.Backup) }
            if ($entry.After) { [IO.File]::Move($entry.Incoming, $entry.File) }
        }
        Close-PackageStage $stage
    } catch {
        try { Repair-PackageInstallation $root }
        catch { Write-Warning "Could not roll back package files. Recovery files are in $stage. $($_.Exception.Message)" }
        throw
    }

    if ($ApiUrl -and ![IO.File]::Exists($settings)) {
        Assert-NoPackageLink $settings
        $initial = Join-Path $root ('.demolens-settings-' + [Guid]::NewGuid().ToString('N'))
        try {
            [IO.File]::WriteAllText($initial, "API_URL=$ApiUrl" + [Environment]::NewLine)
            [IO.File]::Move($initial, $settings)
        } finally {
            if ([IO.File]::Exists($initial)) { [IO.File]::Delete($initial) }
        }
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
