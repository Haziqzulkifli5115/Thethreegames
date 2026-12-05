# Developer build: see DEVELOPING.md. Runs: python scripts/dev.py stop
$py = if (Get-Command py -ErrorAction SilentlyContinue) { "py" } else { "python" }
& $py "$PSScriptRoot\dev.py" stop @args
exit $LASTEXITCODE
