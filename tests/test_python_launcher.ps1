# Run in a child scope so mocks cannot affect later launches.
& {
  $ErrorActionPreference = 'Stop'
  . (Join-Path $PSScriptRoot '../tools/resolve-python.ps1')
  function Get-Command { param($Name, $CommandType, [switch]$All, $ErrorAction) }
  function Test-Path { param($LiteralPath, $PathType) return $true }
  function Test-TokenLensInterpreter($Path, $Module) {
    return ($Module -eq $expectedModule -and (Split-Path -Leaf $Path) -in $working)
  }
  $expectedModule = 'sqlite3'
  $working = 'python.exe', 'pythonw.exe'
  if ((Split-Path -Leaf (Resolve-TokenLensInterpreter)) -ne 'python.exe') { throw 'Server preference' }
  $working = 'pythonw.exe'
  if ((Split-Path -Leaf (Resolve-TokenLensInterpreter)) -ne 'pythonw.exe') { throw 'Server fallback' }
  $expectedModule = 'tkinter'
  $working = 'python.exe'
  if ((Split-Path -Leaf (Resolve-TokenLensInterpreter -Mini)) -ne 'python.exe') { throw 'Mini fallback' }
  $working = @()
  try {
    Resolve-TokenLensInterpreter -Mini
    throw 'Accepted a broken interpreter'
  } catch {
    if ($_.Exception.Message -notlike 'No working *tkinter*') { throw }
  }
  'Interpreter selection checks passed'
}
