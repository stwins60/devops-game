"""Leaderboard routes."""
from flask import Blueprint, render_template, jsonify, request, redirect, url_for
from flask_jwt_extended import verify_jwt_in_request, get_jwt_identity

from app.models.user import User
from app.services.leaderboard_service import get_leaderboard, get_user_rank

lb_bp = Blueprint("leaderboard", __name__)


def _get_current_user():
    try:
        verify_jwt_in_request(locations=["cookies", "headers"])
        uid = int(get_jwt_identity())
        return User.query.get(uid)
    except Exception:
        return None


@lb_bp.route("/")
def leaderboard():
    user = _get_current_user()
    if not user:
        return redirect(url_for("auth.login"))

    period = request.args.get("period", "ALL_TIME").upper()
    if period not in ("ALL_TIME", "WEEKLY", "MONTHLY"):
        period = "ALL_TIME"

    entries = get_leaderboard(period=period, limit=50)
    user_rank = get_user_rank(user.id, period=period)

    if request.headers.get("Accept") == "application/json":
        return jsonify({"period": period, "entries": entries, "user_rank": user_rank})

    return render_template(
        "leaderboard/index.html",
        user=user,
        entries=entries,
        period=period,
        user_rank=user_rank,
    )
