$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

$pythonExecutable = "python"
if ($env:VIRTUAL_ENV) {
    $activePython = Join-Path $env:VIRTUAL_ENV "Scripts\python.exe"
    if (Test-Path -LiteralPath $activePython) {
        $pythonExecutable = $activePython
    }
} else {
    foreach ($environmentName in @(".venv-1", ".venv")) {
        $candidate = Join-Path $PSScriptRoot "$environmentName\Scripts\python.exe"
        if (Test-Path -LiteralPath $candidate) {
            $pythonExecutable = $candidate
            break
        }
    }
}

Write-Host "Preparing local AI dependencies..."
& $pythonExecutable -m pip install -r requirements-local-ai.txt
if ($LASTEXITCODE -ne 0) {
    throw "Could not install local AI dependencies."
}

$env:TRANSFORMERS_ENABLED = "true"
if (-not $env:TRANSFORMERS_MODEL) {
    $env:TRANSFORMERS_MODEL = "Qwen/Qwen3-0.6B"
}

Write-Host "Starting Nalanda AI prototype with $env:TRANSFORMERS_MODEL"
& $pythonExecutable -m streamlit run app.py
exit $LASTEXITCODE
