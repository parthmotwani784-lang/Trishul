<#
.SYNOPSIS
    Install Windows Task Scheduler tasks for Trishul Three Loops automation.
.DESCRIPTION
    Creates three scheduled tasks for the autonomous trading factory loops:
    - Loop 1 (Audit Agent): Weekdays at 22:00 UTC — nightly live trade audit
    - Loop 2 (Rules Watcher): Every 6 hours (00:00, 06:00, 12:00, 18:00 UTC) — firm rule scrape
    - Loop 3 (Research Pipeline): Continuous daemon — strategy research & validation
#>

param(
    [string]$RepoPath = "C:\Users\motwa\Downloads\Trishul",
    [string]$PythonExe = "python.exe"
)

# Verify paths
$repoPath = Resolve-Path $RepoPath
if (-not (Test-Path $repoPath)) {
    Write-Error "Repo path not found: $RepoPath"
    exit 1
}

$loopsDir = Join-Path $repoPath "loops"
$auditScript = Join-Path $loopsDir "audit\audit_agent.py"
$rulesScript = Join-Path $loopsDir "rules_watcher\watcher.py"
$researchScript = Join-Path $loopsDir "research\auto_pipeline.py"

# Verify all loop scripts exist
foreach ($script in @($auditScript, $rulesScript, $researchScript)) {
    if (-not (Test-Path $script)) {
        Write-Warning "Loop script not found: $script"
    }
}

function Register-LoopTask {
    param(
        [string]$Name,
        [string]$Description,
        [string]$ScriptPath,
        [string]$Arguments,
        [string]$ScheduleType,  # "Daily", "Weekly", "Monthly", "Once", "Custom"
        [TimeSpan]$StartTime,
        [string[]]$DaysOfWeek = @(),
        [int[]]$DaysOfMonth = @(),
        [TimeSpan]$RepetitionInterval,
        [TimeSpan]$RepetitionDuration
    )

    $action = New-ScheduledTaskAction -Execute $PythonExe -Argument "`"$ScriptPath`" $Arguments"

    if ($ScheduleType -eq "Daily") {
        $trigger = New-ScheduledTaskTrigger -Daily -At $StartTime
    } elseif ($ScheduleType -eq "Weekly") {
        $trigger = New-ScheduledTaskTrigger -Weekly -DaysOfWeek $DaysOfWeek -At $StartTime
    } elseif ($ScheduleType -eq "Monthly") {
        $trigger = New-ScheduledTaskTrigger -Monthly -DaysOfMonth $DaysOfMonth -At $StartTime
    } elseif ($ScheduleType -eq "Custom") {
        # For custom intervals (e.g., every 6 hours)
        $trigger = New-ScheduledTaskTrigger -Once -At $StartTime
        if ($RepetitionInterval) {
            $trigger.RepetitionInterval = $RepetitionInterval
        }
        if ($RepetitionDuration) {
            $trigger.RepetitionDuration = $RepetitionDuration
        }
    } else {
        $trigger = New-ScheduledTaskTrigger -Once -At $StartTime
    }

    $settings = New-ScheduledTaskSettingsSet `
        -AllowStartIfOnBatteries `
        -DontStopIfGoingOnBatteries `
        -StartWhenAvailable `
        -RunOnlyIfNetworkAvailable `
        -ExecutionTimeLimit ([TimeSpan]::MaxValue) `
        -RestartCount 3 `
        -RestartInterval (New-TimeSpan -Minutes 5)

    $principal = New-ScheduledTaskPrincipal `
        -UserId (Get-CimInstance Win32_ComputerSystem).UserName `
        -LogonType Interactive `
        -RunLevel Highest

    # Unregister existing task if present
    if (Get-ScheduledTask -TaskName $Name -ErrorAction SilentlyContinue) {
        Unregister-ScheduledTask -TaskName $Name -Confirm:$false
        Write-Host "Unregistered existing: $Name"
    }

    Register-ScheduledTask `
        -TaskName $Name `
        -Action $action `
        -Trigger $trigger `
        -Settings $settings `
        -Principal $principal `
        -Description $Description `
        -Force

    Write-Host "Registered: $Name"
}

Write-Host "=== Trishul Three Loops Scheduler Setup ==="`n

# ============================================================
# LOOP 1: Audit Agent — Weekdays at 22:00 UTC
# ============================================================
Register-LoopTask `
    -Name "Trishul-Loop1-Audit" `
    -Description "Loop 1: Nightly live trade audit — pulls live trades, compares vs backtest, detects regime divergence" `
    -ScriptPath $auditScript `
    -Arguments "--once" `
    -ScheduleType "Weekly" `
    -StartTime (Get-Date "22:00") `
    -DaysOfWeek @("Monday", "Tuesday", "Wednesday", "Thursday", "Friday")

# ============================================================
# LOOP 2: Rules Watcher — Every 6 hours (0, 6, 12, 18 UTC)
# ============================================================
# We need 4 daily triggers at specific hours. Create one task with repetition.
Register-LoopTask `
    -Name "Trishul-Loop2-RulesWatcher" `
    -Description "Loop 2: Firm rules watcher — scrapes all firms every 6 hours, diff detects, resimulates, ranks ROI" `
    -ScriptPath $rulesScript `
    -Arguments "--once" `
    -ScheduleType "Custom" `
    -StartTime (Get-Date "00:00") `
    -RepetitionInterval (New-TimeSpan -Hours 6) `
    -RepetitionDuration ([TimeSpan]::MaxValue)

# ============================================================
# LOOP 3: Research Pipeline — Continuous daemon
# ============================================================
# Run as a daemon that restarts on failure. Use daily trigger with no end time.
Register-LoopTask `
    -Name "Trishul-Loop3-Research" `
    -Description "Loop 3: Research pipeline — continuous idea generation, coding, backtesting, validation, deployment" `
    -ScriptPath $researchScript `
    -Arguments "--daemon --target 50" `
    -ScheduleType "Daily" `
    -StartTime (Get-Date "00:05")  # Start 5 min after midnight

Write-Host "`n=== All Three Loops Registered ==="
Write-Host "Verify with: Get-ScheduledTask Trishul-Loop*"
Write-Host "`nNOTE: Tasks run as current user with highest privileges."
Write-Host "      Ensure Python is in PATH and all dependencies installed."
Write-Host "      For Loop 3 (daemon), the task will restart daily at 00:05."
Write-Host "      The daemon itself should handle continuous operation internally."