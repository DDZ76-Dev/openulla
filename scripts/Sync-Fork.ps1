<#
.SYNOPSIS
  Publish this workspace's committed main branch into windows/ of the
  OpenULLA fork (git subtree), then push the fork.

.DESCRIPTION
  This workspace is the source of truth. The fork (DDZ76-Dev/openulla) holds
  OpenULLA at its root and this tree under windows/. Only committed work is
  published, and every commit has already passed the scripts/check_publish.py
  pre-commit hook. The script never force-pushes and never alters upstream files.

.EXAMPLE
  .\scripts\Sync-Fork.ps1            # pull workspace into fork, push
  .\scripts\Sync-Fork.ps1 -NoPush    # stage only, inspect in the clone first
#>
param(
    [string]$Fork = 'https://github.com/DDZ76-Dev/openulla.git',
    [string]$Clone = (Join-Path $env:LOCALAPPDATA 'openulla-fork'),
    [switch]$NoPush
)
$ErrorActionPreference = 'Stop'
$Workspace = Split-Path $PSScriptRoot -Parent

if (git -C $Workspace status --porcelain) {
    Write-Warning 'Workspace has uncommitted changes; only committed work is published.'
}
if (-not (Test-Path (Join-Path $Clone '.git'))) {
    git clone $Fork $Clone
    git -C $Clone remote add upstream https://github.com/Colorfulshadow/openulla.git
    git -C $Clone config user.name  (git -C $Workspace config user.name)
    git -C $Clone config user.email (git -C $Workspace config user.email)
}
git -C $Clone checkout main
git -C $Clone pull --ff-only origin main
git -C $Clone subtree pull --prefix windows $Workspace main -m 'Sync windows/ from workspace'
git -C $Clone log --oneline -3
if (-not $NoPush) { git -C $Clone push origin main }
