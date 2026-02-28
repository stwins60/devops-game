"""Leaderboard computation and refresh logic."""
from datetime import datetime, timedelta, timezone
from sqlalchemy import func
from app import db
from app.models.user import User
from app.models.game_session import Submission, GameSession
from app.models.leaderboard import LeaderboardEntry


def _compute_rankings(period: str, since: datetime | None) -> list[dict]:
    """Compute ranked user stats for a period."""
    q = (
        db.session.query(
            User.id,
            User.username,
            User.xp,
            User.level,
            User.total_passed,
            func.avg(Submission.score_total).label("avg_score"),
        )
        .join(Submission, Submission.user_id == User.id, isouter=True)
        .filter(User.is_active == True)
        .group_by(User.id)
        .order_by(User.xp.desc())
    )

    if since:
        q = q.filter(Submission.created_at >= since)

    rows = q.all()
    results = []
    for rank_index, row in enumerate(rows, start=1):
        results.append(
            {
                "rank": rank_index,
                "user_id": row.id,
                "username": row.username,
                "xp": row.xp,
                "level": row.level,
                "total_passed": row.total_passed or 0,
                "avg_score": float(row.avg_score or 0),
                "period": period,
            }
        )
    return results


def refresh_leaderboard():
    """Rebuild leaderboard snapshots for ALL_TIME, MONTHLY, WEEKLY."""
    now = datetime.now(timezone.utc)
    periods = {
        "ALL_TIME": None,
        "MONTHLY": now - timedelta(days=30),
        "WEEKLY": now - timedelta(days=7),
    }

    for period, since in periods.items():
        # Wipe old snapshot
        LeaderboardEntry.query.filter_by(period=period).delete()
        rankings = _compute_rankings(period, since)
        for entry_dict in rankings:
            entry = LeaderboardEntry(
                user_id=entry_dict["user_id"],
                period=period,
                rank=entry_dict["rank"],
                xp=entry_dict["xp"],
                level=entry_dict["level"],
                total_passed=entry_dict["total_passed"],
                avg_score=entry_dict["avg_score"],
                snapshot_at=now,
            )
            db.session.add(entry)
    db.session.commit()


def get_leaderboard(period: str = "ALL_TIME", limit: int = 50) -> list[dict]:
    """Return current leaderboard snapshot."""
    entries = (
        LeaderboardEntry.query.filter_by(period=period.upper())
        .order_by(LeaderboardEntry.rank)
        .limit(limit)
        .all()
    )
    return [e.to_dict() for e in entries]


def get_user_rank(user_id: int, period: str = "ALL_TIME") -> dict | None:
    entry = LeaderboardEntry.query.filter_by(user_id=user_id, period=period.upper()).first()
    return entry.to_dict() if entry else None
