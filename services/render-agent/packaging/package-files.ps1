$script:OwnershipFile = '.demolens-package.json'
$script:RecoveryDirectory = '.demolens-install-recovery'
$script:AgentFiles = @('DemoLensAgent.exe', 'DemoLensAgentBg.exe')
$script:PackageFiles = $script:AgentFiles + @('README.md', 'install.ps1', 'uninstall.ps1', 'package-files.ps1')
$script:WindowsRunKey = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Run'

function Assert-NoPackageLink([string]$Path) {
    while ($Path) {
        $item = Get-Item -LiteralPath $Path -Force -ErrorAction SilentlyContinue
        if ($item -and ($item.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
            throw "Package path uses a link or junction: $Path"
        }
        $parent = [IO.Path]::GetDirectoryName($Path)
        if ($parent -eq $Path) { break }
        $Path = $parent
    }
}

function Get-PackageRoot([string]$Path) {
    if ([Environment]::OSVersion.Platform -eq 'Win32NT' -and $Path -match '^(\\\\|//)') {
        throw 'Choose a local installation directory.'
    }
    $full = [IO.Path]::GetFullPath($Path)
    if ($full.TrimEnd('\', '/') -eq [IO.Path]::GetPathRoot($full).TrimEnd('\', '/')) {
        throw 'A filesystem root cannot be an installation directory.'
    }
    $full = $full.TrimEnd('\', '/')
    Assert-NoPackageLink $full
    if ([IO.File]::Exists($full)) { throw 'The installation path is a file.' }
    return $full
}

function Get-PackageFile([string]$Root, [string]$Relative) {
    # Use portable separators in the manifest and forbid traversal, streams and Windows aliases.
    if ($Relative -notin $script:PackageFiles -and $Relative -notmatch '^_internal/.+') {
        throw "Unexpected package file: $Relative"
    }
    foreach ($part in $Relative.Split('/')) {
        if ($part -match '(^\.|[. ]$|[<>:"\\|?*\x00-\x1f~]|^(CON|NUL|PRN|AUX|COM[0-9\u00b9\u00b2\u00b3]|LPT[0-9\u00b9\u00b2\u00b3])(\.|$))' -or !$part) {
            throw "Invalid package path: $Relative"
        }
    }
    $path = Join-Path $Root ($Relative.Replace('/', [IO.Path]::DirectorySeparatorChar))
    Assert-NoPackageLink $path
    return $path
}

function Get-OwnedPackageFiles([string]$Root) {
    $manifest = Join-Path $Root $script:OwnershipFile
    Assert-NoPackageLink $manifest
    if (![IO.File]::Exists($manifest)) { return @{} }
    return Read-PackageManifest $Root $manifest
}

function Read-PackageManifest([string]$Root, [string]$Manifest) {
    $record = Get-Content -LiteralPath $Manifest -Raw -Encoding UTF8 | ConvertFrom-Json
    if ($record.version -ne 1 -or $record.root -cne $Root -or !$record.files) {
        throw 'The package manifest does not match this installation.'
    }
    $owned = @{}
    foreach ($entry in $record.files.PSObject.Properties) {
        $null = Get-PackageFile $Root $entry.Name
        if ($entry.Value -isnot [string] -or $entry.Value -notmatch '^[0-9a-fA-F]{64}$') {
            throw 'Invalid package checksum in the manifest.'
        }
        $owned.Add($entry.Name, $entry.Value)
    }
    if (!$owned.ContainsKey('DemoLensAgent.exe')) { throw 'Incomplete package manifest.' }
    return $owned
}

function Get-SourcePackageFiles([string]$Root) {
    $inventory = Join-Path $Root 'package-inventory.json'
    Assert-NoPackageLink $inventory
    if (![IO.File]::Exists($inventory)) { throw 'Package inventory missing. Extract the entire package ZIP.' }
    $entries = Get-Content -LiteralPath $inventory -Raw -Encoding UTF8 | ConvertFrom-Json
    $files = @{}
    foreach ($entry in $entries.PSObject.Properties) {
        $file = Get-PackageFile $Root $entry.Name
        if ($entry.Value -isnot [string] -or $entry.Value -notmatch '^[0-9a-fA-F]{64}$') {
            throw 'Invalid package inventory checksum.'
        }
        if (![IO.File]::Exists($file)) { throw "Package file missing: $($entry.Name)" }
        $files.Add($entry.Name, $entry.Value)
    }
    foreach ($name in $script:PackageFiles + @('_internal/python312.dll', '_internal/base_library.zip')) {
        if (!$files.ContainsKey($name)) { throw "Package inventory missing required file: $name" }
    }
    return $files
}

function Get-FileChecksum([string]$Path) {
    return (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash
}

function Get-PackageState([string]$Path) {
    Assert-NoPackageLink $Path
    if ([IO.Directory]::Exists($Path)) { throw "A directory occupies a package file path: $Path" }
    if ([IO.File]::Exists($Path)) { return Get-FileChecksum $Path }
    return $null
}

function Get-InstallEntries([string]$Root, [string]$Stage) {
    $record = Get-Content -LiteralPath (Join-Path $Stage 'journal.json') -Raw -Encoding UTF8 | ConvertFrom-Json
    if ($record.version -ne 1 -or $record.root -cne $Root -or $record.present -isnot [array] -or
        $record.next -isnot [string] -or $record.next -notmatch '^[0-9a-fA-F]{64}$' -or
        ($null -ne $record.previous -and
            ($record.previous -isnot [string] -or $record.previous -notmatch '^[0-9a-fA-F]{64}$'))) {
        throw 'Invalid package recovery journal.'
    }
    $previous = Join-Path $Stage 'previous.json'
    $next = Join-Path $Stage 'next.json'
    if ((Get-PackageState $previous) -ne $record.previous -or (Get-PackageState $next) -ne $record.next) {
        throw 'Package recovery manifest copies changed.'
    }
    $old = if ($record.previous) { Read-PackageManifest $Root $previous } else { @{} }
    $new = Read-PackageManifest $Root $next
    $present = @{}
    foreach ($name in $record.present) {
        if ($name -isnot [string] -or !$old.ContainsKey($name) -or $present.ContainsKey($name)) {
            throw 'Invalid previous file in the package recovery journal.'
        }
        $present.Add($name, $true)
    }
    $names = @{}
    foreach ($name in @($old.Keys) + @($new.Keys)) { $names[$name] = $true }
    $paths = @($names.Keys) + @($script:OwnershipFile)
    foreach ($name in $paths) {
        $file = if ($name -eq $script:OwnershipFile) { Join-Path $Root $name } else { Get-PackageFile $Root $name }
        $before = if ($name -eq $script:OwnershipFile) { $record.previous } elseif ($present.ContainsKey($name)) { $old[$name] }
        $after = if ($name -eq $script:OwnershipFile) { $record.next } else { $new[$name] }
        # Key staging names by invariant path to work across shells and locales.
        $sha = [Security.Cryptography.SHA256]::Create()
        try { $key = [BitConverter]::ToString($sha.ComputeHash([Text.Encoding]::UTF8.GetBytes($name.ToUpperInvariant()))).Replace('-', '') }
        finally { $sha.Dispose() }
        [pscustomobject]@{
            Name = $name; File = $file; Before = $before; After = $after
            Backup = Join-Path $Stage "backup-$key"
            Incoming = Join-Path $Stage "incoming-$key"
        }
    }
}

function Close-PackageStage([string]$Stage) {
    # Rename first so interrupted cleanup cannot turn a completed operation into rollback.
    $retired = $Stage + '.finished-' + [Guid]::NewGuid().ToString('N')
    [IO.Directory]::Move($Stage, $retired)
    try { [IO.Directory]::Delete($retired, $true) }
    catch { Write-Warning "Package files are consistent. Temporary files remain in $retired." }
}

function Repair-PackageInstallation([string]$Root) {
    $stage = Join-Path $Root $script:RecoveryDirectory
    Assert-NoPackageLink $stage
    if (![IO.Directory]::Exists($stage)) {
        if ([IO.File]::Exists($stage)) { throw 'A file occupies the package recovery directory path.' }
        return
    }

    # Validate the whole transaction before modifying any destination or recovery file.
    $children = @(Get-ChildItem -LiteralPath $stage -Force)
    foreach ($child in $children) {
        if ($child.PSIsContainer -or ($child.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
            throw 'Unexpected directory or link in package recovery files.'
        }
    }
    $entries = @(Get-InstallEntries $Root $stage)
    $known = @('journal.json', 'previous.json', 'next.json')
    foreach ($entry in $entries) {
        $known += [IO.Path]::GetFileName($entry.Backup), [IO.Path]::GetFileName($entry.Incoming)
        $current = Get-PackageState $entry.File
        $backup = Get-PackageState $entry.Backup
        $incoming = Get-PackageState $entry.Incoming
        if (($backup -and $backup -ne $entry.Before) -or ($incoming -and $incoming -ne $entry.After) -or
            ($current -and $current -ne $entry.Before -and $current -ne $entry.After) -or
            ($entry.Before -and $current -ne $entry.Before -and !$backup) -or
            ($incoming -and $current -and $current -ne $entry.Before)) {
            throw "Package recovery files changed. Preserve $stage and check $($entry.File)."
        }
    }
    if ($children | Where-Object { $_.Name -notin $known }) { throw 'Unexpected file in package recovery directory.' }
    foreach ($entry in $entries) {
        $current = Get-PackageState $entry.File
        if ($current -eq $entry.Before) { continue }
        if ($current -and $current -ne $entry.After) { throw "Package destination changed during recovery: $($entry.File)" }
        if ($entry.Before) {
            if ((Get-PackageState $entry.Backup) -ne $entry.Before) { throw "Package backup changed: $($entry.Backup)" }
            if ($current) { [IO.File]::Delete($entry.File) }
            [IO.File]::Move($entry.Backup, $entry.File)
        } elseif ($current) {
            [IO.File]::Delete($entry.File)
        }
    }
    Close-PackageStage $stage
}

function Assert-AgentStopped([string]$Root) {
    $paths = $script:AgentFiles | ForEach-Object { Join-Path $Root $_ }
    $running = Get-Process -Name DemoLensAgent, DemoLensAgentBg -ErrorAction SilentlyContinue |
        Where-Object { $_.Path -and $_.Path -in $paths }
    if ($running) { throw 'Close the agent from this installation before trying again.' }
}

function Use-PackageLock([string]$Root, [scriptblock]$Action) {
    $sha = [Security.Cryptography.SHA256]::Create()
    try { $digest = $sha.ComputeHash([Text.Encoding]::UTF8.GetBytes($Root.ToUpperInvariant())) }
    finally { $sha.Dispose() }
    $mutex = New-Object Threading.Mutex($false, ("DemoLensPackage-" + [BitConverter]::ToString($digest)))
    $locked = $false
    try {
        try { $locked = $mutex.WaitOne(0) }
        catch [Threading.AbandonedMutexException] { $locked = $true }
        if (!$locked) { throw 'Another package operation is running for this installation.' }
        & $Action
    } finally {
        if ($locked) { $mutex.ReleaseMutex() }
        $mutex.Dispose()
    }
}

function Get-AgentStartup([string]$Root) {
    $exe = Join-Path $Root 'DemoLensAgent.exe'
    $bg = Join-Path $Root 'DemoLensAgentBg.exe'
    $command = '"{0}"' -f $bg
    $commands = @(('"{0}"' -f $exe), $command)
    $commands += @($commands | ForEach-Object { $_ + ' "--worker"' })
    $current = Get-ItemProperty -LiteralPath $script:WindowsRunKey -Name DemoLensAgent -ErrorAction SilentlyContinue
    $owned = $current.DemoLensAgent -in $commands
    if ($owned -and $current.DemoLensAgent.EndsWith(' "--worker"')) {
        $command += ' "--worker"'
    }
    [pscustomobject]@{ Current = $current.DemoLensAgent; Owned = $owned; Command = $command }
}

function Set-AgentStartup([string]$Root) {
    $startup = Get-AgentStartup $Root
    if ($startup.Current -and !$startup.Owned) {
        throw 'Sign-in startup points to another installation. Use -NoAutostart to leave it in place.'
    }
    if (!(Test-Path -LiteralPath $script:WindowsRunKey)) {
        New-Item -Path $script:WindowsRunKey | Out-Null
    }
    New-ItemProperty -LiteralPath $script:WindowsRunKey -Name DemoLensAgent -PropertyType String -Value $startup.Command -Force | Out-Null
}

function Remove-AgentStartup([string]$Root) {
    if ((Get-AgentStartup $Root).Owned) {
        Remove-ItemProperty -LiteralPath $script:WindowsRunKey -Name DemoLensAgent
    }
}

function Get-AgentShortcut([string]$Root) {
    $exe = Join-Path $Root 'DemoLensAgent.exe'
    $menu = Join-Path ([Environment]::GetFolderPath('Programs')) 'DemoLens Agent.lnk'
    Assert-NoPackageLink $menu
    $shortcut = $null
    if (Test-Path -LiteralPath $menu) {
        $shortcut = (New-Object -ComObject WScript.Shell).CreateShortcut($menu)
    }
    [pscustomobject]@{
        Exe = $exe; Menu = $menu; Shortcut = $shortcut
        Owned = $shortcut -and $shortcut.TargetPath -eq $exe -and !$shortcut.Arguments
    }
}
