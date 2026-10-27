# overlay-ctl.ps1 — reliable overlay process control, no bash/powershell quoting traps.
# Usage:
#   overlay-ctl.ps1              -> list matching py/python processes (PID + args tail)
#   overlay-ctl.ps1 -KillAll     -> kill them (tree)
# Name-filtered, so a shell whose own command line mentions "host-overlay.py"
# can never be matched or killed (lesson from 2026-10-27, see NOTES).
param([switch]$KillAll, [string]$Start)

$matches_ = Get-CimInstance Win32_Process -Filter "Name='py.exe' OR Name='python.exe' OR Name='pythonw.exe'" |
  Where-Object { $_.CommandLine -like '*host-overlay*' -and $_.ProcessId -ne $PID }

if ($KillAll) {
  foreach ($m in $matches_) { taskkill /PID $m.ProcessId /F /T | Out-Null }
  Start-Sleep -Milliseconds 400
  $left = Get-CimInstance Win32_Process -Filter "Name='py.exe' OR Name='python.exe' OR Name='pythonw.exe'" |
    Where-Object { $_.CommandLine -like '*host-overlay*' -and $_.ProcessId -ne $PID }
  Write-Output ("left: " + ($left | Measure-Object).Count)
  exit 0
}

Write-Output ("count: " + ($matches_ | Measure-Object).Count)
foreach ($m in $matches_) { Write-Output ("pid " + $m.ProcessId + " :: " + $m.CommandLine) }
