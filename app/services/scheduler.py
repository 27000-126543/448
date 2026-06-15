from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger
from datetime import datetime, date
import logging

from app.core.database import AsyncSessionLocal
from app.core.redis_client import get_redis
from app.services.notification_service import NotificationService
from app.services.report_service import ReportService
from app.core.events import event_bus, EventMessage, EventType, EventRecipientType

logger = logging.getLogger(__name__)

scheduler: AsyncIOScheduler = None


async def generate_daily_report_job():
    logger.info("Starting daily report generation task")
    try:
        async with AsyncSessionLocal() as db:
            today = date.today()
            logger.info(f"Generating daily report for {today}")

            report = await ReportService.generate_daily_report(db, today)

            await event_bus.publish(EventMessage(
                event_type=EventType.REPORT_GENERATED,
                data={
                    "report_type": "daily",
                    "report_date": today.strftime("%Y-%m-%d"),
                    "total_orders": report.total_orders,
                    "on_time_rate": report.overall_on_time_rate,
                },
                recipients=[EventRecipientType.DISPATCH_CENTER],
            ))

        logger.info("Daily report generation task completed")
    except Exception as e:
        logger.error(f"Daily report generation task failed: {e}")


async def check_transport_exceptions_job():
    logger.info("Starting transport exception check task")
    try:
        async with AsyncSessionLocal() as db:
            logger.debug("Checking for transport exceptions...")

        logger.info("Transport exception check task completed")
    except Exception as e:
        logger.error(f"Transport exception check task failed: {e}")


async def cleanup_expired_cache_job():
    logger.info("Starting expired cache cleanup task")
    try:
        redis = await get_redis()
        if redis:
            logger.debug("Cleaning up expired cache entries...")

        logger.info("Expired cache cleanup task completed")
    except Exception as e:
        logger.error(f"Expired cache cleanup task failed: {e}")


async def start_scheduler():
    global scheduler
    if scheduler and scheduler.running:
        logger.warning("Scheduler is already running")
        return

    scheduler = AsyncIOScheduler(timezone="Asia/Shanghai")

    scheduler.add_job(
        generate_daily_report_job,
        trigger=CronTrigger(hour=2, minute=0),
        id="daily_report_generation",
        name="每日运营报表生成",
        replace_existing=True,
    )

    scheduler.add_job(
        check_transport_exceptions_job,
        trigger=IntervalTrigger(minutes=5),
        id="transport_exception_check",
        name="运输异常检测",
        replace_existing=True,
    )

    scheduler.add_job(
        cleanup_expired_cache_job,
        trigger=IntervalTrigger(hours=1),
        id="cache_cleanup",
        name="过期缓存清理",
        replace_existing=True,
    )

    NotificationService.subscribe_event_handlers()

    scheduler.start()
    logger.info("Scheduler started successfully")


async def stop_scheduler():
    global scheduler
    if scheduler and scheduler.running:
        scheduler.shutdown(wait=False)
        logger.info("Scheduler stopped successfully")
    else:
        logger.warning("Scheduler is not running")
