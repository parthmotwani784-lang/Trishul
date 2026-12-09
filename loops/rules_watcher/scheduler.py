"""
Loop 2: Rules Watcher Scheduler
Runs every 6 hours to scrape firm rules, detect changes, resimulate, and rank firms.

Usage:
    python scheduler.py           # Run once manually
    python scheduler.py --daemon  # Run as scheduled service
"""

import argparse
import asyncio
import logging
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from loops.rules_watcher.watcher import RulesWatcher

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


async def run_watcher():
    """Run a single watch cycle."""
    logger.info("=" * 60)
    logger.info("LOOP 2: RULES WATCHER - Starting watch cycle")
    logger.info("=" * 60)

    watcher = RulesWatcher()
    try:
        await watcher.run()
        logger.info("Watch cycle completed successfully")
    except Exception as e:
        logger.error(f"Watch cycle failed: {e}", exc_info=True)
        raise


def schedule_every_6_hours():
    """Run every 6 hours using schedule library."""
    import schedule

    def job():
        asyncio.run(run_watcher())

    # Run at 00:00, 06:00, 12:00, 18:00 UTC
    for hour in [0, 6, 12, 18]:
        schedule.every().day.at(f"{hour:02d}:00").do(job)

    logger.info("Scheduler started - will run at 00:00, 06:00, 12:00, 18:00 UTC")
    logger.info(f"Next run: {schedule.next_run()}")

    while True:
        schedule.run_pending()
        time.sleep(60)


def schedule_windows_tasks():
    """Generate Windows Task Scheduler entries for 6-hourly runs."""
    import subprocess

    script_path = Path(__file__).resolve()
    python_exe = sys.executable
    working_dir = script_path.parent.parent.parent

    task_name = "Trishul_Loop2_RulesWatcher"

    task_xml = f"""<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo>
    <Date>{datetime.now().isoformat()}</Date>
    <Author>Trishul</Author>
    <Description>Trishul Loop 2: Rules Watcher - Every 6 hours (00,06,12,18 UTC)</Description>
  </RegistrationInfo>
  <Triggers>
    <CalendarTrigger>
      <StartBoundary>{datetime.now().strftime('%Y-%m-%d')}T00:00:00</StartBoundary>
      <Enabled>true</Enabled>
      <ScheduleByDay>
        <DaysInterval>1</DaysInterval>
      </ScheduleByDay>
    </CalendarTrigger>
    <CalendarTrigger>
      <StartBoundary>{datetime.now().strftime('%Y-%m-%d')}T06:00:00</StartBoundary>
      <Enabled>true</Enabled>
      <ScheduleByDay>
        <DaysInterval>1</DaysInterval>
      </ScheduleByDay>
    </CalendarTrigger>
    <CalendarTrigger>
      <StartBoundary>{datetime.now().strftime('%Y-%m-%d')}T12:00:00</StartBoundary>
      <Enabled>true</Enabled>
      <ScheduleByDay>
        <DaysInterval>1</DaysInterval>
      </ScheduleByDay>
    </CalendarTrigger>
    <CalendarTrigger>
      <StartBoundary>{datetime.now().strftime('%Y-%m-%d')}T18:00:00</StartBoundary>
      <Enabled>true</Enabled>
      <ScheduleByDay>
        <DaysInterval>1</DaysInterval>
      </ScheduleByDay>
    </CalendarTrigger>
  </Triggers>
  <Principals>
    <Principal id="Author">
      <LogonType>InteractiveToken</LogonType>
      <RunLevel>HighestAvailable</RunLevel>
    </Principal>
  </Principals>
  <Settings>
    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
    <AllowHardTerminate>true</AllowHardTerminate>
    <StartWhenAvailable>true</StartWhenAvailable>
    <RunOnlyIfNetworkAvailable>true</RunOnlyIfNetworkAvailable>
    <IdleSettings>
      <StopOnIdleEnd>true</StopOnIdleEnd>
      <RestartOnIdle>false</RestartOnIdle>
    </IdleSettings>
    <AllowStartOnDemand>true</AllowStartOnDemand>
    <Enabled>true</Enabled>
    <Hidden>false</Hidden>
    <WakeToRun>true</WakeToRun>
    <ExecutionTimeLimit>PT1H</ExecutionTimeLimit>
    <Priority>7</Priority>
  </Settings>
  <Actions Context="Author">
    <Exec>
      <Command>{python_exe}</Command>
      <Arguments>"{script_path}"</Arguments>
      <WorkingDirectory>{working_dir}</WorkingDirectory>
    </Exec>
  </Actions>
</Task>"""

    xml_path = script_path.parent / "rules_watcher_task.xml"
    xml_path.write_text(task_xml, encoding='utf-16')

    result = subprocess.run([
        "schtasks", "/Create", "/TN", task_name,
        "/XML", str(xml_path), "/F"
    ], capture_output=True, text=True)

    if result.returncode == 0:
        logger.info(f"Windows Task '{task_name}' registered successfully")
    else:
        logger.error(f"Failed to register task: {result.stderr}")

    return result.returncode == 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Loop 2: Rules Watcher Scheduler")
    parser.add_argument("--daemon", action="store_true", help="Run as scheduled daemon")
    parser.add_argument("--install-task", action="store_true", help="Install Windows Task Scheduler jobs")
    parser.add_argument("--run-once", action="store_true", help="Run watcher once and exit")

    args = parser.parse_args()

    if args.install_task:
        schedule_windows_tasks()
    elif args.daemon:
        schedule_every_6_hours()
    else:
        asyncio.run(run_watcher())