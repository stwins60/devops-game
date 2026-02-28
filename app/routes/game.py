"""Game routes — lobby, play, submit, grade, Red vs Blue."""
import os
import uuid
from datetime import datetime, timezone
from flask import Blueprint, request, jsonify, render_template, redirect, url_for, abort
from flask_jwt_extended import jwt_required, get_jwt_identity, verify_jwt_in_request

from app import db
from app.models.user import User
from app.models.scenario import Scenario, ScenarioVersion
from app.models.game_session import GameSession, Submission
from app.models.leaderboard import RvBMatch
from app.services import bedrock_service, xp_service
from app.utils.auth_helpers import current_user, admin_required

game_bp = Blueprint("game", __name__)

TIMED_MODE_SECONDS = int(os.getenv("TIMED_MODE_SECONDS", 600))


def _get_current_user():
    try:
        verify_jwt_in_request(locations=["cookies", "headers"])
        uid = int(get_jwt_identity())
        return User.query.get(uid)
    except Exception:
        return None


# ── Lobby ──────────────────────────────────────────────────────────────────────

@game_bp.route("/")
@game_bp.route("/lobby")
def lobby():
    user = _get_current_user()
    if not user:
        return redirect(url_for("auth.login"))
    
    page = request.args.get('page', 1, type=int)
    per_page = 12  # scenarios per page
    
    pagination = Scenario.query.filter_by(is_active=True).order_by(Scenario.id.asc()).paginate(
        page=page, per_page=per_page, error_out=False
    )
    
    progress = xp_service.get_user_progress(user)
    return render_template("game/lobby.html", user=user, pagination=pagination, progress=progress)


# ── Play a scenario ────────────────────────────────────────────────────────────

@game_bp.route("/play/<int:scenario_id>", methods=["GET"])
def play(scenario_id):
    user = _get_current_user()
    if not user:
        return redirect(url_for("auth.login"))

    scenario = Scenario.query.filter_by(id=scenario_id, is_active=True).first_or_404()
    timed = request.args.get("timed", "false").lower() == "true"

    session = GameSession(
        user_id=user.id,
        scenario_id=scenario.id,
        scenario_version=scenario.version,
        timed_mode=timed,
        time_limit_seconds=TIMED_MODE_SECONDS if timed else None,
        status="IN_PROGRESS",
    )
    db.session.add(session)
    db.session.commit()

    payload = scenario.get_payload()
    return render_template(
        "game/play.html",
        user=user,
        scenario=scenario,
        payload=payload,
        session=session,
        timed=timed,
        time_limit=TIMED_MODE_SECONDS if timed else None,
    )


# ── Submit solution ────────────────────────────────────────────────────────────

@game_bp.route("/submit/<int:session_id>", methods=["POST"])
def submit(session_id):
    user = _get_current_user()
    if not user:
        return jsonify({"error": "Unauthorized"}), 401

    session = GameSession.query.filter_by(id=session_id, user_id=user.id).first_or_404()
    if session.status not in ("IN_PROGRESS",):
        return jsonify({"error": "Session already submitted"}), 400

    data = request.get_json() or {}
    solution_text = (data.get("solution") or "").strip()
    if not solution_text:
        return jsonify({"error": "Solution cannot be empty"}), 400

    # Calculate elapsed time
    elapsed = int((datetime.now(timezone.utc) - session.started_at).total_seconds())

    # Timed-out check
    if session.timed_mode and session.time_limit_seconds and elapsed > session.time_limit_seconds + 10:
        session.status = "TIMED_OUT"
        db.session.commit()
        return jsonify({"error": "Time limit exceeded", "status": "TIMED_OUT"}), 400

    session.status = "SUBMITTED"
    session.submitted_at = datetime.now(timezone.utc)
    session.time_elapsed_seconds = elapsed

    # Grade via Bedrock
    scenario = session.scenario
    try:
        grading_result = bedrock_service.grade_solution(
            scenario_payload=scenario.get_payload(),
            player_solution=solution_text,
        )
    except Exception as e:
        return jsonify({"error": f"Grading failed: {str(e)}"}), 500

    score = grading_result.get("score", {})
    verdict = grading_result.get("verdict", "FAIL")

    submission = Submission(
        session_id=session.id,
        user_id=user.id,
        scenario_id=scenario.id,
        solution_text=solution_text,
        score_correctness=score.get("correctness", 0),
        score_security=score.get("security_posture", 0),
        score_least_privilege=score.get("least_privilege", 0),
        score_production_safety=score.get("production_safety", 0),
        score_total=score.get("total", 0),
        verdict=verdict,
    )
    submission.set_grading_result(grading_result)
    db.session.add(submission)

    session.status = "GRADED"
    session.graded_at = datetime.now(timezone.utc)

    # Update scenario stats
    scenario.times_played += 1
    if verdict == "PASS":
        scenario.times_passed += 1
    all_scores = [s.score_total for s in scenario.sessions.join(Submission, GameSession.id == Submission.session_id) if s]
    scenario.avg_score = (scenario.avg_score * (scenario.times_played - 1) + submission.score_total) / scenario.times_played

    # Update user stats
    user.total_scenarios += 1
    if verdict == "PASS":
        user.total_passed += 1
    else:
        user.total_failed += 1

    db.session.commit()

    # Award XP
    xp_gained = xp_service.award_xp(
        user=user,
        session=session,
        score_total=submission.score_total,
        verdict=verdict,
        time_elapsed=elapsed,
        time_limit=session.time_limit_seconds,
    )
    session.xp_awarded = xp_gained
    db.session.commit()

    return jsonify({
        "verdict": verdict,
        "score": score,
        "xp_awarded": xp_gained,
        "level": user.level,
        "analysis": grading_result.get("analysis", {}),
    })


# ── Red vs Blue ────────────────────────────────────────────────────────────────

@game_bp.route("/rvb/create", methods=["POST"])
def rvb_create():
    user = _get_current_user()
    if not user:
        return jsonify({"error": "Unauthorized"}), 401

    data = request.get_json() or {}
    scenario_id = data.get("scenario_id")
    scenario = Scenario.query.filter_by(id=scenario_id, is_active=True).first_or_404()

    room = str(uuid.uuid4())[:8].upper()
    match = RvBMatch(
        room=room,
        scenario_id=scenario.id,
        red_user_id=user.id,
        status="WAITING",
    )
    db.session.add(match)
    db.session.commit()

    return jsonify({"room": room, "join_url": url_for("game.rvb_room", room=room, _external=True)})


@game_bp.route("/rvb/join/<room>", methods=["POST"])
def rvb_join(room):
    user = _get_current_user()
    if not user:
        return jsonify({"error": "Unauthorized"}), 401

    match = RvBMatch.query.filter_by(room=room).first_or_404()
    if match.blue_user_id:
        return jsonify({"error": "Room full"}), 409
    if match.red_user_id == user.id:
        return jsonify({"error": "Cannot join your own room"}), 400

    match.blue_user_id = user.id
    match.status = "IN_PROGRESS"
    match.started_at = datetime.now(timezone.utc)
    db.session.commit()
    return jsonify({"room": room, "status": "IN_PROGRESS"})


@game_bp.route("/rvb/<room>", methods=["GET"])
def rvb_room(room):
    user = _get_current_user()
    if not user:
        return redirect(url_for("auth.login"))
    match = RvBMatch.query.filter_by(room=room).first_or_404()
    scenario = match.scenario
    return render_template(
        "game/rvb.html", user=user, match=match, scenario=scenario
    )


@game_bp.route("/rvb/submit/<room>", methods=["POST"])
def rvb_submit(room):
    user = _get_current_user()
    if not user:
        return jsonify({"error": "Unauthorized"}), 401

    match = RvBMatch.query.filter_by(room=room).first_or_404()
    if match.status != "IN_PROGRESS":
        return jsonify({"error": "Match not active"}), 400

    data = request.get_json() or {}
    solution_text = (data.get("solution") or "").strip()
    if not solution_text:
        return jsonify({"error": "Solution required"}), 400

    # Determine team
    if user.id == match.red_user_id:
        team = "RED"
    elif user.id == match.blue_user_id:
        team = "BLUE"
    else:
        return jsonify({"error": "Not in this match"}), 403

    scenario = match.scenario
    try:
        grading_result = bedrock_service.grade_solution(
            scenario_payload=scenario.get_payload(),
            player_solution=solution_text,
        )
    except Exception as e:
        return jsonify({"error": str(e)}), 500

    score_total = grading_result.get("score", {}).get("total", 0)

    if team == "RED":
        match.red_score = score_total
    else:
        match.blue_score = score_total

    # If both submitted
    if match.red_score is not None and match.blue_score is not None:
        if match.red_score > match.blue_score:
            match.winner_team = "RED"
        elif match.blue_score > match.red_score:
            match.winner_team = "BLUE"
        else:
            match.winner_team = "DRAW"
        match.status = "COMPLETED"
        match.ended_at = datetime.now(timezone.utc)

    db.session.commit()

    return jsonify({
        "team": team,
        "score": grading_result.get("score", {}),
        "verdict": grading_result.get("verdict", "FAIL"),
        "match_status": match.status,
        "winner": match.winner_team,
    })
