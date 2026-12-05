# Developer build: see DEVELOPING.md. Runs: python scripts/dev.py start
$py = if (Get-Command py -ErrorAction SilentlyContinue) { "py" } else { "python" }
& $py "$PSScriptRoot\dev.py" start @args
exit $LASTEXITCODE
