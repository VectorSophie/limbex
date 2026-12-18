<#
Build, package and smoke-test limbex on Windows: the same steps on a developer machine and in CI.

  powershell -ExecutionPolicy Bypass -File packaging\windows\build.ps1 [-Check] [-SkipTests]

-Check only reports which tools are present. Nothing is installed: missing tools are listed with the winget line
that installs them. Needs Python 3.12 (build host only: the package carries its own embeddable CPython), CMake, and
Visual Studio 2022 Build Tools with the C++ workload. Writes dist\limbex-<version>-win64.zip.
#>
param([switch]$Check, [switch]$SkipTests)
$ErrorActionPreference = "Stop"
$Root = Resolve-Path (Join-Path $PSScriptRoot "..\..")
Set-Location $Root

function Find-Tool($name, $probe) { try { $v = & $probe 2>$null; if ($LASTEXITCODE -eq 0 -and $v) { return ($v | Select-Object -First 1) } } catch {} return $null }
$vswhere = "${env:ProgramFiles(x86)}\Microsoft Visual Studio\Installer\vswhere.exe"
(Get-Process -Id $PID).PriorityClass = "BelowNormal"  # builds run under someone using the machine; children inherit it
if (-not (Get-Command cmake -ErrorAction SilentlyContinue) -and (Test-Path $vswhere)) {  # VS Build Tools bundle CMake + Ninja
  $vsi = & $vswhere -latest -products * -property installationPath
  $bin = Join-Path $vsi "Common7\IDE\CommonExtensions\Microsoft\CMake\CMake\bin"
  if (Test-Path "$bin\cmake.exe") { $env:PATH = "$bin;$env:PATH" }
}
$script:PyCmd = $null; $script:PyVer = $null
foreach ($c in "python", "py -3.12") {  # setup-python in CI isn't registered with the py launcher; a dev box may be
  $exe, $rest = $c -split " "
  $v = Find-Tool python { & $exe $rest -c "import sys; print(sys.version.split()[0])" }
  if ($v -like "3.12.*") { $script:PyCmd = $c -split " "; $script:PyVer = $v; break }
}
$tools = [ordered]@{
  "Python 3.12" = @($script:PyVer, "winget install -e --id Python.Python.3.12")
  "CMake"       = @((Find-Tool cmake { cmake --version }), "winget install -e --id Kitware.CMake")
  "VS C++ tools" = @($(if (Test-Path $vswhere) { & $vswhere -latest -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath }), 'winget install -e --id Microsoft.VisualStudio.2022.BuildTools --override "--quiet --wait --add Microsoft.VisualStudio.Workload.VCTools --includeRecommended"')
  "Git (optional)" = @((Find-Tool git { git --version }), "winget install -e --id Git.Git")
}
$missing = @()
foreach ($k in $tools.Keys) {
  $found, $install = $tools[$k]
  if ($found) { Write-Host ("  ok       {0,-15} {1}" -f $k, $found) }
  else { Write-Host ("  MISSING  {0,-15} {1}" -f $k, $install); if ($k -notlike "*optional*") { $missing += $k } }
}
if ($Check) { exit ($missing.Count -gt 0) }
if ($missing) { throw "missing: $($missing -join ', ') (install lines above)" }
$py = { $exe, $rest = $script:PyCmd; & $exe $rest @args }

if (-not $SkipTests) {
  & $py -m venv .venv-win; .\.venv-win\Scripts\python -m pip install -q -e . pytest "setuptools>=61"
  .\.venv-win\Scripts\python -m pytest -q tests; if ($LASTEXITCODE) { throw "unit tests failed" }
}

# Non-editable install in a fresh venv, run from outside the checkout: an editable install hides modules the wheel drops
$W = Join-Path $env:TEMP "limbex-wheel"; Remove-Item -Recurse -Force $W -ErrorAction SilentlyContinue
& $py -m pip wheel --no-deps -q -w "$W\whl" .; if ($LASTEXITCODE) { throw "wheel build failed" }
& $py -m venv "$W\env"
& "$W\env\Scripts\python" -m pip install -q (Get-Item "$W\whl\limbex-*.whl").FullName; if ($LASTEXITCODE) { throw "wheel install failed" }
Push-Location $W
try {
  & "$W\env\Scripts\python" -I (Join-Path $Root "packaging\smoke.py") "$W\env\Scripts\python.exe" --require-vgmstream=no
  if ($LASTEXITCODE) { throw "smoke failed on the wheel install" }
  & "$W\env\Scripts\limbex.exe" --help | Out-Null; if ($LASTEXITCODE) { throw "CLI failed on the wheel install" }
  & "$W\env\Scripts\python" -I -c "from limbex import curated; assert curated.load('identity', '10115')['actions']['S3']"
  if ($LASTEXITCODE) { throw "curated labels missing from the wheel install" }
} finally { Pop-Location }

cmake -S app -B build/app; if ($LASTEXITCODE) { throw "cmake configure failed" }
cmake --build build/app --config Release; if ($LASTEXITCODE) { throw "build failed" }

# Microsoft's VC++ runtime, app-local, only if Authenticode says Microsoft signed it
$vs = & $vswhere -latest -products * -property installationPath
$crt = Get-ChildItem "$vs\VC\Redist\MSVC\*\x64\Microsoft.VC*.CRT" -Directory | Sort-Object FullName | Select-Object -Last 1
if (-not $crt) { throw "no VC++ redistributable folder under $vs" }
foreach ($f in Get-ChildItem $crt.FullName -Filter *.dll) {
  $sig = Get-AuthenticodeSignature $f.FullName
  if ($sig.Status -ne "Valid" -or $sig.SignerCertificate.Subject -notmatch "O=Microsoft Corporation") { throw "$($f.Name): not a valid Microsoft signature ($($sig.Status))" }
}
& $py -I packaging/build.py --target win64 --exe build/app/Release/limbex.exe --vcredist $crt.FullName
if ($LASTEXITCODE) { throw "package failed" }
$zip = (Get-Item dist/limbex-*-win64.zip | Sort-Object LastWriteTime | Select-Object -Last 1).FullName

# Smoke: unpack under Korean and Japanese folder names, no Python on PATH, fresh app data each time
$tmp = if ($env:RUNNER_TEMP) { $env:RUNNER_TEMP } else { $env:TEMP }
# Korean and Japanese folder names, from code points: Windows PowerShell 5 reads a BOM-less script in the ANSI code page
$names = @(-join [char[]](0xD55C, 0xAE00, 0x20, 0xACBD, 0xB85C), -join [char[]](0x65E5, 0x672C, 0x8A9E, 0x20, 0x30D1, 0x30B9))
foreach ($dir in $names) {
  $D = Join-Path $tmp "limbex-smoke\$dir"; Remove-Item -Recurse -Force $D -ErrorAction SilentlyContinue
  $A = Join-Path $tmp "limbex-smoke\app-data-$($dir.GetHashCode())"; Remove-Item -Recurse -Force $A -ErrorAction SilentlyContinue
  New-Item -ItemType Directory -Force $D, $A | Out-Null
  Expand-Archive $zip -DestinationPath $D
  $P = (Get-ChildItem $D -Directory -Filter "limbex-*-win64").FullName
  $env:LIMBEX_APPDIR = $A
  $oldPath = $env:PATH; $env:PATH = "$env:SystemRoot\System32;$env:SystemRoot"  # no host Python, Git or tools
  Push-Location $tmp
  try {
    # GUI-subsystem exe: redirect to read its output; not -Wait (that waits on the whole tree, a leaked backend would hang)
    # $proc, not $p: PowerShell names are case-insensitive and $P is the package folder
    $proc = Start-Process (Join-Path $P "limbex.exe") -ArgumentList "--selftest" -PassThru -RedirectStandardOutput selftest.out -RedirectStandardError selftest.err
    $null = $proc.Handle  # without touching the handle before exit, ExitCode reads back empty
    if (-not $proc.WaitForExit(120000)) { taskkill /PID $proc.Id /T /F | Out-Null; Get-Content selftest.out, selftest.err; throw "selftest hung ($dir)" }
    Get-Content selftest.out, selftest.err
    if ($proc.ExitCode -ne 0) { throw "selftest failed in $dir ($($proc.ExitCode))" }
    & (Join-Path $P "runtime\python.exe") -I (Join-Path $Root "packaging\smoke.py") (Join-Path $P "runtime\python.exe")
    if ($LASTEXITCODE) { throw "smoke failed in $dir" }
  } finally { Pop-Location; $env:PATH = $oldPath }
  Start-Sleep 2
  $left = Get-Process -ErrorAction SilentlyContinue | Where-Object { $_.Path -like "$P*" }
  if ($left) { $left | Format-Table Id, Path; throw "processes from the package still running ($dir)" }
  Write-Host "smoke ok: $dir"
}
Write-Host "built $zip"
