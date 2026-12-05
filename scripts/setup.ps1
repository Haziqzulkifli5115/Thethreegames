# Developer build: see DEVELOPING.md. Runs: python scripts/dev.py setup
$py = if (Get-Command py -ErrorAction SilentlyContinue) { "py" } else { "python" }
& $py "$PSScriptRoot\dev.py" setup @args
exit $LASTEXITCODE
