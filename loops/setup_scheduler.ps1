<#
.SYNOPSIS
    Sets up Windows Task Scheduler tasks for Trishul trading factory loops.

.DESCRIPTION
    Creates three scheduled tasks:
    1. Audit Agent - Runs nightly at 22:00 UTC on weekdays
    2. Rules Watcher - Runs every 6 hours (00, 06, 12, 18 UTC)
    3. Research Pipeline - Runs as continuous daemon (manual start)

.NOTES
    Run as Administrator for best results.
    Requires Python in PATH and Trishul project at C:\Users\motwa\Downloads\Trishul
#>

param(
    [string]$ProjectPath = "C:\Users\motwa\Downloads\Trishul",
    [string]$PythonPath = (Get-Command python -ErrorAction SilentlyContinue).Source,
    [string]$LogPath = "C:\Users\motwa\Downloads\Trishul\logs"
)

# Ensure running as admin for task creation
if (-NOT ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole] "Administrator")) {
    Write-Warning "Not running as Administrator. Some tasks may fail to create."
    Write-Host "Re-run PowerShell as Administrator for full functionality."
}

# Validate paths
if (-not (Test-Path $ProjectPath)) {
    throw "Project path not found: $ProjectPath"
}

if (-not $PythonPath -or -not (Test-Path $PythonPath)) {
    throw "Python not found in PATH. Install Python 3.10+ and ensure it's in PATH."
}

Write-Host "Setting up Trishul Task Scheduler tasks..." -ForegroundColor Cyan
Write-Host "Project: $ProjectPath" -ForegroundColor Gray
Write-Host "Python: $PythonPath" -ForegroundColor Gray
Write-Host "Logs: $LogPath" -ForegroundColor Gray

# Ensure log directory exists
New-Item -ItemType Directory -Force -Path $LogPath | Out-Null

# Common task settings
$TaskSettings = @{
    AllowStartIfOnBatteries = $true
    DontStopIfGoingOnBatteries = $true
    StartWhenAvailable = $true
    RunOnlyIfNetworkAvailable = $true
    Hidden = $false
}

# ============================================
# TASK 1: Audit Agent (Nightly 22:00 UTC Mon-Fri)
# ============================================
$auditAction = New-ScheduledTaskAction `
    -Execute $PythonPath `
    -Argument "-m loops.audit.audit_agent" `
    -WorkingDirectory $ProjectPath

$auditTrigger = New-ScheduledTaskTrigger `
    -Weekly `
    -DaysOfWeek Monday,Tuesday,Wednesday,Thursday,Friday `
    -At "22:00"

$auditSettings = New-ScheduledTaskSettingsSet @TaskSettings
$auditSettings.ExecutionTimeLimit = "PT2H"

$auditPrincipal = New-ScheduledTaskPrincipal -UserId (whoami) -LogonType Interactive -RunLevel Highest

$auditTask = New-ScheduledTask -Action $auditAction -Trigger $auditTrigger -Settings $auditSettings -Principal $auditPrincipal
$auditTask.Description = "Trishul Audit Agent - Nightly live vs backtest comparison"

Register-ScheduledTask -TaskName "Trishul_Audit_Agent" -InputObject $auditTask -Force -ErrorAction Stop
Write-Host "Created: Trishul_Audit_Agent (Daily 22:00 Mon-Fri)" -ForegroundColor Green

# ============================================
# TASK 2: Rules Watcher (Every 6 hours)
# ============================================
$watcherAction = New-ScheduledTaskAction `
    -Execute $PythonPath `
    -Argument "-m loops.rules_watcher.watcher" `
    -WorkingDirectory $ProjectPath

$watcherTrigger = New-ScheduledTaskTrigger `
    -Once `
    -At "00:00" `
    -RepetitionInterval (New-TimeSpan -Hours 6) `
    -RepetitionDuration ([TimeSpan]::MaxValue)

$watcherSettings = New-ScheduledTaskSettingsSet @TaskSettings
$watcherSettings.ExecutionTimeLimit = "PT1H"

$watcherPrincipal = New-ScheduledTaskPrincipal -UserId (whoami) -LogonType Interactive -RunLevel Highest

$watcherTask = New-ScheduledTask -Action $watcherAction -Trigger $watcherTrigger -Settings $watcherSettings -Principal $watcherPrincipal
$watcherTask.Description = "Trishul Rules Watcher - Checks prop firm rule changes every 6 hours"

Register-ScheduledTask -TaskName "Trishul_Rules_Watcher" -InputObject $watcherTask -Force -ErrorAction Stop
Write-Host "Created: Trishul_Rules_Watcher (Every 6 hours)" -ForegroundColor Green

# ============================================
# TASK 3: Research Pipeline (Manual/Continuous)
# ============================================
# Note: Research pipeline runs as daemon, typically started manually or via startup
# We create a task that can be triggered manually or at startup

$researchAction = New-ScheduledTaskAction `
    -Execute $PythonPath `
    -Argument "-m loops.research.pipeline --daemon" `
    -WorkingDirectory $ProjectPath

$researchTrigger = New-ScheduledTaskTrigger -AtStartup

$researchSettings = New-ScheduledTaskSettingsSet @TaskSettings
$researchSettings.ExecutionTimeLimit = "PT0S"  # No limit for daemon
$researchSettings.RestartCount = 3
$researchSettings.RestartInterval = (New-TimeSpan -Minutes 5)

$researchPrincipal = New-ScheduledTaskPrincipal -UserId (whoami) -LogonType Interactive -RunLevel Highest

$researchTask = New-ScheduledTask -Action $researchAction -Trigger $researchTrigger -Settings $researchSettings -Principal $researchPrincipal
$researchTask.Description = "Trishul Research Pipeline - Continuous strategy discovery (daemon mode)"

Register-ScheduledTask -TaskName "Trishul_Research_Pipeline" -InputObject $researchTask -Force -ErrorAction Stop
Write-Host "Created: Trishul_Research_Pipeline (At startup, daemon mode)" -ForegroundColor Green

# ============================================
# VERIFICATION
# ============================================
Write-Host "`nVerifying tasks..." -ForegroundColor Cyan
Get-ScheduledTask -TaskName "Trishul_*" | Format-Table TaskName, State, NextRunTime -AutoSize

Write-Host "`nAll tasks created successfully!" -ForegroundColor Green
Write-Host "`nTo manage tasks:" -ForegroundColor Yellow
Write-Host "  Start:   Start-ScheduledTask -TaskName 'Trishul_Audit_Agent'" -ForegroundColor Gray
Write-Host "  Stop:    Stop-ScheduledTask -TaskName 'Trishul_Audit_Agent'" -ForegroundColor Gray
Write-Host "  View:    Get-ScheduledTask -TaskName 'Trishul_*'" -ForegroundColor Gray
Write-Host "  Delete:  Unregister-ScheduledTask -TaskName 'Trishul_Audit_Agent' -Confirm:`$false" -ForegroundColor Gray

Write-Host "`nTo run manually now:" -ForegroundColor Yellow
Write-Host "  python -m loops.audit.audit_agent" -ForegroundColor Gray
Write-Host "  python -m loops.rules_watcher.watcher" -ForegroundColor Gray
Write-Host "  python -m loops.research.pipeline --daemon" -ForegroundColor Gray