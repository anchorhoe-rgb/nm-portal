<#
.SYNOPSIS
    Sends the current change to the Antigravity CLI (agy) for a read-only review
    and prints the review.

.DESCRIPTION
    What is reviewed (-Scope), and which files Antigravity is given for context:

      staged  the staged change           files as they are in the git index
      branch  the branch against -Base    files as they are in the last commit (HEAD)
      auto    staged if anything is staged, otherwise branch

    Unstaged edits and new files that are not staged are never reviewed and
    never sent. Stage a change by name to have it reviewed.

    Antigravity does not run in the project folder. The script exports the whole
    tracked tree (from the index or from HEAD, never from the working folder)
    into a temporary folder and runs agy there, in plan mode. What leaves this
    machine is that tree, the patch, the branch name, git status for tracked
    files and, for a branch review, the commit subjects. Ignored files such as
    private\, .env and db.sqlite3 are not in it. If git ever lists one of them
    anyway (force-added, or a broken .gitignore), the script stops before
    anything is sent. The temporary folder is removed afterwards.

    Exit codes:
      0  VERDICT: APPROVE
      3  VERDICT: REQUEST CHANGES
      2  no review (nothing to review, a forbidden path, agy missing or failed,
         no verdict line, or an error in this script)
    Any other code (PowerShell itself exits 1 when it cannot start the script)
    also means no review.

.EXAMPLE
    powershell -NoProfile -File scripts\agy-review.ps1 -Scope staged

.EXAMPLE
    powershell -NoProfile -File scripts\agy-review.ps1 -Scope branch -Base origin/staging
#>
param(
    [ValidateSet('auto', 'staged', 'branch')]
    [string]$Scope = 'auto',
    [string]$Base = 'origin/dev',
    [string]$Timeout = '15m'
)

$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

# Any error in this script means "no review" (exit 2), never a verdict.
trap {
    Write-Output "agy-review: $_"
    exit 2
}

function Stop-Review([string]$Message) {
    Write-Output "agy-review: $Message"
    exit 2
}

# Paths that must never leave this machine: private\, .env files and the local
# database, at any depth.
function Test-Forbidden([string]$Path) {
    $parts = $Path.Replace('\', '/').Split('/')
    $leaf = $parts[-1]
    if ($parts -contains 'private') { return $true }
    if ($leaf -like '*.sqlite3*') { return $true }
    if ($leaf -like '.env*' -and $leaf -ne '.env.example') { return $true }
    return $false
}

function Invoke-Git {
    $out = @(& git -c core.quotepath=off -c color.ui=false @args)
    if ($LASTEXITCODE -ne 0) { Stop-Review "git $($args[0]) failed." }
    return $out
}

# --- find agy ---------------------------------------------------------------
$found = Get-Command agy -ErrorAction SilentlyContinue
if ($found) { $agy = $found.Source } else { $agy = Join-Path $env:LOCALAPPDATA 'agy\bin\agy.exe' }
if (-not (Test-Path $agy)) { Stop-Review 'the Antigravity CLI (agy) was not found.' }

# --- find the repository ----------------------------------------------------
$root = & git rev-parse --show-toplevel
if ($LASTEXITCODE -ne 0 -or -not $root) { Stop-Review 'not inside a git repository.' }
Set-Location $root

$branch = & git branch --show-current

$kind = $Scope
if ($kind -eq 'auto') {
    if (@(Invoke-Git diff --staged --name-only).Count -gt 0) { $kind = 'staged' } else { $kind = 'branch' }
}

# New files that are not ignored and not staged. They are checked against the
# forbidden list but never sent, not even by name.
$untracked = @(Invoke-Git ls-files --others --exclude-standard)

# --- what changed, and which files go into the copy -------------------------
switch ($kind) {
    'staged' {
        $what = 'the staged change'
        $diffArgs = @('--staged')
        $status = @(Invoke-Git status --short --untracked-files=no)
        $files = @(Invoke-Git ls-files --cached)
    }
    'branch' {
        $what = "the whole branch against $Base"
        $diffArgs = @("$Base...HEAD")
        $status = @(Invoke-Git status --short --untracked-files=no)
        $files = @(Invoke-Git ls-tree -r --name-only HEAD)
    }
}
# --no-renames lists both the old and the new path of a renamed file.
$changed = @(Invoke-Git diff --no-renames --name-only @diffArgs)

if ($changed.Count -eq 0) { Stop-Review "nothing to review for scope '$kind'." }

# Stop before anything is written or sent if a forbidden path is involved.
# The paths are counted, not printed: a file name can itself be personal data.
# Every scope checks the index too: a staged file shows up in git status.
$indexed = @(Invoke-Git ls-files --cached)
$forbidden = @(@($changed) + @($files) + @($indexed) + @($untracked) | Select-Object -Unique | Where-Object { Test-Forbidden $_ })
if ($forbidden.Count -gt 0) {
    Stop-Review "$($forbidden.Count) path(s) under private\, .env or db.sqlite3 are tracked, staged, changed or not ignored. Nothing was sent. Fix that first."
}

# --- build the temporary copy -----------------------------------------------
$work = Join-Path ([System.IO.Path]::GetTempPath()) ('agy-review-' + [guid]::NewGuid().ToString('N'))
$zip = "$work.zip"
$meta = Join-Path $work '_agy_review'
New-Item -ItemType Directory -Force $meta | Out-Null

$exitCode = 2
try {
    switch ($kind) {
        'staged' {
            $prefix = $work.Replace('\', '/') + '/'
            Invoke-Git checkout-index --all "--prefix=$prefix" | Out-Null
        }
        'branch' {
            Invoke-Git archive --format=zip "--output=$zip" HEAD | Out-Null
            Expand-Archive -LiteralPath $zip -DestinationPath $work
        }
    }

    Invoke-Git diff --no-renames @diffArgs "--output=$(Join-Path $meta 'changes.patch')" | Out-Null

    $context = @(
        "Branch: $branch"
        "Reviewing: $what"
        ''
        'git status --short (tracked files only):'
        $(if ($status.Count -gt 0) { $status } else { '(clean)' })
    )
    if ($kind -eq 'branch') {
        $context += ''
        $context += "Commits on this branch that are not on ${Base}:"
        $context += @(Invoke-Git log --oneline "$Base..HEAD")
    }
    $context | Set-Content -Path (Join-Path $meta 'context.txt') -Encoding UTF8

    # The instructions come from the snapshot under review, never from the
    # working folder. Say so when the change itself edits them: it is then
    # judged by its own rules.
    $snapshot = Join-Path $work 'scripts\agy-review-instructions.md'
    if (-not (Test-Path $snapshot)) { Stop-Review 'the change under review has no scripts\agy-review-instructions.md.' }
    Copy-Item $snapshot (Join-Path $meta 'instructions.md')
    if ($changed -contains 'scripts/agy-review-instructions.md') {
        Write-Output 'agy-review: note - this change edits the review instructions, and the edited version was used for this review.'
    }

    # --- ask Antigravity ----------------------------------------------------
    $prompt = 'This is a read-only code review, not a task to plan. ' +
        'Do not create an implementation plan or any other file, do not edit anything, ' +
        'and do not ask for approval. Do not run terminal commands: they are denied here ' +
        'and the review would be lost. Use only your file reading and search tools. Read the file ' +
        '_agy_review/instructions.md in the ' +
        'current folder and carry out the review it describes. ' +
        'Do all the reading yourself: do not start a subagent or a background task and ' +
        'do not wait for one, because this session ends with your first reply. ' +
        'Reply once, when the review is finished, with no progress note before it. ' +
        'Put your whole review in this reply, starting with the VERDICT line.'

    Push-Location $work
    try {
        $review = @(& $agy --mode plan --print-timeout $Timeout -p $prompt)
        $agyExit = $LASTEXITCODE
    }
    finally { Pop-Location }

    $review | Write-Output

    if ($agyExit -ne 0) {
        Write-Output "agy-review: agy exited with code $agyExit."
    }
    else {
        # The verdict must be the first line that is not empty, and nothing else may be on it.
        $first = $review | Where-Object { "$_".Trim() } | Select-Object -First 1
        if ("$first" -cmatch '^\W*VERDICT:\s*(APPROVE|REQUEST CHANGES)\W*$') {
            if ($Matches[1] -ceq 'APPROVE') { $exitCode = 0 } else { $exitCode = 3 }
        }
        else { Write-Output 'agy-review: the reply does not start with a VERDICT line.' }
    }
}
finally {
    Set-Location $root
    if (Test-Path $work) { Remove-Item -Recurse -Force $work }
    if (Test-Path $zip) { Remove-Item -Force $zip }
}
exit $exitCode
