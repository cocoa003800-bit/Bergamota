# odin-uia.ps1 — drive the Odin GUI through UI Automation (no manual clicks).
#
# Odin is GUI-only, but its controls are plain Win32, so the flash can be scripted:
#   -Mode dump    list controls (to verify labels on this machine)
#   -Mode flash   click AP, fill the file dialog from the clipboard, press Enter, then Start
#   -Mode log     print Odin's log pane
#
# The file dialog is filled with the clipboard + SendKeys on purpose: Odin's button labels are
# localised ("열기(&O)"), and matching them is brittle.
param(
  [ValidateSet('dump', 'flash', 'log')] [string]$Mode = 'dump',
  [string]$File = '',
  [string]$ProcessName = 'Odin3_v3.14.4'
)

Add-Type -AssemblyName UIAutomationClient, UIAutomationTypes, System.Windows.Forms
$ErrorActionPreference = 'Stop'
$auto = [System.Windows.Automation.AutomationElement]
$scopeDesc = [System.Windows.Automation.TreeScope]::Descendants
$scopeKids = [System.Windows.Automation.TreeScope]::Children

$proc = Get-Process -Name $ProcessName -ErrorAction SilentlyContinue | Select-Object -First 1
if (-not $proc) { throw "Odin process '$ProcessName' is not running" }
$odinPid = $proc.Id

function Get-Windows {
  $cond = New-Object System.Windows.Automation.PropertyCondition($auto::ProcessIdProperty, $odinPid)
  $auto::RootElement.FindAll($scopeKids, $cond)
}

function Get-Main {
  foreach ($w in (Get-Windows)) { if ($w.Current.Name -match '^Odin') { return $w } }
  return $null
}

function Find-Button($window, $pattern) {
  foreach ($e in $window.FindAll($scopeDesc, [System.Windows.Automation.Condition]::TrueCondition)) {
    if ($e.Current.ControlType.ProgrammaticName -eq 'ControlType.Button' -and
        $e.Current.Name -match $pattern) { return $e }
  }
  return $null
}

function Invoke-El($e) { $e.GetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern).Invoke() }

function Get-LogText {
  $main = Get-Main
  if (-not $main) { return '(no Odin window)' }
  $txt = @()
  foreach ($e in $main.FindAll($scopeDesc, [System.Windows.Automation.Condition]::TrueCondition)) {
    if ($e.Current.ControlType.ProgrammaticName -eq 'ControlType.Document' -and $e.Current.Name) {
      $txt += $e.Current.Name
    }
  }
  return ($txt -join "`n")
}

if ($Mode -eq 'log') { Get-LogText; exit 0 }

if ($Mode -eq 'dump') {
  foreach ($w in (Get-Windows)) {
    "WINDOW: $($w.Current.Name)  class=$($w.Current.ClassName)"
    foreach ($e in $w.FindAll($scopeDesc, [System.Windows.Automation.Condition]::TrueCondition)) {
      if ($e.Current.Name) { "  $($e.Current.ControlType.ProgrammaticName) : $($e.Current.Name) enabled=$($e.Current.IsEnabled)" }
    }
  }
  exit 0
}

# ---------------- flash ----------------
$main = Get-Main
if (-not $main) { throw 'main Odin window not found' }

$ap = Find-Button $main '^(AP|ap)$'
if (-not $ap) { throw 'AP button not found' }
"AP enabled=$($ap.Current.IsEnabled)"
if (-not $ap.Current.IsEnabled) {
  # Odin greys out the file buttons until it has a working device handle.
  $main.SetFocus()
  Start-Sleep -Seconds 2
  if (-not $ap.Current.IsEnabled) {
    throw 'AP button is disabled: no usable download-mode device (check 0:[COM3] in Odin and the cable)'
  }
}
Invoke-El $ap

# wait for the file dialog (re-queried every round: it is not in the first snapshot)
$dlg = $null
for ($i = 0; $i -lt 20 -and -not $dlg; $i++) {
  foreach ($w in (Get-Windows)) {
    if ($w.Current.Name -match '^Odin') { continue }
    if ($w.Current.ClassName -eq '#32770') { $dlg = $w; break }
  }
  if (-not $dlg) { Start-Sleep -Milliseconds 500 }
}
if (-not $dlg) { throw 'AP file dialog did not appear' }
"dialog: name=$($dlg.Current.Name)"

Set-Clipboard -Value $File
$dlg.SetFocus()
Start-Sleep -Milliseconds 400
[System.Windows.Forms.SendKeys]::SendWait('^a')
Start-Sleep -Milliseconds 200
[System.Windows.Forms.SendKeys]::SendWait('^v')
Start-Sleep -Milliseconds 700
[System.Windows.Forms.SendKeys]::SendWait('{ENTER}')
Start-Sleep -Seconds 5

$main = Get-Main
if (-not $main) { throw 'main Odin window disappeared' }
$start = Find-Button $main '^(Start|시작)$'
if (-not $start) { throw 'Start button not found' }
"start enabled=$($start.Current.IsEnabled)"
Invoke-El $start
Start-Sleep -Seconds 6
'--- Odin log ---'
Get-LogText
