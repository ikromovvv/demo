# Removes unchanged package files from a DemoLens installation with a valid manifest.
param([string]$InstallDir = $PSScriptRoot)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'package-files.ps1')

$root = Get-PackageRoot $InstallDir
Use-PackageLock $root {
    Assert-AgentStopped $root
    Repair-PackageInstallation $root
    $owned = Get-OwnedPackageFiles $root
    if (!$owned.Count) {
        throw 'No package manifest found. Automatic removal is unavailable for this folder.'
    }
    if ([Environment]::OSVersion.Platform -eq 'Win32NT') {
        $menu = Get-AgentShortcut $root
        Remove-AgentStartup $root
        if ($menu.Owned) { Remove-Item -LiteralPath $menu.Menu }
    }

    $directories = @{}
    foreach ($name in $owned.Keys) {
        $file = Get-PackageFile $root $name
        if ([IO.File]::Exists($file)) {
            if ((Get-FileChecksum $file) -ne $owned[$name]) {
                Write-Warning "Kept modified file: $name"
                continue
            }
            [IO.File]::Delete($file)
        } elseif ([IO.Directory]::Exists($file)) {
            Write-Warning "Kept directory at former package-file path: $name"
            continue
        }
        $parent = [IO.Path]::GetDirectoryName($file)
        while ($parent -ne $root) {
            $directories[$parent] = $true
            $parent = [IO.Path]::GetDirectoryName($parent)
        }
    }
    foreach ($directory in $directories.Keys | Sort-Object Length -Descending) {
        Assert-NoPackageLink $directory
        if ([IO.Directory]::Exists($directory) -and ![IO.Directory]::EnumerateFileSystemEntries($directory).GetEnumerator().MoveNext()) {
            [IO.Directory]::Delete($directory, $false)
        }
    }
    [IO.File]::Delete((Join-Path $root $script:OwnershipFile))
    Write-Host "Removed DemoLens package files from $root."
}
