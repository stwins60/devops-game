"""CVE auto-fetch service using NVD REST API v2."""
import os
import json
import requests
from datetime import datetime, timezone
from app import db
from app.models.leaderboard import CVEEntry

NVD_BASE = "https://services.nvd.nist.gov/rest/json/cves/2.0"
NVD_API_KEY = os.getenv("NVD_API_KEY", "")


def _severity_from_score(score: float) -> str:
    if score is None:
        return "UNKNOWN"
    if score >= 9.0:
        return "CRITICAL"
    if score >= 7.0:
        return "HIGH"
    if score >= 4.0:
        return "MEDIUM"
    return "LOW"


def fetch_recent_cves(keyword: str = "kubernetes", max_results: int = 20) -> list[dict]:
    """Fetch recent CVEs from NVD, cache in DB, return list of dicts."""
    headers = {}
    if NVD_API_KEY:
        headers["apiKey"] = NVD_API_KEY

    params = {"keywordSearch": keyword, "resultsPerPage": max_results}
    try:
        resp = requests.get(NVD_BASE, params=params, headers=headers, timeout=15)
        resp.raise_for_status()
        data = resp.json()
    except Exception as e:
        return [{"error": str(e)}]

    results = []
    for item in data.get("vulnerabilities", []):
        cve = item.get("cve", {})
        cve_id = cve.get("id", "")
        descriptions = cve.get("descriptions", [])
        desc = next((d["value"] for d in descriptions if d["lang"] == "en"), "")

        # CVSS score
        score = None
        metrics = cve.get("metrics", {})
        for key in ("cvssMetricV31", "cvssMetricV30", "cvssMetricV2"):
            if key in metrics and metrics[key]:
                score = metrics[key][0]["cvssData"].get("baseScore")
                break

        published = cve.get("published", "")

        entry = CVEEntry.query.filter_by(cve_id=cve_id).first()
        if not entry:
            entry = CVEEntry(cve_id=cve_id)
            db.session.add(entry)

        entry.description = desc[:2000]
        entry.cvss_score = score
        entry.severity = _severity_from_score(score)
        entry.published_date = published[:10] if published else None
        entry.raw_json = json.dumps(item)[:8000]
        entry.fetched_at = datetime.now(timezone.utc)

        results.append(entry.to_dict())

    db.session.commit()
    return results


def get_cached_cves(severity: str = None, limit: int = 50) -> list[dict]:
    """Return CVEs from the local cache."""
    q = CVEEntry.query
    if severity:
        q = q.filter_by(severity=severity.upper())
    entries = q.order_by(CVEEntry.cvss_score.desc()).limit(limit).all()
    return [e.to_dict() for e in entries]


def search_cve(cve_id: str) -> dict | None:
    entry = CVEEntry.query.filter_by(cve_id=cve_id.upper()).first()
    if entry:
        return entry.to_dict()
    # Try live lookup
    headers = {}
    if NVD_API_KEY:
        headers["apiKey"] = NVD_API_KEY
    try:
        resp = requests.get(f"{NVD_BASE}?cveId={cve_id.upper()}", headers=headers, timeout=10)
        resp.raise_for_status()
        data = resp.json()
        vulns = data.get("vulnerabilities", [])
        if not vulns:
            return None
        cve = vulns[0]["cve"]
        desc = next((d["value"] for d in cve.get("descriptions", []) if d["lang"] == "en"), "")
        metrics = cve.get("metrics", {})
        score = None
        for key in ("cvssMetricV31", "cvssMetricV30", "cvssMetricV2"):
            if key in metrics and metrics[key]:
                score = metrics[key][0]["cvssData"].get("baseScore")
                break
        published = cve.get("published", "")
        entry = CVEEntry(
            cve_id=cve_id.upper(),
            description=desc[:2000],
            cvss_score=score,
            severity=_severity_from_score(score),
            published_date=published[:10] if published else None,
        )
        db.session.add(entry)
        db.session.commit()
        return entry.to_dict()
    except Exception:
        return None
