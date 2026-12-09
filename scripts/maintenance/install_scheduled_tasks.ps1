<#
.SYNOPSIS
    Install Windows Task Scheduler tasks for Trishul repo hygiene maintenance.
.DESCRIPTION
    Creates three scheduled tasks:
    - Daily cleanup (2:00 AM): Python cache, logs, binaries, test artifacts
    - Weekly validation (Sunday 3:00 AM): Structure validation, strategy count
    - Monthly audit (1st 4:00 AM): Repo size, large files, full audit
#>

param(
    [string]$RepoPath = "C:\Users\motwa\Downloads\Trishul",
    [string]$PythonExe = "python.exe"
)

$scriptDir = Join-Path $RepoPath "scripts\maintenance"
$hygieneScript = Join-Path $scriptDir "repo_hygiene.py"

# Verify script exists
if (-not (Test-Path $hygieneScript)) {
    Write-Error "Hygiene script not found: $hygieneScript"
    exit 1
}

function Register-Task {
    param(
        [string]$Name,
        [string]$Description,
        [string]$Schedule,
        [string]$Args,
        [TimeSpan]$StartTime
    )

    $action = New-ScheduledTaskAction -Execute $PythonExe -Argument "`"$hygieneScript`" $Args"
    $trigger = New-ScheduledTaskTrigger -Once -At $StartTime -RepetitionInterval (New-TimeSpan -Days 1) -RepetitionDuration ([TimeSpan]::MaxValue)

    # Adjust trigger based on schedule
    switch ($Schedule) {
        "Daily" { $trigger = New-ScheduledTaskTrigger -Daily -At $StartTime }
        "Weekly" { $trigger = New-ScheduledTaskTrigger -Weekly -DaysOfWeek Sunday -At $StartTime }
        "Monthly" { $trigger = New-ScheduledTaskTrigger -Monthly -DaysOfMonth 1 -At $StartTime }
    }

    $settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable -RunOnlyIfNetworkAvailable
    $principal = New-ScheduledTaskPrincipal -UserId (Get-CimInstance Win32_ComputerSystem).UserName -LogonType Interactive -RunLevel Highest

    Register-ScheduledTask -TaskName $Name -Action $action -Trigger $trigger -Settings $settings -Principal $principal -Description $Description -Force
    Write-Host "Registered: $Name"
}

# Daily cleanup at 2:00 AM
Register-Task -Name "Trishul-DailyHygiene" `
    -Description "Daily repo cleanup: __pycache__, .pytest_cache, logs, binaries, test artifacts" `
    -Schedule "Daily" `
    -Args "--daily" `
    -StartTime (Get-Date "02:00")

# Weekly validation Sunday 3:00 AM
Register-Task -Name "Trishul-WeeklyHygiene" `
    -Description "Weekly structure validation and strategy count check" `
    -Schedule "Weekly" `
    -Args "--weekly" `
    -StartTime (Get-Date "03:00")

# Monthly audit 1st of month 4:00 AM
Register-Task -Name "Trishul-MonthlyHygiene" `
    -Description "Monthly repo audit: size, large files, full structure check" `
    -Schedule "Monthly" `
    -Args "--monthly" `
    -StartTime (Get-Date "04:00")

Write-Host "`nAll tasks registered. Run 'Get-ScheduledTask Trishul-*' to verify."