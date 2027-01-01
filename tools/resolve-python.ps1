function Test-TokenLensInterpreter([string]$Path, [string]$Module) {
  $probe = New-Object System.Diagnostics.Process
  try {
    $probe.StartInfo.FileName = $Path
    $probe.StartInfo.Arguments = "-I -c `"import $Module, os, sys; raise SystemExit(42 if os.path.isfile(sys.executable) else 1)`""
    $probe.StartInfo.UseShellExecute = $false
    $probe.StartInfo.CreateNoWindow = $true
    $probe.StartInfo.RedirectStandardError = $true
    [void]$probe.Start()
    if (-not $probe.WaitForExit(5000)) {
      $probe.Kill()
      return $false
    }
    # A launcher may exit successfully without running the supplied code.
    return $probe.ExitCode -eq 42
  } catch {
    return $false
  } finally {
    $probe.Dispose()
  }
}

function Resolve-TokenLensInterpreter([switch]$Mini, [string]$ServerPath) {
  $names = 'python.exe', 'pythonw.exe'
  $module = 'sqlite3'
  if ($Mini) {
    $names = 'pythonw.exe', 'python.exe'
    $module = 'tkinter'
  }
  $checked = @{}
  foreach ($name in $names) {
    $paths = @(
      if ($ServerPath) { Join-Path (Split-Path -Parent $ServerPath) $name }
      Join-Path $env:USERPROFILE ".codex\bin\$name"
      Get-Command $name -CommandType Application -All -ErrorAction SilentlyContinue |
        ForEach-Object { $_.Source }
    )
    foreach ($path in $paths) {
      if ($checked[$path] -or $path -like '*\Microsoft\WindowsApps\*') { continue }
      $checked[$path] = $true
      if ((Test-Path -LiteralPath $path -PathType Leaf) -and (Test-TokenLensInterpreter $path $module)) {
        return $path
      }
    }
  }
  throw "No working python.exe or pythonw.exe with $module found in .codex\bin or PATH."
}
