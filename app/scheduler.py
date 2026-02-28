"""APScheduler background tasks — leaderboard refresh, CVE auto-fetch."""
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.interval import IntervalTrigger
import logging

logger = logging.getLogger(__name__)
scheduler = BackgroundScheduler()


def start_scheduler(app):
    """Start background scheduler with app context."""

    def refresh_lb():
        with app.app_context():
            try:
                from app.services.leaderboard_service import refresh_leaderboard
                refresh_leaderboard()
                logger.info("[Scheduler] Leaderboard refreshed")
            except Exception as e:
                logger.error(f"[Scheduler] Leaderboard refresh failed: {e}")

    def auto_cve():
        with app.app_context():
            try:
                from app.services.cve_service import fetch_recent_cves
                keywords = ["kubernetes", "docker", "aws", "terraform", "jenkins"]
                for kw in keywords:
                    fetch_recent_cves(keyword=kw, max_results=10)
                logger.info("[Scheduler] CVE auto-fetch completed")
            except Exception as e:
                logger.error(f"[Scheduler] CVE fetch failed: {e}")

    scheduler.add_job(refresh_lb, IntervalTrigger(minutes=15), id="refresh_leaderboard", replace_existing=True)
    scheduler.add_job(auto_cve, IntervalTrigger(hours=6), id="auto_cve_fetch", replace_existing=True)

    if not scheduler.running:
        scheduler.start()
        logger.info("[Scheduler] Started")
