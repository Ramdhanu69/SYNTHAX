# Named tasks for SYNTHAX:  .\tasks.ps1 <task> [arguments passed on]
# Python: $env:SYNTHAX_PYTHON, else the .conda environment in %APPDATA%\mamba, else "python".

$tasks = [ordered]@{
    app      = @("-m", "synthax.app")
    test     = @("-m", "pytest", "-q")
    check    = @("scripts/final_check.py")
    doctor   = @("scripts/doctor.py")
    backup   = @("scripts/backup_artifacts.py")
    shortcut = @("scripts/make_shortcut.py")
}

$name = if ($args.Count) { [string]$args[0] } else { "" }
if (-not $tasks.Contains($name)) {
    $known = $tasks.Keys -join ", "
    if ($name) {
        Write-Host "Unknown task '$name'. Tasks: $known"
        exit 1
    }
    Write-Host "Usage: .\tasks.ps1 <task> [arguments]. Tasks: $known"
    exit 0
}

$python = $env:SYNTHAX_PYTHON
if (-not $python -and $env:APPDATA) {
    $conda = Join-Path $env:APPDATA "mamba\envs\.conda\python.exe"
    if (Test-Path $conda) { $python = $conda }
}
if (-not $python) { $python = "python" }

$command = $tasks[$name]
$rest = @($args | Select-Object -Skip 1)
Push-Location $PSScriptRoot
try {
    & $python @command @rest
    $code = $LASTEXITCODE
}
finally {
    Pop-Location
}
exit $code
