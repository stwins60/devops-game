from datetime import datetime, timezone
from app import db


class LeaderboardEntry(db.Model):
    """Materialised leaderboard snapshot (refreshed periodically)."""
    __tablename__ = "leaderboard_entries"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    period = db.Column(db.String(16), nullable=False)   # "ALL_TIME" | "WEEKLY" | "MONTHLY"
    rank = db.Column(db.Integer, nullable=False)
    xp = db.Column(db.Integer, nullable=False)
    level = db.Column(db.Integer, nullable=False)
    total_passed = db.Column(db.Integer, nullable=False)
    avg_score = db.Column(db.Float, nullable=False)
    snapshot_at = db.Column(db.DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

    user = db.relationship("User")

    def to_dict(self):
        return {
            "rank": self.rank,
            "user_id": self.user_id,
            "username": self.user.username if self.user else "—",
            "level": self.level,
            "xp": self.xp,
            "total_passed": self.total_passed,
            "avg_score": round(self.avg_score, 1),
            "period": self.period,
        }


class RvBMatch(db.Model):
    """Red vs Blue team match result."""
    __tablename__ = "rvb_matches"

    id = db.Column(db.Integer, primary_key=True)
    room = db.Column(db.String(64), unique=True, nullable=False, index=True)
    scenario_id = db.Column(db.Integer, db.ForeignKey("scenarios.id"), nullable=False)

    red_user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    blue_user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)

    red_score = db.Column(db.Integer, nullable=True)
    blue_score = db.Column(db.Integer, nullable=True)
    winner_team = db.Column(db.String(8), nullable=True)  # "RED" | "BLUE" | "DRAW"

    status = db.Column(db.String(16), default="WAITING", nullable=False)
    # WAITING | IN_PROGRESS | COMPLETED

    started_at = db.Column(db.DateTime(timezone=True), nullable=True)
    ended_at = db.Column(db.DateTime(timezone=True), nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

    red_user = db.relationship("User", foreign_keys=[red_user_id])
    blue_user = db.relationship("User", foreign_keys=[blue_user_id])
    scenario = db.relationship("Scenario")

    def to_dict(self):
        return {
            "room": self.room,
            "scenario_id": self.scenario_id,
            "red_user": self.red_user.username if self.red_user else None,
            "blue_user": self.blue_user.username if self.blue_user else None,
            "red_score": self.red_score,
            "blue_score": self.blue_score,
            "winner_team": self.winner_team,
            "status": self.status,
        }


class CVEEntry(db.Model):
    """Cached CVE records pulled from NVD API."""
    __tablename__ = "cve_entries"

    id = db.Column(db.Integer, primary_key=True)
    cve_id = db.Column(db.String(32), unique=True, nullable=False, index=True)
    description = db.Column(db.Text, nullable=True)
    cvss_score = db.Column(db.Float, nullable=True)
    severity = db.Column(db.String(12), nullable=True)   # LOW | MEDIUM | HIGH | CRITICAL
    published_date = db.Column(db.String(32), nullable=True)
    raw_json = db.Column(db.Text, nullable=True)
    fetched_at = db.Column(db.DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

    def to_dict(self):
        return {
            "cve_id": self.cve_id,
            "description": self.description,
            "cvss_score": self.cvss_score,
            "severity": self.severity,
            "published_date": self.published_date,
            "fetched_at": self.fetched_at.isoformat() if self.fetched_at else None,
        }
