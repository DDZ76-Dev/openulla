$root = Split-Path $PSScriptRoot -Parent
$script = Join-Path $PSScriptRoot "Update-Repositories.ps1"

Start-Process powershell.exe `
    -WindowStyle Hidden `
    -ArgumentList "-NoProfile -NonInteractive -ExecutionPolicy RemoteSigned -File `"$script`"" `
    -PassThru
