$ErrorActionPreference = 'Stop'
$Python = Get-Command python -ErrorAction SilentlyContinue
if (-not $Python) { throw 'Instala Python 3.11 o posterior y vuelve a intentar.' }
& $Python.Source "$PSScriptRoot\scripts\start.py" @args
exit $LASTEXITCODE
