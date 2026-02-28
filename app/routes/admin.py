"""Admin dashboard routes — scenario generation, user management, CVE fetch."""
import re
from datetime import datetime, timezone
from flask import Blueprint, request, jsonify, render_template, redirect, url_for, flash
from flask_jwt_extended import jwt_required, get_jwt_identity, verify_jwt_in_request

from app import db
from app.models.user import User
from app.models.scenario import Scenario, ScenarioVersion
from app.models.game_session import GameSession, Submission
from app.services import bedrock_service, cve_service
from app.services.leaderboard_service import refresh_leaderboard

admin_bp = Blueprint("admin", __name__)


def _require_admin():
    try:
        verify_jwt_in_request(locations=["cookies", "headers"])
        uid = int(get_jwt_identity())
        user = User.query.get(uid)
        if not user or not user.is_admin:
            return None
        return user
    except Exception:
        return None


def _slugify(title: str, scenario_id: int = None) -> str:
    slug = re.sub(r"[^\w\s-]", "", title.lower()).strip()
    slug = re.sub(r"[\s_-]+", "-", slug)[:80]
    if scenario_id:
        slug = f"{slug}-{scenario_id}"
    return slug


# ── Dashboard ──────────────────────────────────────────────────────────────────

@admin_bp.route("/")
@admin_bp.route("/dashboard")
def dashboard():
    admin = _require_admin()
    if not admin:
        return redirect(url_for("auth.login"))

    total_users = User.query.count()
    total_scenarios = Scenario.query.count()
    total_sessions = GameSession.query.count()
    total_submissions = Submission.query.count()
    recent_submissions = (
        Submission.query.order_by(Submission.created_at.desc()).limit(10).all()
    )
    scenarios = Scenario.query.order_by(Scenario.created_at.desc()).all()
    users = User.query.order_by(User.created_at.desc()).all()

    return render_template(
        "admin/dashboard.html",
        admin=admin,
        stats={
            "total_users": total_users,
            "total_scenarios": total_scenarios,
            "total_sessions": total_sessions,
            "total_submissions": total_submissions,
        },
        recent_submissions=recent_submissions,
        scenarios=scenarios,
        users=users,
    )


# ── Scenario generation ────────────────────────────────────────────────────────

@admin_bp.route("/scenarios/generate", methods=["GET", "POST"])
def generate_scenario():
    admin = _require_admin()
    if not admin:
        return redirect(url_for("auth.login"))

    if request.method == "GET":
        cves = cve_service.get_cached_cves(limit=20)
        return render_template("admin/generate.html", admin=admin, cves=cves)

    data = request.get_json() or request.form
    difficulty = data.get("difficulty", "Intermediate")
    compliance = data.get("compliance") or None
    team_target = data.get("team_target") or None
    cve_input = data.get("cve_tags", "")
    cve_tags = [c.strip() for c in cve_input.split(",") if c.strip()] if cve_input else []

    try:
        result = bedrock_service.generate_scenario(
            role="ADMIN",
            difficulty=difficulty,
            cve_tags=cve_tags or None,
            compliance=compliance,
            team_target=team_target,
        )
    except Exception as e:
        return jsonify({"error": str(e)}), 500

    if "error" in result:
        return jsonify(result), 400

    s_data = result.get("scenario", {})
    incident = s_data.get("incident", {})
    title = incident.get("title", "Untitled Scenario")

    scenario = Scenario(
        title=title,
        slug=_slugify(title),
        version=1,
        difficulty=s_data.get("difficulty", difficulty),
        incident_type=incident.get("incident_type", "Unknown"),
        severity=incident.get("severity", "High"),
        team_target=team_target,
        compliance=compliance,
        created_by=admin.id,
    )
    scenario.set_payload(s_data)
    scenario.set_cve_tags(cve_tags)
    db.session.add(scenario)
    db.session.flush()  # get ID for slug

    scenario.slug = _slugify(title, scenario.id)

    # Save first version snapshot
    version_record = ScenarioVersion(
        scenario_id=scenario.id,
        version=1,
        payload_snapshot=scenario.payload,
        change_notes="Initial generation",
        created_by=admin.id,
    )
    db.session.add(version_record)
    db.session.commit()

    if request.is_json:
        return jsonify({"success": True, "scenario_id": scenario.id, "title": title})

    return redirect(url_for("admin.dashboard"))


# ── Scenario versioning ────────────────────────────────────────────────────────

@admin_bp.route("/scenarios/<int:scenario_id>/regenerate", methods=["POST"])
def regenerate_scenario(scenario_id):
    admin = _require_admin()
    if not admin:
        return jsonify({"error": "Unauthorized"}), 403

    scenario = Scenario.query.get_or_404(scenario_id)
    data = request.get_json() or {}
    change_notes = data.get("notes", "Admin regeneration")

    try:
        result = bedrock_service.generate_scenario(
            role="ADMIN",
            difficulty=scenario.difficulty,
            cve_tags=scenario.get_cve_tags() or None,
            compliance=scenario.compliance,
            team_target=scenario.team_target,
        )
    except Exception as e:
        return jsonify({"error": str(e)}), 500

    if "error" in result:
        return jsonify(result), 400

    s_data = result.get("scenario", {})

    # Snapshot current version
    snap = ScenarioVersion(
        scenario_id=scenario.id,
        version=scenario.version,
        payload_snapshot=scenario.payload,
        change_notes=f"Archived before v{scenario.version + 1}: {change_notes}",
        created_by=admin.id,
    )
    db.session.add(snap)

    # Update to new version
    scenario.version += 1
    scenario.set_payload(s_data)
    scenario.updated_at = datetime.now(timezone.utc)

    new_snap = ScenarioVersion(
        scenario_id=scenario.id,
        version=scenario.version,
        payload_snapshot=scenario.payload,
        change_notes=change_notes,
        created_by=admin.id,
    )
    db.session.add(new_snap)
    db.session.commit()

    return jsonify({"success": True, "version": scenario.version})


@admin_bp.route("/scenarios/<int:scenario_id>/versions")
def scenario_versions(scenario_id):
    admin = _require_admin()
    if not admin:
        return jsonify({"error": "Unauthorized"}), 403
    scenario = Scenario.query.get_or_404(scenario_id)
    versions = scenario.versions.order_by(ScenarioVersion.version.desc()).all()
    return jsonify([
        {
            "version": v.version,
            "change_notes": v.change_notes,
            "created_at": v.created_at.isoformat() if v.created_at else None,
        }
        for v in versions
    ])


@admin_bp.route("/scenarios/<int:scenario_id>/toggle", methods=["POST"])
def toggle_scenario(scenario_id):
    admin = _require_admin()
    if not admin:
        return jsonify({"error": "Unauthorized"}), 403
    scenario = Scenario.query.get_or_404(scenario_id)
    scenario.is_active = not scenario.is_active
    db.session.commit()
    return jsonify({"is_active": scenario.is_active})


# ── User management ────────────────────────────────────────────────────────────

@admin_bp.route("/users/<int:user_id>/toggle", methods=["POST"])
def toggle_user(user_id):
    admin = _require_admin()
    if not admin:
        return jsonify({"error": "Unauthorized"}), 403
    user = User.query.get_or_404(user_id)
    if user.id == admin.id:
        return jsonify({"error": "Cannot disable yourself"}), 400
    user.is_active = not user.is_active
    db.session.commit()
    return jsonify({"is_active": user.is_active})


@admin_bp.route("/users/<int:user_id>/promote", methods=["POST"])
def promote_user(user_id):
    admin = _require_admin()
    if not admin:
        return jsonify({"error": "Unauthorized"}), 403
    user = User.query.get_or_404(user_id)
    user.role = "ADMIN" if user.role == "USER" else "USER"
    db.session.commit()
    return jsonify({"role": user.role})


# ── CVE management ─────────────────────────────────────────────────────────────

@admin_bp.route("/cve/fetch", methods=["POST"])
def fetch_cves():
    admin = _require_admin()
    if not admin:
        return jsonify({"error": "Unauthorized"}), 403
    data = request.get_json() or {}
    keyword = data.get("keyword", "kubernetes")
    results = cve_service.fetch_recent_cves(keyword=keyword, max_results=20)
    return jsonify({"fetched": len(results), "cves": results})


@admin_bp.route("/cve/list")
def list_cves():
    admin = _require_admin()
    if not admin:
        return jsonify({"error": "Unauthorized"}), 403
    severity = request.args.get("severity")
    cves = cve_service.get_cached_cves(severity=severity, limit=100)
    return jsonify(cves)


# ── Leaderboard refresh ────────────────────────────────────────────────────────

@admin_bp.route("/leaderboard/refresh", methods=["POST"])
def admin_refresh_leaderboard():
    admin = _require_admin()
    if not admin:
        return jsonify({"error": "Unauthorized"}), 403
    refresh_leaderboard()
    return jsonify({"success": True})
