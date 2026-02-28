#!/usr/bin/env python3
"""
Script to generate 100 scenario seeds using AWS Bedrock.
Run with: python generate_scenarios.py
"""
import sys
import re
import time
from app import create_app, db
from app.models.scenario import Scenario, ScenarioVersion
from app.models.user import User
from app.services import bedrock_service
import random

# Variety of parameters to create diverse scenarios
DIFFICULTIES = ["Beginner", "Intermediate", "Advanced", "Expert"]
COMPLIANCES = [None, "PCI-DSS", "HIPAA", "SOC2", "GDPR", "ISO27001"]
TEAM_TARGETS = [None, "RED", "BLUE"]
CVE_EXAMPLES = [
    [],
    ["CVE-2021-44228"],  # Log4Shell
    ["CVE-2022-22965"],  # Spring4Shell
    ["CVE-2023-34362"],  # MOVEit
    ["CVE-2021-3156"],   # Sudo Baron Samedit
    ["CVE-2022-0847"],   # DirtyPipe
    ["CVE-2023-23397"],  # Outlook
    ["CVE-2021-45046"],  # Log4j
    [],
    [],
]


def _slugify(title: str, scenario_id: int = None) -> str:
    """Create URL-friendly slug from title."""
    slug = re.sub(r"[^\w\s-]", "", title.lower()).strip()
    slug = re.sub(r"[\s_-]+", "-", slug)[:80]
    if scenario_id:
        slug = f"{slug}-{scenario_id}"
    return slug


def generate_scenarios(count=100):
    """Generate `count` scenarios using Bedrock."""
    app = create_app()
    
    with app.app_context():
        # Get or create an admin user for created_by field
        admin = User.query.filter_by(is_admin=True).first()
        if not admin:
            admin = User.query.first()
            if not admin:
                print("❌ No users found in database. Please create at least one admin user first.")
                sys.exit(1)
        
        print(f"🚀 Starting generation of {count} scenarios using Bedrock...")
        print(f"👤 Using admin user: {admin.username} (ID: {admin.id})")
        print("-" * 60)
        
        success_count = 0
        error_count = 0
        
        for i in range(1, count + 1):
            # Rotate through parameters for variety
            difficulty = random.choice(DIFFICULTIES)
            compliance = random.choice(COMPLIANCES)
            team_target = random.choice(TEAM_TARGETS)
            cve_tags = random.choice(CVE_EXAMPLES)
            
            try:
                print(f"[{i}/{count}] Generating scenario... ", end="", flush=True)
                
                # Call Bedrock to generate scenario (with retry for parse errors)
                max_retries = 2
                result = None
                
                for attempt in range(max_retries):
                    try:
                        result = bedrock_service.generate_scenario(
                            role="ADMIN",
                            difficulty=difficulty,
                            cve_tags=cve_tags if cve_tags else None,
                            compliance=compliance,
                            team_target=team_target,
                        )
                        break  # Success, exit retry loop
                    except RuntimeError as e:
                        if "parse error" in str(e).lower() and attempt < max_retries - 1:
                            print(f"⚠️  Parse error, retrying... ", end="", flush=True)
                            time.sleep(1)  # Brief delay before retry
                            continue
                        else:
                            raise  # Re-raise if not a parse error or last attempt
                
                if result is None:
                    print(f"❌ Failed after {max_retries} attempts")
                    error_count += 1
                    continue
                
                if "error" in result:
                    print(f"❌ Error: {result['error']}")
                    error_count += 1
                    continue
                
                # Debug: Check result structure
                if i <= 3:  # Only print first 3 for debugging
                    print(f"\n[DEBUG] Result keys: {list(result.keys())}")
                
                # Handle multiple response formats from Bedrock
                # Format 1: {'scenario': {'incident': {...}, ...}}
                # Format 2: {'incident': {...}, 'artifacts': [...]}
                # Format 3: {'scenario_title': '...', 'scenario_description': '...', ...}
                
                if "scenario" in result:
                    s_data = result["scenario"]
                    incident = s_data.get("incident", {})
                else:
                    # Use the whole result as the scenario data
                    s_data = result
                    incident = result.get("incident", {})
                
                # Try multiple paths to extract title
                title = (
                    incident.get("title") or 
                    s_data.get("title") or 
                    s_data.get("scenario_title") or
                    result.get("scenario_title") or
                    result.get("title") or
                    incident.get("name") or
                    s_data.get("name") or
                    f"DevOps Scenario {i:03d}"
                )
                
                # Extract incident type and severity with fallbacks
                incident_type = (
                    incident.get("incident_type") or
                    s_data.get("incident_type") or
                    s_data.get("targeted_attack_vector") or
                    "Production Incident"
                )
                
                severity = (
                    incident.get("severity") or
                    s_data.get("severity") or
                    "High"
                )
                
                # Get difficulty
                scenario_difficulty = (
                    s_data.get("difficulty") or
                    result.get("difficulty") or
                    difficulty
                )
                
                # Create scenario model
                scenario = Scenario(
                    title=title,
                    slug=_slugify(title),
                    version=1,
                    difficulty=scenario_difficulty,
                    incident_type=incident_type,
                    severity=severity,
                    team_target=team_target,
                    compliance=compliance,
                    created_by=admin.id,
                )
                
                # Store the full result as payload (Bedrock's complete response)
                scenario.set_payload(result)
                scenario.set_cve_tags(cve_tags)
                
                db.session.add(scenario)
                db.session.flush()  # Get ID for slug
                
                # Update slug with ID
                scenario.slug = _slugify(title, scenario.id)
                
                # Save first version snapshot
                version_record = ScenarioVersion(
                    scenario_id=scenario.id,
                    version=1,
                    payload_snapshot=scenario.payload,
                    change_notes="Bulk generation via script",
                    created_by=admin.id,
                )
                db.session.add(version_record)
                db.session.commit()
                
                print(f"✅ '{title}' (ID: {scenario.id}, {difficulty}, {team_target or 'ANY'})")
                success_count += 1
                
                # Brief delay to avoid rate limiting
                if i < count:  # Don't delay after the last one
                    time.sleep(0.5)
                
            except Exception as e:
                error_msg = str(e)
                # Truncate long error messages
                if len(error_msg) > 150:
                    error_msg = error_msg[:150] + "..."
                print(f"❌ {error_msg}")
                error_count += 1
                db.session.rollback()
                continue
        
        print("-" * 60)
        print(f"✨ Generation complete!")
        print(f"   ✅ Success: {success_count}")
        print(f"   ❌ Errors:  {error_count}")
        print(f"   📊 Total:   {count}")


if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description="Generate scenario seeds with Bedrock")
    parser.add_argument(
        "--count",
        type=int,
        default=100,
        help="Number of scenarios to generate (default: 100)",
    )
    
    args = parser.parse_args()
    generate_scenarios(args.count)
