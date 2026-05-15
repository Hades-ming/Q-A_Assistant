$ErrorActionPreference = "Stop"

$ProjectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $ProjectRoot

if (Test-Path ".\.venv\Scripts\python.exe") {
    $Python = ".\.venv\Scripts\python.exe"
} else {
    $Python = "python"
}

& $Python -m py_compile ".\Q&A_Assistant.py" ".\qa_assistant\app.py" ".\qa_assistant\__init__.py" ".\qa_assistant\__main__.py"
& $Python -m unittest discover -s tests
