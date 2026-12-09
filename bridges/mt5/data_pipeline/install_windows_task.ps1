<#
.SYNOPSIS
    Installs Windows Scheduled Task for daily Dukascopy data update.

.DESCRIPTION
    Creates a task that runs daily at 02:00 UTC (weekdays only via script logic)
    to download yesterday's tick data and convert to Parquet.

.NOTES
    Run as Administrator for best results (though InteractiveToken works without).
#>

param(
    [string]$ProjectPath = "C:\Users\motwa\Downloads\Trishul",
    [string]$PythonExe = (Get-Command python.exe).Source,
    [string]$TaskName = "Trishul-DailyDataUpdate"
)

# Check if task exists
$existing = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
if ($existing) {
    Write-Host "Task '$TaskName' already exists. Removing..." -ForegroundColor Yellow
    Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
}

# Import XML and update paths
$xmlPath = Join-Path $ProjectPath "scripts\data_pipeline\windows_task_scheduler.xml"
$xml = [xml](Get-Content $xmlPath -Raw)

# Update working directory and python path
$xml.Task.Actions.Exec.WorkingDirectory = $ProjectPath
$xml.Task.Actions.Exec.Command = $PythonExe
$xml.Task.Actions.Exec.Arguments = "scripts/data_pipeline/daily_update.py"

# Save modified XML
$tempXml = [System.IO.Path]::GetTempFileName()
$xml.Save($tempXml)

# Register task
Register-ScheduledTask -Xml (Get-Content $tempXml -Raw) -TaskName $TaskName -Force

# Clean up
Remove-Item $tempXml -Force

Write-Host "Task '$TaskName' installed successfully!" -ForegroundColor Green
Write-Host "Run time: Daily at 02:00 UTC (script skips weekends)" -ForegroundColor Cyan
Write-Host "Log location: Task Scheduler -> Task Scheduler Library -> Trishul -> DailyDataUpdate" -ForegroundColor Cyan

# Show task
Get-ScheduledTask -TaskName $TaskName | Format-List TaskName, State, NextRunTime, LastRunTime