"""
Loop 3: Research Pipeline Scheduler
Continuous/daily research pipeline: Idea → Code → Backtest → Robustness → Deploy

Usage:
    python scheduler.py           # Run once (single strategy iteration)
    python scheduler.py --daemon  # Run continuously
    python scheduler.py --batch N # Run N strategies sequentially
"""

import argparse
import asyncio
import logging
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from loops.research.pipeline import ResearchPipeline

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


async def run_research(batch_size: int = 1):
    """Run research pipeline for batch_size strategies."""
    logger.info("=" * 60)
    logger.info(f"LOOP 3: RESEARCH PIPELINE - Running batch of {batch_size}")
    logger.info("=" * 60)

    pipeline = ResearchPipeline()
    try:
        results = await pipeline.run_batch(batch_size)
        logger.info(f"Research batch completed: {results}")
        return results
    except Exception as e:
        logger.error(f"Research pipeline failed: {e}", exc_info=True)
        raise


def schedule_continuous(interval_minutes: int = 60):
    """Run continuously with specified interval."""
    import schedule

    def job():
        asyncio.run(run_research(1))

    schedule.every(interval_minutes).minutes.do(job)

    logger.info(f"Continuous scheduler started - runs every {interval_minutes} minutes")
    logger.info(f"Next run: {schedule.next_run()}")

    while True:
        schedule.run_pending()
        time.sleep(30)


def schedule_daily_batch(batch_size: int = 50):
    """Run a batch of strategies daily at 04:00 UTC (after audit)."""
    import schedule

    def job():
        asyncio.run(run_research(batch_size))

    schedule.every().day.at("04:00").do(job)

    logger.info(f"Daily batch scheduler started - runs at 04:00 UTC with batch={batch_size}")
    logger.info(f"Next run: {schedule.next_run()}")

    while True:
        schedule.run_pending()
        time.sleep(60)


def schedule_windows_tasks():
    """Generate Windows Task Scheduler for daily batch at 04:00 UTC."""
    import subprocess

    script_path = Path(__file__).resolve()
    python_exe = sys.executable
    working_dir = script_path.parent.parent.parent

    # Daily batch task
    task_name = "Trishul_Loop3_ResearchPipeline"

    task_xml = f"""<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo>
    <Date>{datetime.now().isoformat()}</Date>
    <Author>Trishul</Author>
    <Description>Trishul Loop 3: Research Pipeline - Daily 04:00 UTC batch=50</Description>
  </RegistrationInfo>
  <Triggers>
    <CalendarTrigger>
      <StartBoundary>{datetime.now().strftime('%Y-%m-%d')}T04:00:00</StartBoundary>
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
    <ExecutionTimeLimit>PT6H</ExecutionTimeLimit>
    <Priority>7</Priority>
  </Settings>
  <Actions Context="Author">
    <Exec>
      <Command>{python_exe}</Command>
      <Arguments>"{script_path}" --batch 50</Arguments>
      <WorkingDirectory>{working_dir}</WorkingDirectory>
    </Exec>
  </Actions>
</Task>"""

    xml_path = script_path.parent / "research_pipeline_task.xml"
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
    parser = argparse.ArgumentParser(description="Loop 3: Research Pipeline Scheduler")
    parser.add_argument("--daemon", action="store_true", help="Run continuously")
    parser.add_argument("--install-task", action="store_true", help="Install Windows Task Scheduler job")
    parser.add_argument("--batch", type=int, default=1, help="Number of strategies per run")
    parser.add_argument("--interval", type=int, default=60, help="Interval in minutes for continuous mode")
    parser.add_argument("--run-once", action="store_true", help="Run once and exit")

    args = parser.parse_args()

    if args.install_task:
        schedule_windows_tasks()
    elif args.daemon:
        schedule_continuous(args.interval)
    else:
        asyncio.run(run_research(args.batch))