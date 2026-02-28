"""XP, leveling, and difficulty progression logic."""
import os
from app import db
from app.models.user import User
from app.models.game_session import GameSession

XP_PER_PASS = int(os.getenv("XP_PER_PASS", 100))
XP_PER_FAIL = int(os.getenv("XP_PER_FAIL", 10))
XP_BONUS_SPEED = int(os.getenv("XP_BONUS_SPEED", 50))

DIFFICULTY_ORDER = ["Beginner", "Intermediate", "Advanced", "Expert"]

# Minimum solved scenarios at each difficulty to unlock the next
UNLOCK_THRESHOLDS = {
    "Beginner": 3,        # solve 3 Beginner → unlock Intermediate
    "Intermediate": 5,    # solve 5 Intermediate → unlock Advanced
    "Advanced": 8,        # solve 8 Advanced → unlock Expert
}


def award_xp(
    user: User,
    session: GameSession,
    score_total: int,
    verdict: str,
    time_elapsed: int = None,
    time_limit: int = None,
) -> int:
    """Calculate and award XP to user. Returns XP granted."""
    base = XP_PER_PASS if verdict == "PASS" else XP_PER_FAIL

    # Partial credit based on score (0–100)
    partial = int(score_total * 0.5)

    # Speed bonus in timed mode (only on PASS)
    speed_bonus = 0
    if verdict == "PASS" and session.timed_mode and time_elapsed and time_limit:
        if time_elapsed < time_limit:
            ratio = 1 - (time_elapsed / time_limit)
            speed_bonus = int(XP_BONUS_SPEED * ratio)

    # Difficulty multiplier
    difficulty_map = {"Beginner": 1.0, "Intermediate": 1.5, "Advanced": 2.0, "Expert": 3.0}
    difficulty = session.scenario.difficulty if session.scenario else "Beginner"
    multiplier = difficulty_map.get(difficulty, 1.0)

    total_xp = int((base + partial + speed_bonus) * multiplier)
    user.add_xp(total_xp)

    # Update fastest solve
    if verdict == "PASS" and time_elapsed:
        if user.fastest_solve_seconds is None or time_elapsed < user.fastest_solve_seconds:
            user.fastest_solve_seconds = time_elapsed

    db.session.commit()
    return total_xp


def get_recommended_difficulty(user: User) -> str:
    """Return the recommended difficulty for the next scenario based on player history."""
    from app.models.game_session import GameSession, Submission

    current_difficulty = DIFFICULTY_ORDER[0]

    for difficulty in DIFFICULTY_ORDER[:-1]:
        next_difficulty = DIFFICULTY_ORDER[DIFFICULTY_ORDER.index(difficulty) + 1]
        threshold = UNLOCK_THRESHOLDS.get(difficulty, 999)

        # Count passed sessions at this difficulty level
        passed_count = (
            db.session.query(GameSession)
            .join(Submission, GameSession.id == Submission.session_id)
            .filter(
                GameSession.user_id == user.id,
                GameSession.scenario.has(difficulty=difficulty),
                Submission.verdict == "PASS",
            )
            .count()
        )

        if passed_count >= threshold:
            current_difficulty = next_difficulty
        else:
            break

    return current_difficulty


def get_user_progress(user: User) -> dict:
    """Return a progress summary for the user."""
    recommended = get_recommended_difficulty(user)
    xp_next_level = User.xp_for_level(user.level + 1)
    xp_current_level = User.xp_for_level(user.level)
    xp_in_level = user.xp - xp_current_level
    xp_needed = xp_next_level - xp_current_level
    progress_pct = round(xp_in_level / xp_needed * 100, 1) if xp_needed > 0 else 100.0

    return {
        "username": user.username,
        "level": user.level,
        "xp": user.xp,
        "xp_next_level": xp_next_level,
        "xp_progress_pct": progress_pct,
        "streak": user.streak,
        "recommended_difficulty": recommended,
        "total_scenarios": user.total_scenarios,
        "total_passed": user.total_passed,
        "total_failed": user.total_failed,
        "pass_rate": round(user.total_passed / user.total_scenarios * 100, 1)
        if user.total_scenarios
        else 0.0,
    }
