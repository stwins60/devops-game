from datetime import datetime, timezone
from app import db
import json


class Scenario(db.Model):
    __tablename__ = "scenarios"

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)
    slug = db.Column(db.String(220), unique=True, nullable=False, index=True)  # url-friendly
    version = db.Column(db.Integer, default=1, nullable=False)                 # scenario versioning

    # Categorisation
    difficulty = db.Column(db.String(16), nullable=False)  # Beginner | Intermediate | Advanced | Expert
    incident_type = db.Column(db.String(80), nullable=False)
    severity = db.Column(db.String(12), nullable=False)    # Low | Medium | High | Critical

    # Red vs Blue tagging
    team_target = db.Column(db.String(8), nullable=True)   # "RED" | "BLUE" | None (any)

    # CVE integration - stored as JSON array string e.g. '["CVE-2021-44228"]'
    cve_tags = db.Column(db.Text, nullable=True, default="[]")

    # Full generated JSON payload from Bedrock (the scenario body)
    payload = db.Column(db.Text, nullable=False)           # JSON string

    # Compliance frameworks involved
    compliance = db.Column(db.String(200), nullable=True)  # comma-separated

    # Stats
    times_played = db.Column(db.Integer, default=0, nullable=False)
    times_passed = db.Column(db.Integer, default=0, nullable=False)
    avg_score = db.Column(db.Float, default=0.0, nullable=False)

    is_active = db.Column(db.Boolean, default=True, nullable=False)
    created_by = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    updated_at = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    # Version history is tracked via ScenarioVersion table
    versions = db.relationship("ScenarioVersion", back_populates="scenario", lazy="dynamic")
    sessions = db.relationship("GameSession", back_populates="scenario", lazy="dynamic")

    # ── Helpers ────────────────────────────────────────────────────────────────
    def get_payload(self) -> dict:
        return json.loads(self.payload)

    def set_payload(self, data: dict):
        self.payload = json.dumps(data)

    def get_cve_tags(self) -> list:
        try:
            return json.loads(self.cve_tags or "[]")
        except Exception:
            return []

    def set_cve_tags(self, tags: list):
        self.cve_tags = json.dumps(tags)

    @property
    def pass_rate(self) -> float:
        if self.times_played == 0:
            return 0.0
        return round(self.times_passed / self.times_played * 100, 1)

    def to_dict(self, include_payload=False):
        d = {
            "id": self.id,
            "title": self.title,
            "slug": self.slug,
            "version": self.version,
            "difficulty": self.difficulty,
            "incident_type": self.incident_type,
            "severity": self.severity,
            "team_target": self.team_target,
            "cve_tags": self.get_cve_tags(),
            "compliance": self.compliance,
            "times_played": self.times_played,
            "times_passed": self.times_passed,
            "pass_rate": self.pass_rate,
            "avg_score": self.avg_score,
            "is_active": self.is_active,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }
        if include_payload:
            d["payload"] = self.get_payload()
        return d

    def __repr__(self):
        return f"<Scenario {self.slug} v{self.version}>"


class ScenarioVersion(db.Model):
    """Immutable snapshot of a scenario at each version bump."""
    __tablename__ = "scenario_versions"

    id = db.Column(db.Integer, primary_key=True)
    scenario_id = db.Column(db.Integer, db.ForeignKey("scenarios.id"), nullable=False)
    version = db.Column(db.Integer, nullable=False)
    payload_snapshot = db.Column(db.Text, nullable=False)    # JSON snapshot
    change_notes = db.Column(db.Text, nullable=True)
    created_by = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

    scenario = db.relationship("Scenario", back_populates="versions")

    def __repr__(self):
        return f"<ScenarioVersion scenario={self.scenario_id} v{self.version}>"
