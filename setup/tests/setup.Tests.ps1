# Pester 5 tests for setup.ps1. CI runs them on Windows PowerShell 5.1 and
# PowerShell 7 (see .github/workflows/ci-hub.yml). They cover the link cases of
# issue #83 and the CreateSymbolicLinkW error text of issue #107.
# This file stays ASCII. Windows PowerShell 5.1 reads a .ps1 with no BOM in
# the ANSI code page, so the non-ASCII name comes from a char code.

BeforeAll {
    . (Join-Path $PSScriptRoot '..\setup.ps1')
    $ErrorActionPreference = 'Stop'

    # Make a temp root with a git work tree named $Name inside it.
    function New-TestTree([string]$Name = 'tree') {
        $root = Join-Path ([System.IO.Path]::GetTempPath()) ('agk-' + [guid]::NewGuid().ToString('N').Substring(0, 8))
        $tree = Join-Path $root $Name
        New-Item -ItemType Directory -Path $tree -Force | Out-Null
        git -C $tree init -q | Out-Null
        return @{ Root = $root; Tree = $tree }
    }

    # Make a source directory with a marker file, and return its path.
    function New-Source([string]$Path) {
        New-Item -ItemType Directory -Path $Path -Force | Out-Null
        Set-Content -LiteralPath (Join-Path $Path 'marker.txt') -Value 'ok'
        return $Path
    }

    # Return the target text of the link at $Path.
    function Get-LinkTarget([string]$Path) {
        $item = Get-Item -LiteralPath $Path -Force
        return [string]@($item.Target)[0]
    }

    # Assert a relative symlink at $Dst that reaches the marker of the source.
    function Assert-RelativeLink([string]$Dst) {
        $item = Get-Item -LiteralPath $Dst -Force
        $item.LinkType | Should -Be 'SymbolicLink'
        $text = Get-LinkTarget $Dst
        [System.IO.Path]::IsPathRooted($text) | Should -BeFalse
        Get-Content -LiteralPath (Join-Path $Dst 'marker.txt') | Should -Be 'ok'
        return $text
    }

    # Delete each link under $Dir. The walk never enters a link, because
    # Get-ChildItem -Recurse on Windows PowerShell 5.1 follows links and can
    # reach one link twice.
    function Remove-LinksUnder([string]$Dir) {
        foreach ($item in @(Get-ChildItem -LiteralPath $Dir -Force -ErrorAction SilentlyContinue)) {
            if ($item.Attributes -band [System.IO.FileAttributes]::ReparsePoint) {
                $item.Delete()
            } elseif ($item.PSIsContainer) {
                Remove-LinksUnder $item.FullName
            }
        }
    }

    function Remove-TestRoot([string]$Root) {
        if (-not (Test-Path -LiteralPath $Root)) { return }
        # Remove links first, so the delete never walks into a link target.
        Remove-LinksUnder $Root
        Remove-Item -LiteralPath $Root -Recurse -Force
    }
}

Describe 'Make-Link inside a git work tree' {
    BeforeEach {
        $t = New-TestTree
        $script:Failures = 0
    }
    AfterEach {
        Remove-TestRoot $t.Root
    }

    It 'makes a relative link' {
        $src = New-Source (Join-Path $t.Tree 'vault\skills\demo')
        $dst = Join-Path $t.Tree 'home\.claude\skills\demo'
        Make-Link $src $dst
        $script:Failures | Should -Be 0
        Assert-RelativeLink $dst | Should -Be '..\..\..\vault\skills\demo'
    }

    It 'removes a stale probe link and leaves no probe behind' {
        $src = New-Source (Join-Path $t.Tree 'vault\skills\demo')
        $home2 = Join-Path $t.Tree 'home'
        New-Item -ItemType Directory -Path $home2 -Force | Out-Null
        $probe = Join-Path $home2 (".demo.probe.{0}" -f $PID)
        New-Item -ItemType Junction -Path $probe -Target $src | Out-Null
        $dst = Join-Path $home2 'demo'
        Make-Link $src $dst
        $script:Failures | Should -Be 0
        Assert-RelativeLink $dst | Out-Null
        Get-Item -LiteralPath $probe -Force -ErrorAction SilentlyContinue | Should -BeNullOrEmpty
    }

    It 'keeps a %PATH% segment literal' {
        $src = New-Source (Join-Path $t.Tree 'vault\%PATH%\demo')
        $dst = Join-Path $t.Tree 'home\demo'
        Make-Link $src $dst
        $script:Failures | Should -Be 0
        Assert-RelativeLink $dst | Should -Be '..\vault\%PATH%\demo'
    }

    It 'keeps a non-ASCII segment' {
        $name = 'caf' + [char]0x00E9
        $src = New-Source (Join-Path $t.Tree "vault\$name\demo")
        $dst = Join-Path $t.Tree 'home\demo'
        Make-Link $src $dst
        $script:Failures | Should -Be 0
        Assert-RelativeLink $dst | Should -Be "..\vault\$name\demo"
    }

    It 'reads the right path with GIT_TRACE=1' {
        $src = New-Source (Join-Path $t.Tree 'vault\demo')
        $dst = Join-Path $t.Tree 'home\demo'
        $old = $env:GIT_TRACE
        try {
            $env:GIT_TRACE = '1'
            Make-Link $src $dst
        } finally {
            $env:GIT_TRACE = $old
        }
        $script:Failures | Should -Be 0
        Assert-RelativeLink $dst | Should -Be '..\vault\demo'
    }

    It 'finds the tree for a source through a junction' {
        $real = New-Source (Join-Path $t.Tree 'vault\demo')
        $alias = Join-Path $t.Root 'alias'
        New-Item -ItemType Junction -Path $alias -Target (Join-Path $t.Tree 'vault') | Out-Null
        $dst = Join-Path $t.Tree 'home\demo'
        Make-Link (Join-Path $alias 'demo') $dst
        $script:Failures | Should -Be 0
        Assert-RelativeLink $dst | Should -Be '..\vault\demo'
    }

    It 'finds the tree for a source through a symlink' {
        New-Source (Join-Path $t.Tree 'vault\demo') | Out-Null
        $alias = Join-Path $t.Root 'alias'
        # New-Item needs admin rights for a symlink on Windows PowerShell 5.1.
        # The native call also works with Developer Mode. 0x3 is a directory
        # link with the unprivileged flag.
        Invoke-CreateSymbolicLink $alias (Join-Path $t.Tree 'vault') 0x3 | Should -Be 0
        $dst = Join-Path $t.Tree 'home\demo'
        Make-Link (Join-Path $alias 'demo') $dst
        $script:Failures | Should -Be 0
        Assert-RelativeLink $dst | Should -Be '..\vault\demo'
    }

    It 'leaves a correct link in place' {
        $src = New-Source (Join-Path $t.Tree 'vault\demo')
        $dst = Join-Path $t.Tree 'home\demo'
        Make-Link $src $dst
        $before = (Get-Item -LiteralPath $dst -Force).CreationTimeUtc
        Make-Link $src $dst
        (Get-Item -LiteralPath $dst -Force).CreationTimeUtc | Should -Be $before
    }
}

Describe 'Make-Link with a target outside a tree' {
    It 'gives an absolute link' {
        $t = New-TestTree
        try {
            $src = New-Source (Join-Path $t.Tree 'vault\demo')
            $outside = Join-Path $t.Root 'outside'
            New-Item -ItemType Directory -Path $outside -Force | Out-Null
            (Get-LinkText $src $outside).Text | Should -Be $src
            $script:Failures = 0
            $dst = Join-Path $outside 'demo'
            Make-Link $src $dst
            $script:Failures | Should -Be 0
            Get-Content -LiteralPath (Join-Path $dst 'marker.txt') | Should -Be 'ok'
            [System.IO.Path]::IsPathRooted((Get-LinkTarget $dst)) | Should -BeTrue
        } finally {
            Remove-TestRoot $t.Root
        }
    }
}

Describe 'CreateSymbolicLinkW errors' {
    BeforeEach {
        $script:logged = @()
        Mock Write-Host { $script:logged += [string]$Object }
    }

    It 'logs the error code and its message' {
        Mock Invoke-CreateSymbolicLink { 5 }
        Mock Get-WindowsBuild { 22631 }
        New-RelativeLink 'C:\nowhere\src' 'C:\nowhere\dst' '..\src' | Should -BeFalse
        $line = $script:logged -join "`n"
        $line | Should -Match 'CreateSymbolicLinkW failed for C:\\nowhere\\dst: error 5: \S'
        $line | Should -Not -Match 'does not support'
    }

    It 'explains error 87 on a build before 1703' {
        Mock Invoke-CreateSymbolicLink { 87 }
        Mock Get-WindowsBuild { 14393 }
        New-RelativeLink 'C:\nowhere\src' 'C:\nowhere\dst' '..\src' | Should -BeFalse
        $line = $script:logged -join "`n"
        $line | Should -Match 'error 87: '
        $line | Should -Match 'Windows build 14393 does not support the unprivileged symlink flag 0x2, so Developer Mode does not help'
        $line | Should -Match 'build 15063'
    }

    It 'retries error 87 once without the flag 0x2 and keeps the directory bit' {
        Mock Invoke-CreateSymbolicLink { if ($Flags -band 0x2) { 87 } else { 0 } }
        Mock Get-WindowsBuild { 14393 }
        $t = New-TestTree
        try {
            $src = New-Source (Join-Path $t.Tree 'vault\demo')
            New-RelativeLink $src (Join-Path $t.Tree 'home\demo') '..\vault\demo' | Should -BeTrue
            Should -Invoke Invoke-CreateSymbolicLink -Times 1 -Exactly -ParameterFilter { $Flags -eq 0x3 }
            Should -Invoke Invoke-CreateSymbolicLink -Times 1 -Exactly -ParameterFilter { $Flags -eq 0x1 }
            $script:logged | Should -BeNullOrEmpty
        } finally {
            Remove-TestRoot $t.Root
        }
    }

    It 'logs both errors when the retry also fails' {
        Mock Invoke-CreateSymbolicLink { if ($Flags -band 0x2) { 87 } else { 1314 } }
        Mock Get-WindowsBuild { 14393 }
        New-RelativeLink 'C:\nowhere\src' 'C:\nowhere\dst' '..\src' | Should -BeFalse
        Should -Invoke Invoke-CreateSymbolicLink -Times 1 -Exactly -ParameterFilter { $Flags -eq 0x0 }
        $line = $script:logged -join "`n"
        $line | Should -Match 'error 87: '
        $line | Should -Match 'Developer Mode needs Windows 10 1703 \(build 15063\)'
        $line | Should -Match 'retry without the flag 0x2 failed: error 1314: \S'
    }

    It 'does not retry another error' {
        Mock Invoke-CreateSymbolicLink { 5 }
        Mock Get-WindowsBuild { 22631 }
        New-RelativeLink 'C:\nowhere\src' 'C:\nowhere\dst' '..\src' | Should -BeFalse
        Should -Invoke Invoke-CreateSymbolicLink -Times 1 -Exactly
    }

    It 'reads the real error code from the native call' {
        $t = New-TestTree
        try {
            $src = New-Source (Join-Path $t.Tree 'vault\demo')
            # ERROR_ALREADY_EXISTS: the link path is a real directory.
            Invoke-CreateSymbolicLink $src '..\x' 0x3 | Should -Be 183
            New-RelativeLink $src $src '..\x' | Should -BeFalse
            ($script:logged -join "`n") | Should -Match 'error 183: \S'
        } finally {
            Remove-TestRoot $t.Root
        }
    }

    It 'gives no build note for error 87 on a new build' {
        Get-LinkErrorText 87 22631 | Should -Not -Match 'does not support'
        Get-LinkErrorText 87 0 | Should -Not -Match 'does not support'
    }

    It 'says when the call gives no error code' {
        Get-LinkErrorText -1 22631 | Should -Be 'no error code'
    }

    It 'counts a failed relative link as a failure' {
        Mock Invoke-CreateSymbolicLink { 87 }
        Mock Get-WindowsBuild { 14393 }
        $t = New-TestTree
        try {
            $src = New-Source (Join-Path $t.Tree 'vault\demo')
            $dst = Join-Path $t.Tree 'home\demo'
            $script:Failures = 0
            Make-Link $src $dst
            $script:Failures | Should -Be 1
            ($script:logged -join "`n") | Should -Match 'does not support the unprivileged symlink flag'
            Get-Item -LiteralPath $dst -Force -ErrorAction SilentlyContinue | Should -BeNullOrEmpty
        } finally {
            Remove-TestRoot $t.Root
        }
    }
}
