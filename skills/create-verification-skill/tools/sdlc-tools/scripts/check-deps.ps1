# The deps gate on Windows: the same checks, output and exit codes as
# check-deps.sh. Runs under Windows PowerShell 5.1 and PowerShell 7:
#   powershell -ExecutionPolicy Bypass -File <dir>\scripts\check-deps.ps1 [-GitHub]
# Arguments are read from $args rather than a param block, so an unknown one
# exits 2 with error: and hint: lines instead of a binding error.

$help = @'
Usage:
  powershell -ExecutionPolicy Bypass -File <dir>\scripts\check-deps.ps1 [-GitHub]

Check the command-line tools the SDLC skills run: uv, at or above the floor
in this package's pyproject.toml (`required-version`), Python 3.12 or later
as `uv python find` sees it, and git. With -GitHub, also gh, signed in.

Arguments:
  -GitHub  The run uses GitHub, for the ticket or the pull request: check gh
           and `gh auth status`.

Output:
  Every tool present: one line, `ok: <the tools checked>`.
  Otherwise one line per missing tool, `<tool>: <problem>. <how to fix>`,
  and no ok line. Python is checked only when uv is present.

Exit codes:
  0  Every tool is present.
  1  A tool is missing, too old, or (gh) signed out.
  2  Wrong call: an unknown argument. `error:` and `hint:` lines on stderr.

Example:
  powershell -ExecutionPolicy Bypass -File "$T\scripts\check-deps.ps1" -GitHub
  $T is the tools\sdlc-tools directory beside the calling skill's SKILL.md.
'@

$github = $false
foreach ($arg in $args) {
    switch -CaseSensitive ([string]$arg) {
        { $_ -in '-GitHub', '-github', '--github' } { $github = $true; continue }
        { $_ -in '-h', '--help', '-Help', '-help' } { Write-Output $help; exit 0 }
        default {
            [Console]::Error.WriteLine("error: unknown argument: $arg")
            [Console]::Error.WriteLine('hint: the only argument is -GitHub; run with -Help for usage')
            exit 2
        }
    }
}

$pyproject = Join-Path (Split-Path -Parent $PSScriptRoot) 'pyproject.toml'
$floor = $null
foreach ($line in (Get-Content -LiteralPath $pyproject)) {
    if ($line -match '^required-version\s*=\s*">=([0-9.]+)"') {
        $floor = $Matches[1]
        break
    }
}
if (-not $floor) {
    [Console]::Error.WriteLine("$pyproject has no required-version line")
    exit 1
}

# A -ge B, comparing dot-separated numbers field by field.
function Test-VersionAtLeast([string]$a, [string]$b) {
    $x = $a.Split('.')
    $y = $b.Split('.')
    $n = [Math]::Max($x.Length, $y.Length)
    for ($i = 0; $i -lt $n; $i++) {
        $p = 0; $q = 0
        if ($i -lt $x.Length) { $p = [long]$x[$i] }
        if ($i -lt $y.Length) { $q = [long]$y[$i] }
        if ($p -gt $q) { return $true }
        if ($p -lt $q) { return $false }
    }
    return $true
}

function Test-Command([string]$name) {
    return [bool](Get-Command $name -CommandType Application -ErrorAction SilentlyContinue)
}

$installUv = 'https://docs.astral.sh/uv/getting-started/installation/'
$problems = New-Object System.Collections.Generic.List[string]
$found = New-Object System.Collections.Generic.List[string]

if (-not (Test-Command 'uv')) {
    $problems.Add("uv: missing. Install uv $floor or later: $installUv")
} else {
    $uvVersion = ''
    $raw = (& uv --version 2>$null | Select-Object -First 1)
    if ($raw -match '^uv\s+(\S+)') { $uvVersion = $Matches[1] }
    if ($uvVersion -notmatch '^[0-9]+(\.[0-9]+)*$') {
        $problems.Add("uv: cannot read its version from ``uv --version``. Reinstall it: $installUv")
    } elseif (-not (Test-VersionAtLeast $uvVersion $floor)) {
        $problems.Add("uv: $uvVersion is older than $floor. Upgrade it: $installUv")
    } else {
        $found.Add("uv $uvVersion")
        & uv python find '>=3.12' *> $null
        if ($LASTEXITCODE -eq 0) {
            $found.Add('Python >=3.12')
        } else {
            $problems.Add('python: no Python 3.12 or later. Install one: uv python install 3.12')
        }
    }
}

if (Test-Command 'git') {
    $found.Add('git')
} else {
    $problems.Add('git: missing. Install it: https://git-scm.com/downloads')
}

if ($github) {
    if (-not (Test-Command 'gh')) {
        $problems.Add('gh: missing. Install it: https://cli.github.com')
    } else {
        & gh auth status *> $null
        if ($LASTEXITCODE -eq 0) {
            $found.Add('gh')
        } else {
            $problems.Add('gh: not signed in. Sign in: gh auth login')
        }
    }
}

if ($problems.Count -gt 0) {
    foreach ($problem in $problems) { Write-Output $problem }
    exit 1
}
Write-Output ('ok: ' + ($found -join ', '))
exit 0
