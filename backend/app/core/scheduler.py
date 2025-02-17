import logging

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger

from app.core.config import settings
from app.db.session import SessionLocal
from app.core.generate_daily_charts import generate_daily_charts

logger = logging.getLogger(__name__)

scheduler = AsyncIOScheduler()


def async_generate_daily_report():
    """Async wrapper for generate_daily_report"""
    generate_daily_charts()


def init_scheduler():
    """Initialize the scheduler with all jobs"""
    try:
        # Configure the job as an async function
        logger.info("Adding daily report job")
        scheduler.add_job(
            async_generate_daily_report,  # Use the async wrapper
            # CronTrigger(hour=7, minute=0),
            CronTrigger(hour="*", minute="*"),
            id="daily_report", 
            replace_existing=True,
            misfire_grace_time=None,  # Allow misfired jobs to run immediately
        )

        scheduler.start()
        logger.info("Scheduler started successfully")
    except Exception as e:
        logger.error(f"Failed to initialize scheduler: {str(e)}")
        raise
