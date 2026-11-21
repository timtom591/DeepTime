# Rebuild Deep Work: run the tests, close the app gracefully (it saves any running
# session), build the exe, and relaunch it outside any sandbox via Explorer.
#   powershell -ExecutionPolicy Bypass -File build.ps1
$d = $PSScriptRoot
Set-Location $d

Write-Host "Running tests..."
python -m unittest discover -s tests -t . 2>&1 | Select-Object -Last 3
if ($LASTEXITCODE -ne 0) { Write-Host "Tests failed - not rebuilding."; exit 1 }

taskkill /IM DeepWork.exe 2>$null | Out-Null
Start-Sleep -Seconds 3

Write-Host "Building..."
python -m PyInstaller --noconfirm --onedir --noconsole --name DeepWork --icon "$d\deepwork.ico" `
    --exclude-module numpy --exclude-module PIL --exclude-module pandas `
    --distpath "$d\app" --workpath "$d\build_tmp" --specpath "$d\build_tmp" "$d\run.py" 2>&1 | Out-Null
$ok = $LASTEXITCODE -eq 0
Remove-Item "$d\build_tmp" -Recurse -Force -ErrorAction SilentlyContinue
if (-not $ok) { Write-Host "Build failed."; exit 1 }

explorer.exe "$d\app\DeepWork\DeepWork.exe"
Write-Host "Built and launched."
