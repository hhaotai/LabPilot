# Run from a checkout with the project venv, an installed Python or Codex's bundled runtime.
$ErrorActionPreference = 'Stop'
$interpreters = @(
    (Join-Path $PSScriptRoot '.venv\Scripts\python.exe'),
    (Join-Path $HOME '.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe')
)
$interpreter = $interpreters | Where-Object { Test-Path -LiteralPath $_ -PathType Leaf } | Select-Object -First 1
if (-not $interpreter) {
    $interpreter = (Get-Command python.exe -ErrorAction Stop).Source
}
if (-not $args.Count) { $args = @('demo') }
Push-Location -LiteralPath $PSScriptRoot
try {
    & $interpreter -X utf8 -m labpilot @args
    $result = $LASTEXITCODE
} finally {
    Pop-Location
}
exit $result
