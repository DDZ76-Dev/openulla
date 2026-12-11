$root = Split-Path $PSScriptRoot -Parent
$log = Join-Path $root "logs\repository-updates.log"
$repos = Get-Content "$PSScriptRoot\repositories.json" -Raw |
    ConvertFrom-Json

$git = (Get-Command git -ErrorAction Stop).Source
$env:GIT_TERMINAL_PROMPT = "0"

function Log($message) {
    $line = "$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss') $message"
    Add-Content $log $line
    Write-Host $line
}

foreach ($repo in $repos.PSObject.Properties) {
    $name = $repo.Name
    $url = $repo.Value
    $dest = Join-Path "$root\repos" $name

    Log "Checking $name"

    if (!(Test-Path $dest)) {
        & $git clone --depth 1 $url $dest
        if ($LASTEXITCODE -eq 0) {
            Log "$name cloned successfully."
        } else {
            Log "$name clone failed."
        }
        continue
    }

    if (!(Test-Path "$dest\.git")) {
        Log "$name skipped: not a Git checkout."
        continue
    }

    $origin = & $git -C $dest remote get-url origin
    if ($origin -ne $url) {
        Log "$name skipped: unexpected origin URL."
        continue
    }

    $before = & $git -C $dest rev-parse HEAD

    & $git -C $dest fetch --prune origin
    if ($LASTEXITCODE -ne 0) {
        Log "$name fetch failed."
        continue
    }

    $status = & $git -C $dest status --porcelain
    if ($status) {
        Log "$name has local changes; fetched only."
        continue
    }

    $branch = & $git -C $dest symbolic-ref --quiet --short HEAD
    if (!$branch) {
        Log "$name detached HEAD; fetched only."
        continue
    }

    $upstream = & $git -C $dest rev-parse --abbrev-ref '@{u}' 2>$null
    if ($LASTEXITCODE -ne 0 -or !$upstream) {
        Log "$name has no tracking branch; fetched only."
        continue
    }

    if ($upstream -ne "origin/$branch") {
        Log "$name tracks unexpected branch; fetched only."
        continue
    }

    & $git -C $dest merge --ff-only $upstream
    if ($LASTEXITCODE -ne 0) {
        Log "$name diverged; manual review required."
        continue
    }

    $after = & $git -C $dest rev-parse HEAD

    if ($before -ne $after) {
        Log "$name UPDATED: $before -> $after"
        & $git -C $dest log --oneline "$before..$after" |
            ForEach-Object { Log $_ }
    } else {
        Log "$name already current."
    }
}
