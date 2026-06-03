"""
Claude Sonnet Review Engine Formatter

Provides utilities to format review feedback, map severity badges, format code suggestions,
and enforce approval logic.
"""

from typing import List, Dict, Any, Optional

def format_severity_badge(severity: str) -> str:
    """
    Returns a formatted markdown badge based on finding severity.
    """
    sev_lower = severity.strip().lower()
    if sev_lower == "critical":
        return "🔴 **CRITICAL**"
    elif sev_lower == "warning":
        return "⚠️ **WARNING**"
    elif sev_lower == "info":
        return "ℹ️ **INFO**"
    else:
        return f"🔹 **{severity.upper()}**"

def format_fix_suggestion(code_suggestion: Optional[str]) -> str:
    """
    Ensures a code fix suggestion is enclosed in a markdown suggestion block.
    """
    if not code_suggestion or not code_suggestion.strip():
        return ""
    
    suggestion_stripped = code_suggestion.strip()
    # Check if already wrapped in suggestions tags
    if suggestion_stripped.startswith("```suggestion") or suggestion_stripped.startswith("```"):
        return f"\n\n{suggestion_stripped}"
    
    return f"\n\n```suggestion\n{suggestion_stripped}\n```"

def format_comment_body(severity: str, message: str, suggestion: Optional[str] = None) -> str:
    """
    Formats the final markdown body for an inline review comment.
    """
    badge = format_severity_badge(severity)
    body = f"{badge}\n\n{message.strip()}"
    
    if suggestion:
        formatted_sug = format_fix_suggestion(suggestion)
        if formatted_sug:
            body += formatted_sug
            
    return body

def enforce_approval_logic(findings: List[Dict[str, Any]]) -> str:
    """
    Enforces review approval logic:
    - Returns 'request_changes' if any finding has 'critical' severity.
    - Returns 'comment' if there are 'warning' findings.
    - Returns 'approved' if there are only 'info' or no findings.
    """
    if not findings:
        return "approved"
        
    has_critical = False
    has_warning = False
    
    for f in findings:
        severity = str(f.get("severity") or "").lower().strip()
        if severity == "critical":
            has_critical = True
        elif severity == "warning":
            has_warning = True
            
    if has_critical:
        return "request_changes"
    elif has_warning:
        return "comment"
    else:
        return "approved"
