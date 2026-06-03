"""
Risk Scorer

Evaluates each changed file in a PRContext for security, infrastructure,
and operational risk. Returns a FileRiskAssessment per file and an
aggregate risk level for the whole PR.

Risk detection is purely heuristic (path patterns + change metrics).
No code execution or external calls.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import List, Set, Tuple

from app.agents.pr_ingestor.models import FileChange, FileStatus, PRContext
from app.agents.review_planner.models import (
    FileRiskAssessment,
    ReviewAgent,
    RiskReason,
)

# ---------------------------------------------------------------------------
# Path-pattern rule table
# Each entry: (compiled_pattern, risk_reason, risk_weight, agent_hints)
# Weight: 0.0–1.0; multiple rules accumulate (capped at 1.0)
# ---------------------------------------------------------------------------

_RULES: List[Tuple[re.Pattern, RiskReason, float, List[ReviewAgent]]] = [
    # ── Authentication & authorisation ──────────────────────────────────────
    (re.compile(r"(^|/)auth[^/]*/", re.I),
     RiskReason.AUTH_CODE, 0.8, [ReviewAgent.SECURITY]),
    (re.compile(r"(^|/)(oauth|jwt|session|token|permission|role|acl|sso)[^/]*\.", re.I),
     RiskReason.AUTH_CODE, 0.75, [ReviewAgent.SECURITY]),

    # ── Cryptography ─────────────────────────────────────────────────────────
    (re.compile(r"(^|/)(crypt|encrypt|decrypt|hash|sign|verify|certificate|tls|ssl)[^/]*\.", re.I),
     RiskReason.CRYPTO_CODE, 0.8, [ReviewAgent.SECURITY]),

    # ── Secret / credential exposure ─────────────────────────────────────────
    (re.compile(r"(^|/)(\.env|secrets?|credentials?|api[_-]?keys?)[^/]*$", re.I),
     RiskReason.SECRET_EXPOSURE, 0.95, [ReviewAgent.SECURITY]),
    (re.compile(r"\.(pem|key|crt|pfx|p12|jks|keystore)$", re.I),
     RiskReason.SECRET_EXPOSURE, 1.0, [ReviewAgent.SECURITY]),

    # ── Database migrations ───────────────────────────────────────────────────
    (re.compile(r"(^|/)(migrations?|alembic|flyway|liquibase)/", re.I),
     RiskReason.DATABASE_MIGRATION, 0.85, [ReviewAgent.SQL]),
    (re.compile(r"\.(sql|migration)$", re.I),
     RiskReason.DATABASE_MIGRATION, 0.8, [ReviewAgent.SQL]),

    # ── Payment / billing ────────────────────────────────────────────────────
    (re.compile(r"(^|/)(payment|billing|invoice|stripe|braintree|paypal|checkout)[^/]*\.", re.I),
     RiskReason.PAYMENT_CODE, 0.9, [ReviewAgent.SECURITY, ReviewAgent.LOGIC]),

    # ── Infrastructure / IaC ─────────────────────────────────────────────────
    (re.compile(r"\.(tf|tfvars|hcl)$", re.I),
     RiskReason.INFRASTRUCTURE, 0.75, [ReviewAgent.INFRASTRUCTURE]),
    (re.compile(r"(^|/)(k8s|kubernetes|helm|charts?)/", re.I),
     RiskReason.INFRASTRUCTURE, 0.75, [ReviewAgent.INFRASTRUCTURE]),
    (re.compile(r"Dockerfile(\..*)?$"),
     RiskReason.INFRASTRUCTURE, 0.65, [ReviewAgent.INFRASTRUCTURE]),
    (re.compile(r"docker-compose.*\.(yml|yaml)$", re.I),
     RiskReason.INFRASTRUCTURE, 0.65, [ReviewAgent.INFRASTRUCTURE]),
    (re.compile(r"(^|/)(ci|cd|pipeline|deploy|release|ansible)/", re.I),
     RiskReason.INFRASTRUCTURE, 0.6, [ReviewAgent.INFRASTRUCTURE]),

    # ── Public API surface ───────────────────────────────────────────────────
    (re.compile(r"(^|/)(api|routes?|endpoints?|views?|controllers?)/", re.I),
     RiskReason.PUBLIC_API, 0.55, [ReviewAgent.SECURITY, ReviewAgent.LOGIC]),
    (re.compile(r"(^|/)main\.(py|go|ts|js|java|rs)$", re.I),
     RiskReason.PUBLIC_API, 0.45, [ReviewAgent.LOGIC]),

    # ── Security config ──────────────────────────────────────────────────────
    (re.compile(r"(^|/)(security|cors|csp|firewall|waf)[^/]*\.(py|ts|js|go|yaml|yml|json)$", re.I),
     RiskReason.SECURITY_CONFIG, 0.85, [ReviewAgent.SECURITY]),

    # ── Dependency manifests ─────────────────────────────────────────────────
    (re.compile(r"^(requirements.*\.txt|Pipfile|pyproject\.toml|package(-lock)?\.json|yarn\.lock|go\.sum|Cargo\.lock|Gemfile\.lock|pom\.xml|build\.gradle)$", re.I),
     RiskReason.DEPENDENCY_CHANGE, 0.6, [ReviewAgent.DEPENDENCY]),
]

# Thresholds for diff-size-based risk
_HIGH_RISK_LINES_THRESHOLD = 200
_HIGH_RISK_HUNKS_THRESHOLD = 15
_HIGH_RISK_SCORE_CUTOFF    = 0.5   # Any file above this is "high risk"


def assess_files(pr_context: PRContext) -> List[FileRiskAssessment]:
    """
    Assess every changed file in the PRContext and return a FileRiskAssessment per file.
    """
    assessments: List[FileRiskAssessment] = []
    for fc in pr_context.changed_files:
        assessment = _assess_single_file(fc)
        assessments.append(assessment)
    return assessments


def _assess_single_file(fc: FileChange) -> FileRiskAssessment:
    filename  = fc.filename
    reasons:   Set[RiskReason]   = set()
    agents:    Set[ReviewAgent]  = set()
    weight_sum = 0.0

    # ── 1. Path-pattern matching ─────────────────────────────────────────────
    for pattern, reason, weight, hint_agents in _RULES:
        if pattern.search(filename):
            reasons.add(reason)
            agents.update(hint_agents)
            weight_sum = min(1.0, weight_sum + weight)

    # ── 2. Diff-size signals ─────────────────────────────────────────────────
    total_lines = fc.additions + fc.deletions
    if total_lines >= _HIGH_RISK_LINES_THRESHOLD:
        reasons.add(RiskReason.LARGE_DIFF)
        weight_sum = min(1.0, weight_sum + 0.25)

    if len(fc.hunks) >= _HIGH_RISK_HUNKS_THRESHOLD:
        reasons.add(RiskReason.MANY_HUNKS)
        weight_sum = min(1.0, weight_sum + 0.2)

    # ── 3. File-status signals ───────────────────────────────────────────────
    if fc.status == FileStatus.ADDED:
        reasons.add(RiskReason.NOVEL_FILE)
        weight_sum = min(1.0, weight_sum + 0.1)

    if fc.status == FileStatus.REMOVED:
        reasons.add(RiskReason.DELETED_FILE)
        weight_sum = min(1.0, weight_sum + 0.15)

    is_high_risk = weight_sum >= _HIGH_RISK_SCORE_CUTOFF

    return FileRiskAssessment(
        filename=filename,
        risk_score=round(weight_sum, 3),
        is_high_risk=is_high_risk,
        reasons=sorted(reasons, key=lambda r: r.value),
        agent_hints=sorted(agents, key=lambda a: a.value),
    )
