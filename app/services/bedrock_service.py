"""Amazon Bedrock wrapper for scenario generation and solution grading."""
import json
import os
import re
import boto3
from botocore.exceptions import ClientError


BEDROCK_MODEL_ID = os.getenv("BEDROCK_MODEL_ID", "anthropic.claude-3-5-sonnet-20240620-v1:0")
AWS_REGION = os.getenv("AWS_REGION", "us-east-1")

# ── System prompt (authoritative engine prompt) ────────────────────────────────
SYSTEM_PROMPT = """You are a Principal DevOps Architect and Senior Cloud Security Engineer.
You power a DevOps / DevSecOps Simulation Platform.

STRICT RULES:
1. Return valid JSON ONLY — no markdown fences, no explanations outside JSON.
2. Be deterministic and realistic. No fake AWS services.
3. All YAML, Terraform, IAM, CI files must be syntactically valid.
4. IAM policies must be valid JSON with minimal permissions.
5. Incidents must feel like REAL enterprise production incidents.

SUPPORTED MODES: SCENARIO_GENERATION | SOLUTION_GRADING

ACCESS CONTROL:
- SCENARIO_GENERATION requires role=ADMIN.
- If role != ADMIN and mode=SCENARIO_GENERATION return {"error":"UNAUTHORIZED_SCENARIO_GENERATION"}.
- Invalid mode → {"error":"INVALID_MODE"}

SCORING MODEL (fixed weights):
{"correctness":50,"security_posture":30,"least_privilege":10,"production_safety":10}

SOLUTION_GRADING verdict: PASS if total>=70, else FAIL.

Return EXACT JSON format as documented in the system spec."""


def _get_client():
    return boto3.client(
        "bedrock-runtime",
        region_name=AWS_REGION,
        aws_access_key_id=os.getenv("AWS_ACCESS_KEY_ID"),
        aws_secret_access_key=os.getenv("AWS_SECRET_ACCESS_KEY"),
    )


def _invoke(prompt: str) -> dict:
    """Send a prompt to Claude via Bedrock and return parsed JSON."""
    client = _get_client()
    body = json.dumps(
        {
            "anthropic_version": "bedrock-2023-05-31",
            "max_tokens": 8192,
            "system": SYSTEM_PROMPT,
            "messages": [{"role": "user", "content": prompt}],
        }
    )
    try:
        resp = client.invoke_model(
            modelId=BEDROCK_MODEL_ID,
            contentType="application/json",
            accept="application/json",
            body=body,
        )
        raw = resp["body"].read().decode("utf-8")
        outer = json.loads(raw)
        text = outer["content"][0]["text"]
        # Strip any accidental markdown fences
        text = re.sub(r"^```[a-z]*\n?", "", text.strip())
        text = re.sub(r"\n?```$", "", text.strip())
        return json.loads(text)
    except ClientError as e:
        raise RuntimeError(f"Bedrock ClientError: {e}")
    except (KeyError, json.JSONDecodeError) as e:
        raise RuntimeError(f"Bedrock response parse error: {e} | raw={raw[:500]}")


# ── Public API ─────────────────────────────────────────────────────────────────

def generate_scenario(
    role: str,
    difficulty: str = "Intermediate",
    cve_tags: list = None,
    compliance: str = None,
    team_target: str = None,
) -> dict:
    """Generate a DevOps/DevSecOps scenario via Bedrock."""
    cve_section = ""
    if cve_tags:
        cve_section = f"\nCVE context to incorporate: {', '.join(cve_tags)}."

    compliance_section = ""
    if compliance:
        compliance_section = f"\nEnsure the scenario involves compliance framework: {compliance}."

    team_section = ""
    if team_target:
        team_section = (
            f"\nThis scenario targets the {team_target} team in a Red vs Blue competition. "
            "Tailor artifacts and objective accordingly."
        )

    prompt = f"""{{
  "mode": "SCENARIO_GENERATION",
  "role": "{role}",
  "difficulty": "{difficulty}"{cve_section}{compliance_section}{team_section}
}}

Generate a REALISTIC enterprise DevOps/DevSecOps production incident scenario.
MANDATORY: include at least TWO artifacts (Kubernetes YAML, Terraform, IAM JSON, Dockerfile, CI/CD pipeline, security scan output, CloudWatch logs, or GuardDuty finding).
Return the exact JSON format specified in your system rules."""

    return _invoke(prompt)


def grade_solution(scenario_payload: dict, player_solution: str) -> dict:
    """Grade a player's solution against the scenario."""
    prompt = f"""{{
  "mode": "SOLUTION_GRADING",
  "scenario": {json.dumps(scenario_payload)},
  "player_solution": {json.dumps(player_solution)}
}}

Evaluate strictly according to grading rules. Return exact JSON format."""

    return _invoke(prompt)
