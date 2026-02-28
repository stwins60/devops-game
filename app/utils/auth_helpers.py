"""Auth utility helpers."""
from functools import wraps
from flask import redirect, url_for, jsonify, request
from flask_jwt_extended import verify_jwt_in_request, get_jwt_identity
from app.models.user import User


def current_user():
    try:
        verify_jwt_in_request(locations=["cookies", "headers"])
        uid = int(get_jwt_identity())
        return User.query.get(uid)
    except Exception:
        return None


def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        user = current_user()
        if not user:
            if request.is_json:
                return jsonify({"error": "Unauthorized"}), 401
            return redirect(url_for("auth.login"))
        return f(*args, **kwargs)
    return decorated


def admin_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        user = current_user()
        if not user or not user.is_admin:
            if request.is_json:
                return jsonify({"error": "Forbidden"}), 403
            return redirect(url_for("auth.login"))
        return f(*args, **kwargs)
    return decorated
