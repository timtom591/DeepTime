# Rebuild Deep Work: run the tests, close the app gracefully (it saves any running
# session), build the exe, and relaunch it outside any sandbox via Explorer.
#   powershell -ExecutionPolicy Bypass -File build.ps1
$d = $PSScriptRoot
Set-Location $d

Write-Host "Running tests..."
python -m unittest discover -s tests -t . 2>&1 | Select-Object -Last 3
if ($LASTEXITCODE -ne 0) { Write-Host "Tests failed - not rebuilding."; exit 1 }

# Ask the app to close (it saves a running session), then wait for it to actually exit.
if (Get-Process DeepWork -ErrorAction SilentlyContinue) {
    taskkill /IM DeepWork.exe 2>$null | Out-Null
    $waited = 0
    while ((Get-Process DeepWork -ErrorAction SilentlyContinue) -and $waited -lt 20) { Start-Sleep -Seconds 1; $waited++ }
    if (Get-Process DeepWork -ErrorAction SilentlyContinue) {
        Write-Host "Deep Work is still open (maybe a dialog is waiting). Close it, then run build.ps1 again."
        exit 1
    }
    Start-Sleep -Seconds 1   # let Windows release the exe file
}

Write-Host "Building..."
python -m PyInstaller --noconfirm --onedir --noconsole --name DeepWork --icon "$d\deepwork.ico" `
    --exclude-module numpy --exclude-module PIL --exclude-module pandas `
    --distpath "$d\app" --workpath "$d\build_tmp" --specpath "$d\build_tmp" "$d\run.py" 2>&1 | Out-Null
$ok = $LASTEXITCODE -eq 0
Remove-Item "$d\build_tmp" -Recurse -Force -ErrorAction SilentlyContinue
if (-not $ok) { Write-Host "Build failed."; exit 1 }

explorer.exe "$d\app\DeepWork\DeepWork.exe"
Write-Host "Built and launched."
