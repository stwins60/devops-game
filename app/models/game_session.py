from datetime import datetime, timezone
from app import db
import json


class GameSession(db.Model):
    """One play-attempt of a scenario by a user."""
    __tablename__ = "game_sessions"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    scenario_id = db.Column(db.Integer, db.ForeignKey("scenarios.id"), nullable=False)
    scenario_version = db.Column(db.Integer, nullable=False, default=1)

    # Mode flags
    timed_mode = db.Column(db.Boolean, default=False, nullable=False)
    time_limit_seconds = db.Column(db.Integer, nullable=True)   # null = untimed
    time_elapsed_seconds = db.Column(db.Integer, nullable=True) # how long player took

    # Red vs Blue
    rvb_room = db.Column(db.String(64), nullable=True)  # room identifier when in RvB
    player_team = db.Column(db.String(8), nullable=True)  # "RED" | "BLUE"

    # Status
    status = db.Column(db.String(16), default="IN_PROGRESS", nullable=False)
    # IN_PROGRESS | SUBMITTED | GRADED | TIMED_OUT | ABANDONED

    started_at = db.Column(db.DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    submitted_at = db.Column(db.DateTime(timezone=True), nullable=True)
    graded_at = db.Column(db.DateTime(timezone=True), nullable=True)

    xp_awarded = db.Column(db.Integer, default=0, nullable=False)

    # Relationships
    user = db.relationship("User", back_populates="sessions")
    scenario = db.relationship("Scenario", back_populates="sessions")
    submission = db.relationship("Submission", back_populates="session", uselist=False)

    def to_dict(self):
        return {
            "id": self.id,
            "user_id": self.user_id,
            "scenario_id": self.scenario_id,
            "scenario_version": self.scenario_version,
            "timed_mode": self.timed_mode,
            "time_limit_seconds": self.time_limit_seconds,
            "time_elapsed_seconds": self.time_elapsed_seconds,
            "rvb_room": self.rvb_room,
            "player_team": self.player_team,
            "status": self.status,
            "started_at": self.started_at.isoformat() if self.started_at else None,
            "submitted_at": self.submitted_at.isoformat() if self.submitted_at else None,
            "graded_at": self.graded_at.isoformat() if self.graded_at else None,
            "xp_awarded": self.xp_awarded,
        }


class Submission(db.Model):
    """Player solution text + grading result for a session."""
    __tablename__ = "submissions"

    id = db.Column(db.Integer, primary_key=True)
    session_id = db.Column(db.Integer, db.ForeignKey("game_sessions.id"), unique=True, nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    scenario_id = db.Column(db.Integer, db.ForeignKey("scenarios.id"), nullable=False)

    # Player's raw answer
    solution_text = db.Column(db.Text, nullable=False)

    # Grading output (full JSON from Bedrock)
    grading_result = db.Column(db.Text, nullable=True)   # JSON string

    # Parsed scores
    score_correctness = db.Column(db.Integer, nullable=True)
    score_security = db.Column(db.Integer, nullable=True)
    score_least_privilege = db.Column(db.Integer, nullable=True)
    score_production_safety = db.Column(db.Integer, nullable=True)
    score_total = db.Column(db.Integer, nullable=True)
    verdict = db.Column(db.String(8), nullable=True)     # "PASS" | "FAIL"

    created_at = db.Column(db.DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

    # Relationships
    session = db.relationship("GameSession", back_populates="submission")
    user = db.relationship("User", back_populates="submissions")

    def get_grading_result(self) -> dict:
        if not self.grading_result:
            return {}
        return json.loads(self.grading_result)

    def set_grading_result(self, data: dict):
        self.grading_result = json.dumps(data)

    def to_dict(self):
        return {
            "id": self.id,
            "session_id": self.session_id,
            "user_id": self.user_id,
            "scenario_id": self.scenario_id,
            "score_correctness": self.score_correctness,
            "score_security": self.score_security,
            "score_least_privilege": self.score_least_privilege,
            "score_production_safety": self.score_production_safety,
            "score_total": self.score_total,
            "verdict": self.verdict,
            "grading_result": self.get_grading_result(),
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }
