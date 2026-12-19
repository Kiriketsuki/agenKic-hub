# agentic-hub installer for Windows PowerShell 5.1+ and PowerShell 7.
# Usage: .\setup.ps1 [-Profile answers.yml] [-DryRun] [-Force]
[CmdletBinding()]
param(
    # Named AnswersFile because $Profile is a PowerShell automatic variable.
    # The Profile alias keeps the documented -Profile flag working.
    [Alias("Profile")]
    [string]$AnswersFile = "",
    [switch]$DryRun,
    # Write an install component even when its target runs through a link.
    [switch]$Force
)
$ErrorActionPreference = "Stop"

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$RepoDir = Split-Path -Parent $ScriptDir
$ComponentsDir = Join-Path $ScriptDir "components"
$ExampleAnswers = Join-Path $ScriptDir "answers.example.yml"

# Every file read and write uses UTF-8 without a BOM. Windows PowerShell 5.1 defaults to the
# ANSI code page on read and to a BOM on Set-Content -Encoding UTF8, and both corrupt
# non-ASCII answers and templates. .NET resolves relative paths against the process
# directory, not the PowerShell location, so callers pass absolute paths.
$Utf8NoBom = New-Object System.Text.UTF8Encoding($false)

function Expand-Home([string]$Path) {
    if ($Path -eq "~") { return $HOME }
    if ($Path.StartsWith("~/")) { return (Join-Path $HOME $Path.Substring(2)) }
    return $Path
}

# Parse a flat "key: value" or "key=value" file into a hashtable.
function Read-FlatFile([string]$File, [string]$Sep) {
    $map = @{}
    $abs = (Resolve-Path -LiteralPath $File).Path
    foreach ($line in [System.IO.File]::ReadAllLines($abs, $Utf8NoBom)) {
        $t = $line.Trim()
        if ($t -eq "" -or $t.StartsWith("#")) { continue }
        $idx = $t.IndexOf($Sep)
        if ($idx -lt 1) { continue }
        $k = $t.Substring(0, $idx).Trim()
        $v = $t.Substring($idx + 1).Trim().Trim('"')
        $map[$k] = $v
    }
    return $map
}

# Pick an unused backup name. The first backup is <path>.bak. When that name is
# taken, use <path>.bak.<yyyyMMddHHmmss>. An older backup is never overwritten.
function Get-BackupName([string]$Path) {
    $cand = "$Path.bak"
    if (-not (Get-Item -LiteralPath $cand -Force -ErrorAction SilentlyContinue)) { return $cand }
    $ts = Get-Date -Format "yyyyMMddHHmmss"
    $cand = "$Path.bak.$ts"
    $n = 0
    while (Get-Item -LiteralPath $cand -Force -ErrorAction SilentlyContinue) {
        $n++
        $cand = "$Path.bak.$ts.$n"
    }
    return $cand
}

# Move a real file or directory aside before replacing it. Links are removed,
# never backed up, because they can be recreated.
# Test-Path returns $false for a dangling link, so the code uses Get-Item -Force
# with SilentlyContinue. That call still returns the link item.
function Backup-IfReal([string]$Path) {
    $item = Get-Item -LiteralPath $Path -Force -ErrorAction SilentlyContinue
    if (-not $item) { return }
    if ($item.LinkType) {
        if ($DryRun) { Write-Host "  [dry] remove link $Path"; return }
        # Remove the link itself, not the target contents.
        $item.Delete()
    } else {
        $to = Get-BackupName $Path
        if ($DryRun) { Write-Host "  [dry] backup $Path -> $to"; return }
        Move-Item -LiteralPath $Path -Destination $to
        Write-Host "  backed up $Path -> $to"
    }
}

function Ensure-ParentDir([string]$Path) {
    $parent = Split-Path -Parent $Path
    if ($parent -and -not (Test-Path -LiteralPath $parent)) {
        New-Item -ItemType Directory -Path $parent -Force | Out-Null
    }
}

# Normalize a Windows path for a compare: backslashes, no trailing separator.
function Normalize-Path([string]$Path) {
    return ($Path -replace '/', '\').TrimEnd('\')
}

# Count a failure and keep going. The script exits non-zero at the end when any failed.
$script:Failures = 0
function Add-Failure([string]$Message) {
    Write-Host "  FAILED: $Message"
    $script:Failures++
}

# Names of the components that the link guard skipped.
$script:Skipped = @()

# Split a path into its segments. The code builds a relative path from the
# segments, because System.Uri changes a path that holds % or #.
function Get-Segments([string]$Path) {
    return @($Path -split '[\\/]' | Where-Object { $_ -ne "" })
}

# Return the physical segments of existing directory $Dir from git, as
# @{ Top; Path }. Top holds the segments of the work tree and Path the segments
# of $Dir. Git prints physical paths, so a symlink or a junction resolves here.
# Return $null outside a work tree. When git fails for any other reason, a note
# says that the link to $Src becomes absolute. -Quiet drops the note.
function Get-GitPath([string]$Dir, [string]$Src, [switch]$Quiet) {
    # Windows PowerShell 5.1 can turn native stderr into an error under Stop.
    $ErrorActionPreference = "Continue"
    # Git prints UTF-8. Windows PowerShell 5.1 decodes native output with the
    # console code page, so a non-ASCII segment would give a wrong path.
    $prevEnc = [Console]::OutputEncoding
    try {
        [Console]::OutputEncoding = $Utf8NoBom
        $all = @(git -C $Dir rev-parse --show-toplevel --show-prefix 2>&1)
    } finally {
        [Console]::OutputEncoding = $prevEnc
    }
    # stdout and stderr stay apart. A warning on stderr from a call that
    # succeeds must not become part of the path.
    $out = @($all | Where-Object { $_ -isnot [System.Management.Automation.ErrorRecord] } |
        ForEach-Object { "$_" })
    $err = @($all | Where-Object { $_ -is [System.Management.Automation.ErrorRecord] } |
        ForEach-Object { "$_" }) -join " "
    if ($LASTEXITCODE -ne 0 -or $out.Count -lt 1) {
        if (-not $Quiet -and $err -notmatch "not a git repository") {
            Write-Host "  note: git failed in $Dir, so the link to $Src is absolute: $err"
        }
        return $null
    }
    $topSegs = @(Get-Segments $out[0])
    $prefix = if ($out.Count -gt 1) { $out[1] } else { "" }
    return @{ Top = $topSegs; Path = @($topSegs) + @(Get-Segments $prefix) }
}

# Return the link for directory $Dir that points at $Src, as
# @{ Text; DirReal; SrcReal }.
# When $Dir is inside a git work tree and $Src is inside the same tree, Text is
# relative. A synced tree, such as a vault that ~/.claude/skills resolves to,
# then stays valid on another machine. In every other case Text is $Src.
# DirReal and SrcReal hold the physical paths, so a $Dir or a $Src that runs
# through a symlink or a junction still compares correctly. $Dir may not exist
# yet. Its nearest existing parent then decides the tree. No work tree, or a
# source outside the tree, gives an absolute link by design and logs no note.
function Get-LinkText([string]$Src, [string]$Dir) {
    $result = @{ Text = $Src; DirReal = $null; SrcReal = $null }
    if (-not (Get-Command git -ErrorAction SilentlyContinue)) {
        Write-Host "  note: git not found, so the link to $Src is absolute"
        return $result
    }
    $base = $Dir
    $rest = @()
    while ($base -and -not (Test-Path -LiteralPath $base -PathType Container)) {
        $rest = @(Split-Path -Leaf $base) + $rest
        $base = Split-Path -Parent $base
    }
    if (-not $base) {
        Write-Host "  note: cannot resolve $Dir, so the link to $Src is absolute"
        return $result
    }
    $dirGit = Get-GitPath $base $Src
    if (-not $dirGit) { return $result }
    $topSegs = @($dirGit.Top)
    $dirSegs = @($dirGit.Path) + @($rest)
    # When git cannot place $Src, the full path of $Src still decides the tree.
    $srcGit = Get-GitPath (Split-Path -Parent $Src) $Src -Quiet
    if ($srcGit) { $srcSegs = @($srcGit.Path) + @(Split-Path -Leaf $Src) }
    else { $srcSegs = @(Get-Segments ([System.IO.Path]::GetFullPath($Src))) }
    if ($srcSegs.Count -le $topSegs.Count) { return $result }
    for ($i = 0; $i -lt $topSegs.Count; $i++) {
        if ($srcSegs[$i] -ne $topSegs[$i]) { return $result }
    }
    $common = 0
    while ($common -lt $dirSegs.Count -and $common -lt $srcSegs.Count -and
           $dirSegs[$common] -eq $srcSegs[$common]) { $common++ }
    $parts = @()
    for ($i = $common; $i -lt $dirSegs.Count; $i++) { $parts += ".." }
    for ($i = $common; $i -lt $srcSegs.Count; $i++) { $parts += $srcSegs[$i] }
    $result.Text = $parts -join '\'
    $result.DirReal = $dirSegs -join '\'
    $result.SrcReal = $srcSegs -join '\'
    return $result
}

# True when the link at $Dst already gives the wanted result for source $Src.
# A link counts as correct when its text is $Link.Text, or when it is relative
# like $Link.Text and resolves to the physical $Src from the physical directory.
# An absolute link inside a tree is then rewritten as relative.
function Test-LinkCorrect([string]$Src, [string]$Dst, [hashtable]$Link) {
    $item = Get-Item -LiteralPath $Dst -Force -ErrorAction SilentlyContinue
    if (-not $item -or -not $item.LinkType) { return $false }
    $cur = Normalize-Path ([string]@($item.Target)[0])
    if ($cur -eq (Normalize-Path $Link.Text)) { return $true }
    if (-not $Link.DirReal -or [System.IO.Path]::IsPathRooted($cur) -or
        [System.IO.Path]::IsPathRooted($Link.Text)) { return $false }
    $resolved = [System.IO.Path]::GetFullPath((Join-Path $Link.DirReal $cur))
    return ((Normalize-Path $resolved) -eq (Normalize-Path $Link.SrcReal))
}

# The first Windows build that accepts the unprivileged flag 0x2:
# Windows 10 1703 (build 15063). An older build rejects it with error 87.
$UnprivilegedLinkBuild = 15063

# Call CreateSymbolicLinkW. Return 0 on success, or the Win32 error code. The
# C# helper reads GetLastWin32Error right after the call, because a later
# PowerShell call can overwrite the last error. It returns -1 when the call
# fails with no error code. The type loads on first use. Tests mock this
# function, because a current Windows build cannot give error 87.
function Invoke-CreateSymbolicLink([string]$Link, [string]$Target, [int]$Flags) {
    if (-not ("AgenKic.NativeLinkV2" -as [type])) {
        Add-Type -Namespace AgenKic -Name NativeLinkV2 -MemberDefinition @'
[DllImport("kernel32.dll", EntryPoint = "CreateSymbolicLinkW", CharSet = CharSet.Unicode, SetLastError = true)]
[return: MarshalAs(UnmanagedType.I1)]
private static extern bool CreateSymbolicLinkW(string lpSymlinkFileName, string lpTargetFileName, int dwFlags);

public static int Create(string link, string target, int flags) {
    if (CreateSymbolicLinkW(link, target, flags)) { return 0; }
    int code = Marshal.GetLastWin32Error();
    return code == 0 ? -1 : code;
}
'@
    }
    return [AgenKic.NativeLinkV2]::Create($Link, $Target, $Flags)
}

# Return the Windows build number, or 0 when it cannot be read. The registry
# value is exact. [Environment]::OSVersion can report an older version to a
# process without a Windows 10 manifest.
function Get-WindowsBuild {
    try {
        $key = Get-ItemProperty -LiteralPath 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion' -ErrorAction Stop
        return [int]$key.CurrentBuildNumber
    } catch {
        return 0
    }
}

# Return the text for a failed CreateSymbolicLinkW call: the code and its
# system message. Error 87 on a build before 15063 also says that the build
# does not support the unprivileged flag.
function Get-LinkErrorText([int]$Code, [int]$Build) {
    if ($Code -lt 0) { return "no error code" }
    $text = "error ${Code}: $((New-Object System.ComponentModel.Win32Exception $Code).Message)"
    if ($Code -eq 87 -and $Build -gt 0 -and $Build -lt $UnprivilegedLinkBuild) {
        $text += ". Windows build $Build does not support the unprivileged symlink flag 0x2, so Developer Mode does not help. Developer Mode needs Windows 10 1703 (build $UnprivilegedLinkBuild) or later. On this build, use an admin shell"
    }
    return $text
}

# Make a relative link with CreateSymbolicLinkW. Return $true when it succeeds.
# On a failure, log the Win32 error code and its message.
# Windows PowerShell 5.1 New-Item needs admin rights for a symlink. The
# unprivileged flag works with Developer Mode. The call does not use
# cmd /c mklink, because cmd expands %NAME% inside a quoted path.
# A failed Add-Type stops only a relative link.
function New-RelativeLink([string]$Src, [string]$Dst, [string]$Text) {
    # 0x2 allows an unprivileged create. 0x1 marks a directory link.
    $flags = 0x2
    if (Test-Path -LiteralPath $Src -PathType Container) { $flags = $flags -bor 0x1 }
    $path = Normalize-Path $Dst
    try {
        $code = Invoke-CreateSymbolicLink $path $Text $flags
        if ($code -eq 0) { return $true }
        $build = Get-WindowsBuild
        $text = Get-LinkErrorText $code $build
        # A build before 15063 rejects the flag 0x2 with error 87, even in an
        # admin shell. One retry without it keeps the directory bit 0x1, so an
        # admin shell on such a build still makes the link.
        if ($code -eq 87) {
            $retry = Invoke-CreateSymbolicLink $path $Text ($flags -band (-bnot 0x2))
            if ($retry -eq 0) { return $true }
            $text += ". The retry without the flag 0x2 failed: $(Get-LinkErrorText $retry $build)"
        }
    } catch {
        Write-Host "  note: cannot load CreateSymbolicLink: $($_.Exception.Message)"
        return $false
    }
    Write-Host "  note: CreateSymbolicLinkW failed for ${Dst}: $text"
    return $false
}

# Remove $Path when it is a link. Leave a real file or directory in place.
function Remove-IfLink([string]$Path) {
    $item = Get-Item -LiteralPath $Path -Force -ErrorAction SilentlyContinue
    if ($item -and $item.LinkType) { $item.Delete() }
}

# Symlink first. On failure (no Developer Mode, no admin): junction for a
# directory, plain copy for a file. Print which fallback was used.
# A relative link has no fallback, because a junction is always absolute and a
# copy adds a real file. A probe link next to $Dst shows first that the create
# works, so a failed create never removes the old link. A killed run with the
# same PID can leave a link at the probe name, so the probe removes it first.
# The finally block removes the probe when Ctrl-C stops the run.
function Make-Link([string]$Src, [string]$Dst) {
    $link = Get-LinkText $Src (Split-Path -Parent $Dst)
    $want = $link.Text
    if (Test-LinkCorrect $Src $Dst $link) { Write-Host "  link already correct: $Dst"; return }
    $relative = $want -ne $Src
    $fail = "cannot create the relative link $Dst -> $want. Turn on Developer Mode or use an admin shell"
    if ($relative -and -not $DryRun) {
        Ensure-ParentDir $Dst
        $probe = Join-Path (Split-Path -Parent $Dst) (".{0}.probe.{1}" -f (Split-Path -Leaf $Dst), $PID)
        $ok = $false
        try {
            Remove-IfLink $probe
            $ok = New-RelativeLink $Src $probe $want
        } finally {
            Remove-IfLink $probe
        }
        if (-not $ok) { Add-Failure $fail; return }
    }
    Backup-IfReal $Dst
    if ($DryRun) { Write-Host "  [dry] link $Dst -> $want"; return }
    Ensure-ParentDir $Dst
    if ($relative) {
        if (New-RelativeLink $Src $Dst $want) { Write-Host "  link $Dst -> $want" } else { Add-Failure $fail }
        return
    }
    try {
        New-Item -ItemType SymbolicLink -Path $Dst -Target $Src -ErrorAction Stop | Out-Null
        Write-Host "  link $Dst -> $Src"
    } catch {
        if (Test-Path -LiteralPath $Src -PathType Container) {
            New-Item -ItemType Junction -Path $Dst -Target $Src | Out-Null
            Write-Host "  junction (fallback) $Dst -> $Src"
        } else {
            Copy-Item -LiteralPath $Src -Destination $Dst
            Write-Host "  copy (fallback) $Dst"
        }
    }
}

# True when $Dst is an existing regular non-link file with exact bytes $Bytes.
function Test-SameBytes([string]$Dst, [byte[]]$Bytes) {
    $item = Get-Item -LiteralPath $Dst -Force -ErrorAction SilentlyContinue
    if (-not $item -or $item.PSIsContainer -or $item.LinkType) { return $false }
    $cur = [System.IO.File]::ReadAllBytes($item.FullName)
    if ($null -eq $cur) { $cur = [byte[]]@() }
    if ($null -eq $Bytes) { $Bytes = [byte[]]@() }
    if ($cur.Length -ne $Bytes.Length) { return $false }
    for ($i = 0; $i -lt $Bytes.Length; $i++) {
        if ($cur[$i] -ne $Bytes[$i]) { return $false }
    }
    return $true
}

# Substitute {{key}} placeholders from the answers into the destination.
function Render-Template([string]$Src, [string]$Dst, [hashtable]$Answers) {
    $text = [System.IO.File]::ReadAllText((Resolve-Path -LiteralPath $Src).Path, $Utf8NoBom)
    # String.Replace is literal, so values with \, & or | need no escaping here.
    foreach ($k in $Answers.Keys) {
        $text = $text.Replace("{{$k}}", $Answers[$k])
    }
    $left = @([regex]::Matches($text, '\{\{[^}]*\}\}') | ForEach-Object { $_.Value } | Sort-Object -Unique)
    if ($left.Count -gt 0) { throw "unresolved placeholder(s) in ${Src}: $($left -join ' ')" }
    $bytes = $Utf8NoBom.GetBytes($text)
    if (Test-SameBytes $Dst $bytes) { Write-Host "  unchanged $Dst"; return }
    Backup-IfReal $Dst
    if ($DryRun) { Write-Host "  [dry] render $Dst"; return }
    Ensure-ParentDir $Dst
    $absDst = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($Dst)
    [System.IO.File]::WriteAllBytes($absDst, $bytes)
    Write-Host "  rendered $Dst"
}

function Install-File([string]$Src, [string]$Dst, [hashtable]$Answers) {
    if ($Src.EndsWith(".tmpl")) {
        Render-Template $Src ($Dst -replace '\.tmpl$', '') $Answers
    } else {
        $srcPath = (Resolve-Path -LiteralPath $Src).Path
        $bytes = [System.IO.File]::ReadAllBytes($srcPath)
        if (Test-SameBytes $Dst $bytes) { Write-Host "  unchanged $Dst"; return }
        Backup-IfReal $Dst
        if ($DryRun) { Write-Host "  [dry] copy $Dst"; return }
        Ensure-ParentDir $Dst
        Copy-Item -LiteralPath $Src -Destination $Dst
        Write-Host "  copy $Dst"
    }
}

# Return the first link (symbolic link or junction) among the target dir and the
# directories a component writes under it, or $null. A write through a linked
# directory lands in another tree, and Backup-IfReal leaves its backups there.
function Find-LinkUnder([string]$Base, [string]$SrcDir, $Files) {
    $item = Get-Item -LiteralPath $Base -Force -ErrorAction SilentlyContinue
    if ($item -and $item.LinkType) { return $Base }
    foreach ($f in $Files) {
        $rel = Split-Path -Parent ($f.FullName.Substring($SrcDir.Length).TrimStart('\', '/'))
        if (-not $rel) { continue }
        $dir = $Base
        foreach ($part in ($rel -split '[\\/]')) {
            if (-not $part) { continue }
            $dir = Join-Path $dir $part
            $item = Get-Item -LiteralPath $dir -Force -ErrorAction SilentlyContinue
            if ($item -and $item.LinkType) { return $dir }
        }
    }
    return $null
}

function Run-Component([string]$ConfPath, [hashtable]$Answers) {
    $m = Read-FlatFile $ConfPath "="
    Write-Host "== $($m.name)"
    if ($m.type -eq "external") {
        # TODO: port the type=external handler from setup.sh. It clones repo=
        # into clone_to=, then runs run= (method=script) or stow (method=stow).
        # stow has no Windows equivalent, so the port needs a link strategy.
        # Until then this guard stops the install branch from copying the repo.
        Write-Host "  type=external is not supported on Windows yet, skipped"
        Write-Host "  install it by hand: git clone https://github.com/$($m.repo) $(Expand-Home $m.clone_to)"
        return
    }
    $srcDir = (Join-Path $RepoDir $m.source).TrimEnd('\', '/')
    $tgtDir = Expand-Home $m.target
    if (-not (Test-Path -LiteralPath $srcDir)) {
        Write-Host "  source missing, skipped: $($m.source)"; return
    }
    if ($m.type -eq "link_children") {
        $children = Get-ChildItem -LiteralPath $srcDir
        if (-not $children) { Write-Host "  nothing to link in $($m.source)"; return }
        foreach ($child in $children) {
            Make-Link $child.FullName (Join-Path $tgtDir $child.Name)
        }
    } else {
        # Copy every file except README.md, anything under tests/, and Python caches.
        # The test reads the path relative to the source dir, so a hub that sits
        # under a tests directory still installs.
        $files = Get-ChildItem -LiteralPath $srcDir -Recurse -File |
            Where-Object {
                $rel = "/" + $_.FullName.Substring($srcDir.Length).TrimStart('\', '/')
                $_.Name -ne "README.md" -and $_.Extension -ne ".pyc" -and
                $rel -notmatch '[\\/](tests|__pycache__)[\\/]'
            }
        if (-not $files) {
            Write-Host "  nothing installable yet (scaffold), skipped"; return
        }
        $link = Find-LinkUnder $tgtDir $srcDir $files
        if ($link) {
            if ($Force) {
                Write-Host "  -Force: writing through the link $link"
            } else {
                Write-Host "  target resolves elsewhere, skipped. Use -Force: $link"
                $script:Skipped += $m.name
                return
            }
        }
        foreach ($f in $files) {
            $rel = $f.FullName.Substring($srcDir.Length).TrimStart('\', '/')
            Install-File $f.FullName (Join-Path $tgtDir $rel) $Answers
        }
    }
}

# Simple checkbox picker: toggle by number, a = all, empty line = confirm.
function Pick-Components([string[]]$Names, [hashtable]$Descriptions = @{}) {
    $sel = New-Object System.Collections.ArrayList
    while ($true) {
        Write-Host "`nComponents:"
        for ($i = 0; $i -lt $Names.Count; $i++) {
            $mark = if ($sel.Contains($i)) { "x" } else { " " }
            $name = $Names[$i]
            $desc = $Descriptions[$name]
            if ($desc) {
                Write-Host ("  [{0}] {1,2}) {2,-20}  {3}" -f $mark, ($i + 1), $name, $desc)
            } else {
                Write-Host ("  [{0}] {1,2}) {2}" -f $mark, ($i + 1), $name)
            }
        }
        $line = Read-Host "Toggle number, a = all, enter = confirm"
        if ($line -eq "") { break }
        if ($line -eq "a") {
            $sel.Clear()
            0..($Names.Count - 1) | ForEach-Object { [void]$sel.Add($_) }
        } elseif ($line -match '^\d+$') {
            $idx = [int]$line - 1
            if ($idx -ge 0 -and $idx -lt $Names.Count) {
                if ($sel.Contains($idx)) { $sel.Remove($idx) } else { [void]$sel.Add($idx) }
            }
        }
    }
    return @($sel | ForEach-Object { $Names[$_] })
}

# Prompt for every variable documented in the example answers file.
function Prompt-Variables {
    $defaults = Read-FlatFile $ExampleAnswers ":"
    $answers = @{}
    foreach ($k in $defaults.Keys) {
        if ($k -eq "components") { continue }
        $v = Read-Host "$k [$($defaults[$k])]"
        if ($v -eq "") { $v = $defaults[$k] }
        $answers[$k] = $v
    }
    return $answers
}

# Main.
# A dot-source, such as the Pester tests, loads the functions and stops here.
if ($MyInvocation.InvocationName -eq '.') { return }

$confs = Get-ChildItem -LiteralPath $ComponentsDir -Filter *.conf | Sort-Object Name
$allNames = @()
$allDescs = @{}
foreach ($conf in $confs) {
    $meta = Read-FlatFile $conf.FullName "="
    $allNames += $meta.name
    if ($meta.desc) { $allDescs[$meta.name] = $meta.desc }
}

if ($AnswersFile -ne "") {
    if (-not (Test-Path -LiteralPath $AnswersFile)) { throw "profile not found: $AnswersFile" }
    $answers = Read-FlatFile $AnswersFile ":"
    if (-not $answers.ContainsKey("components")) { throw "profile has no components: line" }
    $selected = @($answers.components -split "," | ForEach-Object { $_.Trim() } | Where-Object { $_ })
    $unknown = @($selected | Where-Object { $allNames -notcontains $_ })
    if ($unknown.Count -gt 0) {
        throw "unknown component(s) in profile: $($unknown -join ', ')"
    }
} else {
    $selected = Pick-Components $allNames $allDescs
    if (-not $selected) { Write-Host "nothing selected, exiting"; exit 0 }
    $answers = Prompt-Variables
}

Write-Host ""
foreach ($conf in $confs) {
    $name = (Read-FlatFile $conf.FullName "=").name
    if ($selected -contains $name) { Run-Component $conf.FullName $answers }
}
if ($script:Skipped.Count -gt 0) {
    $names = $script:Skipped -join ", "
    Write-Host "`nWARNING: $($script:Skipped.Count) components skipped, because the target resolves elsewhere: $names"
    Write-Host "Rerun with -Force to write through the link."
}
if ($script:Failures -gt 0) {
    Write-Host "`ndone with $($script:Failures) failure(s). Read the FAILED lines above."
    exit 1
}
Write-Host "`ndone."
exit 0
