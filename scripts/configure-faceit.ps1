param([switch]$EnableAutomaticDownloads)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Security
$path = Join-Path $PSScriptRoot '..\out\native\faceit.dpapi'
if ($EnableAutomaticDownloads) { $path = Join-Path $PSScriptRoot '..\out\native\downloads.dpapi' }
[void][IO.Directory]::CreateDirectory([IO.Path]::GetDirectoryName($path))
$form = New-Object Windows.Forms.Form
$form.Text = 'DemoLens | FACEIT Connect'
$form.ClientSize = New-Object Drawing.Size(510,245)
$form.StartPosition = 'CenterScreen'
$form.TopMost = $true
$form.MaximizeBox = $false
$form.FormBorderStyle = 'FixedDialog'
$fields = @{}
$y = 18
$names = 'FACEIT_CLIENT_ID','FACEIT_CLIENT_SECRET','FACEIT_API_KEY'
if ($EnableAutomaticDownloads) { $names = @('Downloads token') }
foreach ($name in $names) {
    $label = New-Object Windows.Forms.Label
    $label.Text = $name
    $label.SetBounds(12, $y, 160, 25)
    $box = New-Object Windows.Forms.TextBox
    $box.SetBounds(175, $y, 320, 25)
    $box.UseSystemPasswordChar = $name -ne 'FACEIT_CLIENT_ID'
    $fields[$name] = $box
    $form.Controls.AddRange(@($label,$box))
    $y += 43
}
$label = New-Object Windows.Forms.Label
$label.Text = "Local Windows DPAPI. No password or session cookie required.`nhttps://localhost:3000/api/v1/auth/faceit/callback"
if ($EnableAutomaticDownloads) {
    $label.Text = 'Enable automatic import for the latest match with an approved FACEIT Downloads token. This is separate from your Data API key.'
}
$label.SetBounds(12,150,480,40)
$save = New-Object Windows.Forms.Button
$save.Text = 'Save locally'
$save.SetBounds(345,195,150,32)
$save.Add_Click({
    $values = @{}
    foreach ($name in $fields.Keys) {
        $value = $fields[$name].Text.Trim()
        if ($value -notmatch '^[!-~]{8,8192}$') {
            $fields[$name].Focus()
            return
        }
        $values[$name] = $value
    }
    $bytes = [Text.Encoding]::UTF8.GetBytes(($values | ConvertTo-Json -Compress))
    if ($EnableAutomaticDownloads) { $bytes = [Text.Encoding]::ASCII.GetBytes($values['Downloads token']) }
    $entropy = [Text.Encoding]::UTF8.GetBytes('demolens-local-v1')
    $encrypted = [Security.Cryptography.ProtectedData]::Protect($bytes,$entropy,'CurrentUser')
    [Array]::Clear($bytes,0,$bytes.Length)
    $temp = Join-Path ([IO.Path]::GetDirectoryName($path)) ([IO.Path]::GetRandomFileName())
    $stream = [IO.File]::Open($temp,'CreateNew','Write','None')
    try {
        try { $stream.Write($encrypted,0,$encrypted.Length) } finally { $stream.Dispose() }
        if ([IO.File]::Exists($path)) {
            [IO.File]::Replace($temp,$path,[System.Management.Automation.Language.NullString]::Value)
        } else {
            [IO.File]::Move($temp,$path)
        }
    } finally {
        if ([IO.File]::Exists($temp)) { [IO.File]::Delete($temp) }
    }
    $form.DialogResult = 'OK'
})
$form.Controls.AddRange(@($label,$save))
$form.AcceptButton = $save
try {
    if (!$EnableAutomaticDownloads -and $env:DEMOLENS_FACEIT_PUBLIC_ID) {
        $fields['FACEIT_CLIENT_ID'].Text = $env:DEMOLENS_FACEIT_PUBLIC_ID
        $form.Add_Shown({ $fields['FACEIT_CLIENT_SECRET'].Focus() })
    }
    if ($form.ShowDialog() -ne 'OK') { exit 1 }
} finally {
    $form.Dispose()
}
