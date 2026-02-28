from datetime import datetime, timezone
from app import db
import bcrypt


class User(db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(64), unique=True, nullable=False, index=True)
    email = db.Column(db.String(120), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(128), nullable=False)
    role = db.Column(db.String(16), nullable=False, default="USER")   # "ADMIN" | "USER"
    team = db.Column(db.String(8), nullable=True)                     # "RED" | "BLUE" | None
    is_active = db.Column(db.Boolean, default=True, nullable=False)

    # XP / Progression
    xp = db.Column(db.Integer, default=0, nullable=False)
    level = db.Column(db.Integer, default=1, nullable=False)
    streak = db.Column(db.Integer, default=0, nullable=False)        # consecutive daily solves
    last_played_at = db.Column(db.DateTime(timezone=True), nullable=True)

    # Aggregated stats
    total_scenarios = db.Column(db.Integer, default=0, nullable=False)
    total_passed = db.Column(db.Integer, default=0, nullable=False)
    total_failed = db.Column(db.Integer, default=0, nullable=False)
    fastest_solve_seconds = db.Column(db.Integer, nullable=True)

    created_at = db.Column(db.DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    updated_at = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    # Relationships
    sessions = db.relationship("GameSession", back_populates="user", lazy="dynamic")
    submissions = db.relationship("Submission", back_populates="user", lazy="dynamic")

    # ── Auth helpers ───────────────────────────────────────────────────────────
    def set_password(self, plain: str):
        self.password_hash = bcrypt.hashpw(plain.encode(), bcrypt.gensalt()).decode()

    def check_password(self, plain: str) -> bool:
        return bcrypt.checkpw(plain.encode(), self.password_hash.encode())

    # ── Role helpers ───────────────────────────────────────────────────────────
    @property
    def is_admin(self) -> bool:
        return self.role == "ADMIN"

    # ── XP / Level helpers ─────────────────────────────────────────────────────
    @staticmethod
    def xp_for_level(level: int) -> int:
        """XP required to reach `level` (cumulative)."""
        return int(100 * (level ** 1.5))

    def add_xp(self, amount: int):
        self.xp += amount
        # Level-up loop
        while self.xp >= self.xp_for_level(self.level + 1):
            self.level += 1

    def to_dict(self):
        return {
            "id": self.id,
            "username": self.username,
            "email": self.email,
            "role": self.role,
            "team": self.team,
            "xp": self.xp,
            "level": self.level,
            "streak": self.streak,
            "total_scenarios": self.total_scenarios,
            "total_passed": self.total_passed,
            "total_failed": self.total_failed,
            "fastest_solve_seconds": self.fastest_solve_seconds,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }

    def __repr__(self):
        return f"<User {self.username} [{self.role}]>"
