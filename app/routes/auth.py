"""Authentication routes — register / login / logout / me."""
from flask import Blueprint, request, jsonify, render_template, redirect, url_for, make_response
from flask_jwt_extended import (
    create_access_token,
    jwt_required,
    get_jwt_identity,
    unset_jwt_cookies,
)
from app import db
from app.models.user import User

auth_bp = Blueprint("auth", __name__)


def _get_data():
    """Return JSON body if sent as JSON, otherwise fall back to form data."""
    return request.get_json(silent=True) or request.form


@auth_bp.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "GET":
        return render_template("auth/register.html")

    data = _get_data()
    username = (data.get("username") or "").strip()
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""

    if not username or not email or not password:
        if request.is_json:
            return jsonify({"error": "All fields required"}), 400
        return render_template("auth/register.html", error="All fields required")

    if User.query.filter_by(username=username).first():
        if request.is_json:
            return jsonify({"error": "Username taken"}), 409
        return render_template("auth/register.html", error="Username taken")

    if User.query.filter_by(email=email).first():
        if request.is_json:
            return jsonify({"error": "Email already registered"}), 409
        return render_template("auth/register.html", error="Email already registered")

    # First user becomes ADMIN
    role = "ADMIN" if User.query.count() == 0 else "USER"
    user = User(username=username, email=email, role=role)
    user.set_password(password)
    db.session.add(user)
    db.session.commit()

    token = create_access_token(identity=str(user.id))
    resp = make_response(redirect(url_for("game.lobby")))
    resp.set_cookie("access_token_cookie", token, httponly=True, samesite="Lax")
    return resp


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "GET":
        return render_template("auth/login.html")

    data = _get_data()
    username = (data.get("username") or "").strip()
    password = data.get("password") or ""

    user = User.query.filter_by(username=username).first()
    if not user or not user.check_password(password):
        if request.is_json:
            return jsonify({"error": "Invalid credentials"}), 401
        return render_template("auth/login.html", error="Invalid credentials")

    if not user.is_active:
        if request.is_json:
            return jsonify({"error": "Account disabled"}), 403
        return render_template("auth/login.html", error="Account disabled")

    token = create_access_token(identity=str(user.id))
    resp = make_response(redirect(url_for("game.lobby")))
    resp.set_cookie("access_token_cookie", token, httponly=True, samesite="Lax")
    return resp


@auth_bp.route("/logout")
def logout():
    resp = make_response(redirect(url_for("auth.login")))
    unset_jwt_cookies(resp)
    resp.delete_cookie("access_token_cookie")
    return resp


@auth_bp.route("/me")
@jwt_required()
def me():
    uid = int(get_jwt_identity())
    user = User.query.get_or_404(uid)
    return jsonify(user.to_dict())
