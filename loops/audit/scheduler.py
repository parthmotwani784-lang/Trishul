"""
Loop 1: Audit Agent Scheduler
Runs daily at 02:00 UTC to audit live trades vs backtest expectations.

Usage:
    python scheduler.py           # Run once manually
    python scheduler.py --daemon  # Run as scheduled service
"""

import argparse
import asyncio
import logging
import sys
from datetime import datetime, timezone
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from loops.audit.audit_agent import AuditAgent

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


async def run_audit():
    """Run a single audit cycle."""
    logger.info("=" * 60)
    logger.info("LOOP 1: AUDIT AGENT - Starting audit cycle")
    logger.info("=" * 60)

    agent = AuditAgent()
    try:
        await agent.run()
        logger.info("Audit cycle completed successfully")
    except Exception as e:
        logger.error(f"Audit cycle failed: {e}", exc_info=True)
        raise


def schedule_daily_02utc():
    """Schedule to run daily at 02:00 UTC using Windows Task Scheduler format."""
    import schedule
    import time

    def job():
        asyncio.run(run_audit())

    # Schedule for 02:00 UTC daily
    schedule.every().day.at("02:00").do(job)

    logger.info("Scheduler started - will run daily at 02:00 UTC")
    logger.info(f"Next run: {schedule.next_run()}")

    while True:
        schedule.run_pending()
        time.sleep(60)


def schedule_windows_task():
    """Generate Windows Task Scheduler XML for 02:00 UTC daily."""
    import subprocess

    script_path = Path(__file__).resolve()
    python_exe = sys.executable

    task_xml = f"""<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo>
    <Date>{datetime.now().isoformat()}</Date>
    <Author>Trishul</Author>
    <Description>Trishul Loop 1: Audit Agent - Daily 02:00 UTC</Description>
  </RegistrationInfo>
  <Triggers>
    <CalendarTrigger>
      <StartBoundary>{datetime.now().strftime('%Y-%m-%d')}T02:00:00</StartBoundary>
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
    <ExecutionTimeLimit>PT2H</ExecutionTimeLimit>
    <Priority>7</Priority>
  </Settings>
  <Actions Context="Author">
    <Exec>
      <Command>{python_exe}</Command>
      <Arguments>"{script_path}"</Arguments>
      <WorkingDirectory>{script_path.parent.parent.parent}</WorkingDirectory>
    </Exec>
  </Actions>
</Task>"""

    xml_path = script_path.parent / "audit_agent_task.xml"
    xml_path.write_text(task_xml, encoding='utf-16')

    # Register task
    task_name = "Trishul_Loop1_AuditAgent"
    result = subprocess.run([
        "schtasks", "/Create", "/TN", task_name,
        "/XML", str(xml_path), "/F"
    ], capture_output=True, text=True)

    if result.returncode == 0:
        logger.info(f"Windows Task '{task_name}' registered successfully")
        logger.info("Run: schtasks /Run /TN Trishul_Loop1_AuditAgent")
    else:
        logger.error(f"Failed to register task: {result.stderr}")

    return result.returncode == 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Loop 1: Audit Agent Scheduler")
    parser.add_argument("--daemon", action="store_true", help="Run as scheduled daemon")
    parser.add_argument("--install-task", action="store_true", help="Install Windows Task Scheduler job")
    parser.add_argument("--run-once", action="store_true", help="Run audit once and exit")

    args = parser.parse_args()

    if args.install_task:
        schedule_windows_task()
    elif args.daemon:
        schedule_daily_02utc()
    else:
        # Default: run once
        asyncio.run(run_audit())