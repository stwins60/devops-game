"""Application entry point."""
from app import create_app, db
from app.scheduler import start_scheduler

app = create_app()

# ── Import all models so Flask-Migrate detects them ────────────────────────
with app.app_context():
    from app.models import user, scenario, game_session, leaderboard  # noqa: F401

# ── Start background scheduler ─────────────────────────────────────────────
start_scheduler(app)


@app.shell_context_processor
def make_shell_context():
    from app.models.user import User
    from app.models.scenario import Scenario
    from app.models.game_session import GameSession, Submission
    from app.models.leaderboard import LeaderboardEntry, RvBMatch, CVEEntry
    return dict(db=db, User=User, Scenario=Scenario, GameSession=GameSession,
                Submission=Submission, LeaderboardEntry=LeaderboardEntry,
                RvBMatch=RvBMatch, CVEEntry=CVEEntry)


if __name__ == "__main__":
    import os
    app.run(
        host="0.0.0.0",
        port=int(os.getenv("PORT", 5000)),
        debug=os.getenv("FLASK_ENV") == "development",
    )
