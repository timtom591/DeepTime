# Rebuild Deep Work: run the tests, close the app gracefully (it saves any running
# session), build the exe, and relaunch it outside any sandbox via Explorer.
#   powershell -ExecutionPolicy Bypass -File build.ps1
$d = $PSScriptRoot
Set-Location $d

Write-Host "Running tests..."
python -m unittest discover -s tests -t . 2>&1 | Select-Object -Last 3
if ($LASTEXITCODE -ne 0) { Write-Host "Tests failed - not rebuilding."; exit 1 }

# Ask the app to close the same way clicking X does, so a running session is saved.
# (taskkill can deliver its close message to one of Tk's hidden helper windows, which ignore it,
#  so post WM_CLOSE straight to each visible Deep Work window instead.)
Add-Type -TypeDefinition @"
using System; using System.Text; using System.Runtime.InteropServices;
public static class DwWin {
  delegate bool P(IntPtr h, IntPtr l);
  [DllImport("user32.dll")] static extern bool EnumWindows(P p, IntPtr l);
  [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr h, out uint pid);
  [DllImport("user32.dll", CharSet=CharSet.Unicode)] static extern int GetClassName(IntPtr h, StringBuilder s, int n);
  [DllImport("user32.dll")] static extern bool IsWindowVisible(IntPtr h);
  [DllImport("user32.dll")] static extern bool PostMessage(IntPtr h, uint m, IntPtr w, IntPtr l);
  public static int CloseVisible(uint pid) {
    int n = 0;
    EnumWindows((h, l) => { uint p; GetWindowThreadProcessId(h, out p);
      var c = new StringBuilder(64); GetClassName(h, c, 64);
      if (p == pid && IsWindowVisible(h) && c.ToString() == "TkTopLevel") { PostMessage(h, 0x0010, IntPtr.Zero, IntPtr.Zero); n++; }
      return true; }, IntPtr.Zero);
    return n; } }
"@
# 1. Build into a separate folder while the app keeps running (nothing is locked, less downtime).
Write-Host "Building..."
Remove-Item "$d\app_next" -Recurse -Force -ErrorAction SilentlyContinue
python -m PyInstaller --noconfirm --onedir --noconsole --name DeepWork --icon "$d\deepwork.ico" `
    --exclude-module numpy --exclude-module pandas --exclude-module PIL._avif --exclude-module PIL._imagingft --exclude-module PIL._webp --exclude-module PIL._imagingcms --exclude-module PIL._imagingmath --exclude-module PIL._imagingmorph --exclude-module PIL.AvifImagePlugin --exclude-module PIL.WebPImagePlugin --collect-data tzdata --hidden-import tzdata `
    --distpath "$d\app_next" --workpath "$d\build_tmp" --specpath "$d\build_tmp" "$d\run.py" 2>&1 | Out-Null
$ok = $LASTEXITCODE -eq 0
Remove-Item "$d\build_tmp" -Recurse -Force -ErrorAction SilentlyContinue
if (-not $ok) { Write-Host "Build failed."; exit 1 }

# 2. Close the app the way clicking X does, so a running session is saved.
$running = Get-Process DeepWork -ErrorAction SilentlyContinue
if ($running) {
    foreach ($p in $running) { [void][DwWin]::CloseVisible([uint32]$p.Id) }
    $waited = 0
    while ((Get-Process DeepWork -ErrorAction SilentlyContinue) -and $waited -lt 20) { Start-Sleep -Seconds 1; $waited++ }
    if (Get-Process DeepWork -ErrorAction SilentlyContinue) {
        Write-Host "Deep Work is still open (maybe a dialog is waiting). The new build is in app_next; close the app and run build.ps1 again."
        exit 1
    }
}

# 3. Swap the folders. Windows or antivirus may hold a file for a moment: keep trying for up to 20 seconds.
$swapped = $false
for ($try = 0; $try -lt 20 -and -not $swapped; $try++) {
    try {
        if (Test-Path "$d\app\DeepWork") { Remove-Item "$d\app\DeepWork" -Recurse -Force -ErrorAction Stop }
        New-Item -ItemType Directory -Force "$d\app" | Out-Null
        Move-Item "$d\app_next\DeepWork" "$d\app\DeepWork" -ErrorAction Stop
        $swapped = $true
    } catch { Start-Sleep -Seconds 1 }
}
Remove-Item "$d\app_next" -Recurse -Force -ErrorAction SilentlyContinue
if (-not $swapped) { Write-Host "Build failed: the old app files stayed locked."; exit 1 }

explorer.exe "$d\app\DeepWork\DeepWork.exe"
Write-Host "Built and launched."
