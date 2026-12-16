<#
.SYNOPSIS
    Initialize/verify the VNSpamShield git repository, check for forbidden build/sensitive
    artifacts, configure the target remote (default: 'origin'), commit changes, and push to
    GitHub so GitHub Actions builds VNSpamShield-Unsigned.ipa.

.DESCRIPTION
    Kiem tra va khoi tao git repository tai thu muc goc du an, xac minh khong co file
    nhay cam hoac build artifact (*.ipa, build/, DerivedData/), cau hinh remote (mac dinh 'origin'),
    commit thay doi va push len GitHub de GitHub Actions tu dong build file .ipa.

.PARAMETER RemoteUrl
    GitHub repository URL (e.g. https://github.com/<username>/VNSpamShield.git).
    Optional if the target remote is already configured.

.PARAMETER RemoteName
    Git remote name to use (default: origin; pass e.g. 'github' to preserve an existing GitLab 'origin').

.PARAMETER Branch
    Target branch to push (default: main). Note: GitHub Actions triggers on 'main' and 'master'.

.PARAMETER CommitMessage
    Commit message used when staged changes are present.

.PARAMETER DryRun
    Simulate all checks and print planned git commands without modifying git state or pushing.

.EXAMPLE
    .\scripts\push_to_github.ps1 -RemoteUrl "https://github.com/myuser/VNSpamShield.git" -DryRun

.EXAMPLE
    .\scripts\push_to_github.ps1 -RemoteUrl "https://github.com/myuser/VNSpamShield.git" -RemoteName github -Branch main -CommitMessage "Initial VNSpamShield"
#>
[CmdletBinding()]
param(
    [Parameter(Position = 0)]
    [string]$RemoteUrl = "",

    [Parameter(Position = 1)]
    [string]$Branch = "main",

    [Parameter(Position = 2)]
    [string]$CommitMessage = "Update VNSpamShield rules and project",

    [string]$RemoteName = "origin",

    [switch]$DryRun
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

try {
    $utf8NoBom = New-Object System.Text.UTF8Encoding($false)
    [Console]::OutputEncoding = $utf8NoBom
    $OutputEncoding = $utf8NoBom
}
catch {
    # Ignore console encoding error in non-interactive hosts
}

function Write-Section {
    param([string]$Title)
    Write-Host ""
    Write-Host ("=== {0} ===" -f $Title) -ForegroundColor Cyan
}

function Write-Ok {
    param([string]$Message)
    Write-Host ("[OK] {0}" -f $Message) -ForegroundColor Green
}

function Write-Info {
    param([string]$Message)
    Write-Host ("[INFO] {0}" -f $Message) -ForegroundColor Gray
}

function Write-WarnMsg {
    param([string]$Message)
    Write-Host ("[WARN] {0}" -f $Message) -ForegroundColor Yellow
}

function Write-ErrMsg {
    param([string]$Message)
    Write-Host ("[ERROR] {0}" -f $Message) -ForegroundColor Red
}

function Write-DryRun {
    param([string]$Message)
    Write-Host ("[DRY-RUN] {0}" -f $Message) -ForegroundColor Magenta
}

function Invoke-Git {
    param(
        [Parameter(Mandatory = $true)]
        [string[]]$Arguments
    )

    $previousPreference = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try {
        $rawOutput = & git @Arguments 2>&1
        $exitCode = $LASTEXITCODE
    }
    finally {
        $ErrorActionPreference = $previousPreference
    }

    $lines = New-Object System.Collections.Generic.List[string]
    foreach ($item in @($rawOutput)) {
        if ($null -ne $item) {
            $lines.Add($item.ToString())
        }
    }
    $linesArr = $lines.ToArray()

    return [pscustomobject]@{
        ExitCode = $exitCode
        Lines    = $linesArr
        Text     = ($linesArr -join [Environment]::NewLine).Trim()
    }
}

function Test-ValidRemoteUrl {
    param([string]$Url)

    if ([string]::IsNullOrWhiteSpace($Url)) {
        return $false
    }

    $trimmed = $Url.Trim()
    if ($trimmed -match '<[^>]+>' -or $trimmed -match 'YOUR_USERNAME|TEN_TAI_KHOAN|example\.com/user') {
        return $false
    }

    return ($trimmed -match '^(https?://[^\s/]+/[^\s]+|git@[^\s:]+:[^\s]+|ssh://[^\s/]+/[^\s]+)$')
}

function Get-GitHubActionsUrl {
    param([string]$Url)

    if ([string]::IsNullOrWhiteSpace($Url)) {
        return $null
    }

    $trimmed = $Url.Trim()
    if ($trimmed -match '^https?://github\.com/([^/]+)/([^/]+?)(?:\.git)?/?$') {
        return ("https://github.com/{0}/{1}/actions" -f $Matches[1], $Matches[2])
    }
    if ($trimmed -match '^git@github\.com:([^/]+)/([^/]+?)(?:\.git)?$') {
        return ("https://github.com/{0}/{1}/actions" -f $Matches[1], $Matches[2])
    }
    if ($trimmed -match '^ssh://git@github\.com/([^/]+)/([^/]+?)(?:\.git)?/?$') {
        return ("https://github.com/{0}/{1}/actions" -f $Matches[1], $Matches[2])
    }

    return $null
}

function Test-ForbiddenRelativePath {
    param([string]$RelativePath)

    $norm = ($RelativePath -replace '\\', '/') -replace '^(\./)+', ''
    if ([string]::IsNullOrWhiteSpace($norm)) {
        return $false
    }

    $segments = $norm.Split('/')
    foreach ($seg in $segments) {
        if ($seg -in @("build", "DerivedData", "Payload")) {
            return $true
        }
        if ($seg -match '\.(xcodeproj|xcworkspace)$') {
            return $true
        }
    }

    $fileName = $segments[$segments.Length - 1]
    if ($fileName -match '\.(ipa|p12|mobileprovision|cer|key|pem)$') {
        return $true
    }
    if ($fileName -match '^\.env(\..+)?$') {
        return $true
    }

    return $false
}

function Find-WorkspaceForbiddenItems {
    param([string]$RootPath)

    $findings = New-Object System.Collections.Generic.List[string]
    $queue = New-Object System.Collections.Generic.Queue[string]
    $queue.Enqueue($RootPath)

    while ($queue.Count -gt 0) {
        $current = $queue.Dequeue()
        $entries = Get-ChildItem -LiteralPath $current -Force -ErrorAction SilentlyContinue
        foreach ($entry in $entries) {
            if ($entry.Name -eq ".git") {
                continue
            }
            if ($current -eq $RootPath -and $entry.PSIsContainer -and $entry.Name -eq "releases") {
                continue
            }

            $rel = $entry.FullName.Substring($RootPath.Length).TrimStart('\', '/') -replace '\\', '/'
            if (Test-ForbiddenRelativePath -RelativePath $rel) {
                $suffix = if ($entry.PSIsContainer) { "/" } else { "" }
                $findings.Add(($rel + $suffix))
                continue
            }

            if ($entry.PSIsContainer) {
                $queue.Enqueue($entry.FullName)
            }
        }
    }

    return $findings.ToArray()
}

function Get-GitTrackedOrStagedForbiddenItems {
    $bad = New-Object System.Collections.Generic.List[string]

    $trackedRes = Invoke-Git -Arguments @("ls-files", "-z")
    if ($trackedRes.ExitCode -eq 0 -and -not [string]::IsNullOrEmpty($trackedRes.Text)) {
        foreach ($path in ($trackedRes.Text -split "`0")) {
            if (-not [string]::IsNullOrWhiteSpace($path) -and (Test-ForbiddenRelativePath -RelativePath $path)) {
                $bad.Add(("tracked: {0}" -f $path))
            }
        }
    }

    $stagedRes = Invoke-Git -Arguments @("diff", "--cached", "--name-only")
    if ($stagedRes.ExitCode -eq 0) {
        foreach ($line in $stagedRes.Lines) {
            if (-not [string]::IsNullOrWhiteSpace($line) -and (Test-ForbiddenRelativePath -RelativePath $line)) {
                $entry = ("staged: {0}" -f $line.Trim())
                if (-not $bad.Contains($entry)) {
                    $bad.Add($entry)
                }
            }
        }
    }

    return $bad.ToArray()
}

function Test-GitIgnoreCoverage {
    param([string]$RootPath)

    $gitignorePath = Join-Path $RootPath ".gitignore"
    if (-not (Test-Path -LiteralPath $gitignorePath -PathType Leaf)) {
        Write-WarnMsg "Missing .gitignore at project root / Khong tim thay file .gitignore."
        return
    }

    $lines = Get-Content -LiteralPath $gitignorePath -Encoding UTF8 | ForEach-Object { $_.Trim() }
    $requiredPatterns = @("*.ipa", "build/", "DerivedData/")
    $missing = @()
    foreach ($pattern in $requiredPatterns) {
        if ($lines -notcontains $pattern) {
            $missing += $pattern
        }
    }

    if ($missing.Length -gt 0) {
        Write-WarnMsg ("'.gitignore' is missing recommended patterns: {0}" -f ($missing -join ", "))
    }
    else {
        Write-Ok ".gitignore covers *.ipa, build/, DerivedData/."
    }
}

function Show-PostPushGuide {
    param(
        [string]$EffectiveUrl,
        [string]$TargetBranch
    )

    $actionsUrl = Get-GitHubActionsUrl -Url $EffectiveUrl

    Write-Section "Buoc tiep theo / Next Steps"
    if ($actionsUrl) {
        Write-Host ("1. Mo trinh duyet vao GitHub Actions / Open GitHub Actions: {0}" -f $actionsUrl) -ForegroundColor White
    }
    else {
        Write-Host "1. Mo repository tren GitHub -> chon tab 'Actions' / Open GitHub repository -> 'Actions' tab." -ForegroundColor White
    }
    Write-Host ("2. Chon workflow 'Build VNSpamShield Unsigned IPA' (tu dong chay khi push len '{0}')." -f $TargetBranch) -ForegroundColor White
    Write-Host "   Select workflow 'Build VNSpamShield Unsigned IPA' and wait ~2-4 minutes for green status." -ForegroundColor Gray
    Write-Host "3. Tai artifact 'VNSpamShield-Unsigned' -> giai nen file .zip de lay 'VNSpamShield-Unsigned.ipa'." -ForegroundColor White
    Write-Host "   Download artifact 'VNSpamShield-Unsigned' and extract it to get 'VNSpamShield-Unsigned.ipa'." -ForegroundColor Gray
    Write-Host "4. Chay kiem tra truoc khi sideload / Run preflight check before Sideloadly:" -ForegroundColor White
    Write-Host "   .\scripts\sideload_preflight.ps1" -ForegroundColor Yellow
}

$projectRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path

Write-Section "VNSpamShield - GitHub Push Helper"
Write-Info ("Project root / Thu muc du an: {0}" -f $projectRoot)
if ($DryRun) {
    Write-DryRun "DryRun mode enabled. No git repository changes or remote pushes will occur."
    Write-DryRun "Che do DryRun dang bat. Se khong thay doi git hoac push len remote."
}

$gitCmd = Get-Command git -ErrorAction SilentlyContinue
if ($null -eq $gitCmd) {
    Write-ErrMsg "Git is not installed or not in PATH / Chua cai dat Git hoac chua co trong PATH."
    Write-Host "Install Git for Windows from https://git-scm.com/download/win and retry." -ForegroundColor Yellow
    exit 1
}

$requiredProjectFiles = @(
    "project.yml",
    "Config\default_rules.json",
    ".github\workflows\build-ipa.yml"
)
foreach ($relFile in $requiredProjectFiles) {
    $full = Join-Path $projectRoot $relFile
    if (-not (Test-Path -LiteralPath $full -PathType Leaf)) {
        Write-ErrMsg ("Missing expected project file: {0}" -f $full)
        Write-ErrMsg "Script must live inside <VNSpamShieldRoot>\scripts\."
        exit 1
    }
}
Write-Ok "Verified VNSpamShield project root structure."

$Branch = $Branch.Trim()
if ([string]::IsNullOrWhiteSpace($Branch)) {
    Write-ErrMsg "-Branch cannot be empty / Tham so -Branch khong duoc de trong."
    exit 1
}

$CommitMessage = $CommitMessage.Trim()
if ([string]::IsNullOrWhiteSpace($CommitMessage)) {
    Write-ErrMsg "-CommitMessage cannot be empty / Tham so -CommitMessage khong duoc de trong."
    exit 1
}

$RemoteName = $RemoteName.Trim()
if ([string]::IsNullOrWhiteSpace($RemoteName) -or $RemoteName -match '\s') {
    Write-ErrMsg "-RemoteName cannot be empty or contain whitespace / Tham so -RemoteName khong hop le."
    exit 1
}

if ($Branch -notin @("main", "master")) {
    Write-WarnMsg ("Branch '{0}' may not auto-trigger .github/workflows/build-ipa.yml (configured for 'main' and 'master')." -f $Branch)
    Write-WarnMsg ("Nhanh '{0}' co the khong tu dong kich hoat build tren GitHub Actions (chi cau hinh 'main'/'master')." -f $Branch)
}

if (-not [string]::IsNullOrWhiteSpace($RemoteUrl)) {
    $RemoteUrl = $RemoteUrl.Trim()
    if (-not (Test-ValidRemoteUrl -Url $RemoteUrl)) {
        Write-ErrMsg ("Invalid -RemoteUrl: '{0}'" -f $RemoteUrl)
        Write-Host 'Example / Vi du: -RemoteUrl "https://github.com/yourname/VNSpamShield.git"' -ForegroundColor Yellow
        exit 1
    }
}

Push-Location $projectRoot
try {
    Write-Section "1. Kiem tra artifact & bao mat / Artifact & Security Scan"
    Test-GitIgnoreCoverage -RootPath $projectRoot

    $workspaceBad = @(Find-WorkspaceForbiddenItems -RootPath $projectRoot)
    if ($workspaceBad.Length -gt 0) {
        Write-ErrMsg "Found forbidden build artifacts or sensitive files inside project root:"
        Write-ErrMsg "Phat hien file build artifact hoac file nhay cam trong thu muc du an:"
        foreach ($item in $workspaceBad) {
            Write-Host ("  - {0}" -f $item) -ForegroundColor Red
        }
        Write-Host "Move/remove *.ipa, build/, DerivedData/, Payload/, *.p12, *.mobileprovision, .env* before pushing." -ForegroundColor Yellow
        Write-Host "Hay xoa hoac di chuyen cac file/thu muc tren (vi du chuyen .ipa ra Downloads) roi chay lai." -ForegroundColor Yellow
        exit 1
    }
    Write-Ok "No *.ipa, build/, DerivedData/, Payload/, or sensitive cert/env files found in project tree."

    Write-Section "2. Kiem tra Git Repository / Git Repository Check"
    $gitDirPath = Join-Path $projectRoot ".git"
    $repoExists = Test-Path -LiteralPath $gitDirPath

    if (-not $repoExists) {
        if ($DryRun) {
            Write-DryRun "Repository is not initialized yet (.git not found)."
            Write-DryRun "Would execute: git init"
        }
        else {
            $initRes = Invoke-Git -Arguments @("init")
            if ($initRes.ExitCode -ne 0) {
                Write-ErrMsg ("git init failed: {0}" -f $initRes.Text)
                exit 1
            }
            Write-Ok "Initialized new git repository / Da khoi tao git repository."
            $repoExists = $true
        }
    }
    else {
        $topRes = Invoke-Git -Arguments @("rev-parse", "--show-toplevel")
        if ($topRes.ExitCode -ne 0) {
            Write-ErrMsg ("Failed to verify git top-level directory: {0}" -f $topRes.Text)
            exit 1
        }
        $gitTop = (Resolve-Path $topRes.Text).Path
        if ($gitTop.TrimEnd('\') -ne $projectRoot.TrimEnd('\')) {
            Write-ErrMsg ("Git root '{0}' does not match project root '{1}'." -f $gitTop, $projectRoot)
            exit 1
        }
        Write-Ok ("Git repository ready at {0}" -f $projectRoot)

        $trackedBad = @(Get-GitTrackedOrStagedForbiddenItems)
        if ($trackedBad.Length -gt 0) {
            Write-ErrMsg "Forbidden artifacts/sensitive files are tracked or staged in git index:"
            foreach ($entry in $trackedBad) {
                Write-Host ("  - {0}" -f $entry) -ForegroundColor Red
            }
            Write-Host "Remove from git index using: git rm --cached <path>" -ForegroundColor Yellow
            exit 1
        }
        Write-Ok "No forbidden artifacts tracked or staged in git index."
    }

    if ($repoExists) {
        $userNameRes = Invoke-Git -Arguments @("config", "user.name")
        $userEmailRes = Invoke-Git -Arguments @("config", "user.email")
        if ([string]::IsNullOrWhiteSpace($userNameRes.Text) -or [string]::IsNullOrWhiteSpace($userEmailRes.Text)) {
            $msg = "Git user.name or user.email is not configured / Chua cau hinh git user.name hoac user.email."
            if ($DryRun) {
                Write-WarnMsg $msg
                Write-Info 'Set via: git config user.name "Your Name" ; git config user.email "you@example.com"'
            }
            else {
                Write-ErrMsg $msg
                Write-Host 'Run / Chay lenh sau roi thu lai:' -ForegroundColor Yellow
                Write-Host '  git config user.name "Your Name"' -ForegroundColor Yellow
                Write-Host '  git config user.email "you@example.com"' -ForegroundColor Yellow
                exit 1
            }
        }
        else {
            Write-Ok ("Git author: {0} <{1}>" -f $userNameRes.Text, $userEmailRes.Text)
        }
    }

    Write-Section ("3. Cau hinh Remote '{0}' / Remote Configuration" -f $RemoteName)
    $existingRemote = ""
    if ($repoExists) {
        $originRes = Invoke-Git -Arguments @("remote", "get-url", $RemoteName)
        if ($originRes.ExitCode -eq 0) {
            $existingRemote = $originRes.Text
        }
    }

    $effectiveRemoteUrl = $existingRemote
    if (-not [string]::IsNullOrWhiteSpace($RemoteUrl)) {
        $effectiveRemoteUrl = $RemoteUrl
        if ([string]::IsNullOrWhiteSpace($existingRemote)) {
            if ($DryRun) {
                Write-DryRun ("Would execute: git remote add {0} {1}" -f $RemoteName, $RemoteUrl)
            }
            else {
                $addRemoteRes = Invoke-Git -Arguments @("remote", "add", $RemoteName, $RemoteUrl)
                if ($addRemoteRes.ExitCode -ne 0) {
                    Write-ErrMsg ("Failed to add remote '{0}': {1}" -f $RemoteName, $addRemoteRes.Text)
                    exit 1
                }
                Write-Ok ("Added remote '{0}' -> {1}" -f $RemoteName, $RemoteUrl)
            }
        }
        elseif ($existingRemote -ne $RemoteUrl) {
            if ($DryRun) {
                Write-DryRun ("Remote '{0}' currently '{1}'. Would execute: git remote set-url {0} {2}" -f $RemoteName, $existingRemote, $RemoteUrl)
            }
            else {
                $setUrlRes = Invoke-Git -Arguments @("remote", "set-url", $RemoteName, $RemoteUrl)
                if ($setUrlRes.ExitCode -ne 0) {
                    Write-ErrMsg ("Failed to update remote '{0}': {1}" -f $RemoteName, $setUrlRes.Text)
                    exit 1
                }
                Write-Ok ("Updated remote '{0}' from '{1}' to '{2}'" -f $RemoteName, $existingRemote, $RemoteUrl)
            }
        }
        else {
            Write-Ok ("Remote '{0}' already configured -> {1}" -f $RemoteName, $RemoteUrl)
        }
    }
    elseif (-not [string]::IsNullOrWhiteSpace($existingRemote)) {
        Write-Ok ("Using existing remote '{0}' -> {1}" -f $RemoteName, $existingRemote)
        if ($existingRemote -notmatch 'github\.com') {
            Write-WarnMsg ("Existing '{0}' ({1}) does not appear to be github.com. Pass -RemoteUrl or -RemoteName github for your GitHub repository if needed." -f $RemoteName, $existingRemote)
        }
    }
    else {
        if ($DryRun) {
            Write-WarnMsg ("No -RemoteUrl supplied and '{0}' remote is not configured yet." -f $RemoteName)
            Write-Info 'Example for real run: .\scripts\push_to_github.ps1 -RemoteUrl "https://github.com/<user>/VNSpamShield.git"'
        }
        else {
            Write-ErrMsg ("No -RemoteUrl provided and '{0}' remote does not exist." -f $RemoteName)
            Write-ErrMsg ("Chua co remote '{0}'. Hay truyen -RemoteUrl tro toi repository GitHub cua ban." -f $RemoteName)
            Write-Host 'Example / Vi du: .\scripts\push_to_github.ps1 -RemoteUrl "https://github.com/<user>/VNSpamShield.git"' -ForegroundColor Yellow
            exit 1
        }
    }

    Write-Section "4. Nhanh, Commit & Push / Branch, Commit & Push"
    $hasHead = $false
    if ($repoExists) {
        $headRes = Invoke-Git -Arguments @("rev-parse", "--verify", "HEAD")
        $hasHead = ($headRes.ExitCode -eq 0)
    }

    if ($DryRun) {
        if (-not $repoExists) {
            Write-DryRun ("Would ensure branch '{0}' (git checkout -B {0} / git branch -M {0})" -f $Branch)
            Write-DryRun "Would execute: git add -A"
            Write-DryRun ("Would execute: git commit -m `"{0}`"" -f $CommitMessage)
            Write-DryRun ("Would execute: git push -u {0} {1}" -f $RemoteName, $Branch)
        }
        else {
            $curBranchRes = Invoke-Git -Arguments @("symbolic-ref", "--short", "HEAD")
            $curBranch = $curBranchRes.Text
            if ($curBranch -ne $Branch) {
                Write-DryRun ("Current branch is '{0}'. Would switch/rename to '{1}'." -f $curBranch, $Branch)
            }
            else {
                Write-Ok ("Current branch is already '{0}'." -f $Branch)
            }

            $dryAddRes = Invoke-Git -Arguments @("add", "--dry-run", "-A")
            if ($dryAddRes.ExitCode -ne 0) {
                Write-ErrMsg ("git add --dry-run -A failed: {0}" -f $dryAddRes.Text)
                exit 1
            }

            foreach ($line in $dryAddRes.Lines) {
                if ($line -match "^add '(.+)'$") {
                    $candidatePath = $Matches[1]
                    if (Test-ForbiddenRelativePath -RelativePath $candidatePath) {
                        Write-ErrMsg ("Dry-run detected forbidden file would be staged: {0}" -f $candidatePath)
                        exit 1
                    }
                }
            }

            $statusRes = Invoke-Git -Arguments @("status", "--short")
            $statusLines = @($statusRes.Lines)
            if ($statusLines.Length -gt 0) {
                Write-DryRun ("Would stage & commit {0} change(s):" -f $statusLines.Length)
                $preview = @($statusLines | Select-Object -First 20)
                foreach ($p in $preview) {
                    Write-Host ("    {0}" -f $p) -ForegroundColor Gray
                }
                if ($statusLines.Length -gt 20) {
                    Write-Host ("    ... (+{0} more)" -f ($statusLines.Length - 20)) -ForegroundColor Gray
                }
                Write-DryRun ("Would execute: git commit -m `"{0}`"" -f $CommitMessage)
            }
            elseif ($hasHead) {
                Write-Info "Working tree clean; no new commit needed."
            }
            else {
                Write-WarnMsg "No files available to create initial commit."
            }

            Write-DryRun ("Would execute: git push -u {0} {1}" -f $RemoteName, $Branch)
        }

        Show-PostPushGuide -EffectiveUrl $effectiveRemoteUrl -TargetBranch $Branch
        exit 0
    }

    # Real execution path
    if (-not $hasHead) {
        $branchRes = Invoke-Git -Arguments @("checkout", "-B", $Branch)
        if ($branchRes.ExitCode -ne 0) {
            Write-ErrMsg ("Failed to select branch '{0}': {1}" -f $Branch, $branchRes.Text)
            exit 1
        }
    }
    else {
        $curBranchRes = Invoke-Git -Arguments @("rev-parse", "--abbrev-ref", "HEAD")
        $curBranch = $curBranchRes.Text
        if ($curBranch -ne $Branch) {
            $branchExistsRes = Invoke-Git -Arguments @("show-ref", "--verify", "--quiet", ("refs/heads/{0}" -f $Branch))
            if ($branchExistsRes.ExitCode -eq 0) {
                $checkoutRes = Invoke-Git -Arguments @("checkout", $Branch)
            }
            else {
                $checkoutRes = Invoke-Git -Arguments @("checkout", "-b", $Branch)
            }
            if ($checkoutRes.ExitCode -ne 0) {
                Write-ErrMsg ("Failed to switch to branch '{0}': {1}" -f $Branch, $checkoutRes.Text)
                exit 1
            }
        }
    }
    Write-Ok ("On branch '{0}'." -f $Branch)

    $addRes = Invoke-Git -Arguments @("add", "-A")
    if ($addRes.ExitCode -ne 0) {
        Write-ErrMsg ("git add -A failed: {0}" -f $addRes.Text)
        exit 1
    }

    $postStageBad = @(Get-GitTrackedOrStagedForbiddenItems)
    if ($postStageBad.Length -gt 0) {
        $null = Invoke-Git -Arguments @("reset")
        Write-ErrMsg "Aborted! Forbidden files were staged and have been unstaged:"
        foreach ($item in $postStageBad) {
            Write-Host ("  - {0}" -f $item) -ForegroundColor Red
        }
        exit 1
    }

    $stagedStatusRes = Invoke-Git -Arguments @("status", "--porcelain")
    if (-not [string]::IsNullOrWhiteSpace($stagedStatusRes.Text)) {
        $commitRes = Invoke-Git -Arguments @("commit", "-m", $CommitMessage)
        if ($commitRes.ExitCode -ne 0) {
            Write-ErrMsg ("git commit failed: {0}" -f $commitRes.Text)
            exit 1
        }
        Write-Ok ("Committed changes: {0}" -f $CommitMessage)
    }
    elseif ($hasHead) {
        Write-Info "Working tree clean; pushing existing commits on branch."
    }
    else {
        Write-ErrMsg "Nothing to commit in an empty repository."
        exit 1
    }

    Write-Info ("Pushing to {0}/{1}..." -f $RemoteName, $Branch)
    $pushRes = Invoke-Git -Arguments @("push", "-u", $RemoteName, $Branch)
    if ($pushRes.ExitCode -ne 0) {
        Write-ErrMsg ("git push failed (exit {0}):" -f $pushRes.ExitCode)
        if (-not [string]::IsNullOrWhiteSpace($pushRes.Text)) {
            Write-Host $pushRes.Text -ForegroundColor Red
        }
        Write-Host ""
        Write-Host "Goi y xu ly / Troubleshooting:" -ForegroundColor Yellow
        Write-Host "- Neu loi xac thuc GitHub: dang nhap Git Credential Manager / GitHub CLI ('gh auth login') hoac dung Personal Access Token." -ForegroundColor Yellow
        Write-Host "- Neu repo GitHub da co san commit (README/LICENSE): chay 'git pull --rebase $RemoteName $Branch' roi thu lai." -ForegroundColor Yellow
        exit 1
    }

    Write-Ok ("Successfully pushed to {0}/{1}!" -f $RemoteName, $Branch)
    Show-PostPushGuide -EffectiveUrl $effectiveRemoteUrl -TargetBranch $Branch
    exit 0
}
finally {
    Pop-Location
}
