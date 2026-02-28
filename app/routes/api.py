"""JSON REST API endpoints."""
from flask import Blueprint, jsonify, request
from flask_jwt_extended import jwt_required, get_jwt_identity

from app.models.user import User
from app.models.scenario import Scenario
from app.models.game_session import Submission
from app.services.cve_service import get_cached_cves, search_cve
from app.services.leaderboard_service import get_leaderboard
from app.services.xp_service import get_user_progress

api_bp = Blueprint("api", __name__)


@api_bp.route("/scenarios")
@jwt_required()
def api_scenarios():
    difficulty = request.args.get("difficulty")
    q = Scenario.query.filter_by(is_active=True)
    if difficulty:
        q = q.filter_by(difficulty=difficulty)
    scenarios = q.order_by(Scenario.created_at.desc()).all()
    return jsonify([s.to_dict() for s in scenarios])


@api_bp.route("/scenarios/<int:sid>")
@jwt_required()
def api_scenario(sid):
    scenario = Scenario.query.get_or_404(sid)
    return jsonify(scenario.to_dict(include_payload=True))


@api_bp.route("/leaderboard")
@jwt_required()
def api_leaderboard():
    period = request.args.get("period", "ALL_TIME")
    limit = min(int(request.args.get("limit", 50)), 100)
    return jsonify(get_leaderboard(period=period, limit=limit))


@api_bp.route("/me/progress")
@jwt_required()
def api_progress():
    uid = int(get_jwt_identity())
    user = User.query.get_or_404(uid)
    return jsonify(get_user_progress(user))


@api_bp.route("/me/history")
@jwt_required()
def api_history():
    uid = int(get_jwt_identity())
    subs = Submission.query.filter_by(user_id=uid).order_by(Submission.created_at.desc()).limit(20).all()
    return jsonify([s.to_dict() for s in subs])


@api_bp.route("/cve")
@jwt_required()
def api_cve_list():
    severity = request.args.get("severity")
    cves = get_cached_cves(severity=severity, limit=50)
    return jsonify(cves)


@api_bp.route("/cve/<cve_id>")
@jwt_required()
def api_cve_lookup(cve_id):
    result = search_cve(cve_id)
    if not result:
        return jsonify({"error": "CVE not found"}), 404
    return jsonify(result)
