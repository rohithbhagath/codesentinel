"""
Token Estimator

Estimates the total token cost of running a code review on a PRContext.
Uses character-to-token approximations (no external tokeniser required).
Produces a TokenEstimate with chunking recommendations and model tier advice.

Approximation rationale:
  - English prose / code averages ~4 chars per token (tiktoken GPT-4 baseline)
  - We add 20% safety margin to avoid hard truncations
  - Prompt overhead is fixed per agent invocation
"""

from __future__ import annotations

from app.agents.pr_ingestor.models import PRContext
from app.agents.review_planner.models import TokenEstimate

# ---------------------------------------------------------------------------
# Configuration constants
# ---------------------------------------------------------------------------

# Characters-per-token estimate for code (code is denser than prose)
_CHARS_PER_TOKEN: float = 3.8

# Safety multiplier applied to raw estimates
_SAFETY_MARGIN: float = 1.20

# Fixed per-call prompt overhead (system prompt, instructions, agent context)
_PROMPT_OVERHEAD_TOKENS: int = 800

# Metadata overhead: title, description, commit messages, file list header
_METADATA_TOKENS_BASE: int = 300
_TOKENS_PER_COMMIT:    int = 60
_TOKENS_PER_FILE_ENTRY: int = 25

# Context window sizes
_CTX_32K   = 32_768
_CTX_128K  = 131_072
_CTX_1M    = 1_048_576

# Chunk diff budget: leave 4k tokens for output + prompt overhead
_CHUNK_DIFF_BUDGET = 24_000   # tokens per chunk (fits 32k with overhead)

# Rough cost per 1k input tokens (GPT-4o pricing tier as baseline)
_COST_PER_1K_INPUT = 0.003   # USD

# Model tier selection thresholds
_MODEL_TIERS = [
    (_CTX_32K,  "gpt-4o-mini"),           # ≤ 32k → small/fast
    (_CTX_128K, "gpt-4o"),                # ≤ 128k → standard
    (_CTX_1M,   "gemini-2.0-flash"),      # ≤ 1M   → long-context
]
_MODEL_FALLBACK = "gemini-2.5-pro"        # > 1M → max capability


def estimate_tokens(pr_context: PRContext) -> TokenEstimate:
    """
    Estimate the token budget required to review this PR.

    Args:
        pr_context: Fully assembled PRContext.

    Returns:
        TokenEstimate with budget breakdown and chunking guidance.
    """
    # ── 1. Diff tokens ────────────────────────────────────────────────────────
    raw_diff_chars = 0
    for fc in pr_context.changed_files:
        if fc.patch:
            raw_diff_chars += len(fc.patch)
        else:
            # Estimate from hunk raw_diff content
            for hunk in fc.hunks:
                raw_diff_chars += len(hunk.raw_diff)

    diff_tokens_raw = raw_diff_chars / _CHARS_PER_TOKEN
    diff_tokens = int(diff_tokens_raw * _SAFETY_MARGIN)

    # ── 2. Context / metadata tokens ─────────────────────────────────────────
    title_desc_chars = len(pr_context.title or "") + len(pr_context.description or "")
    commit_tokens    = len(pr_context.commits) * _TOKENS_PER_COMMIT
    file_list_tokens = len(pr_context.changed_files) * _TOKENS_PER_FILE_ENTRY
    comment_chars    = sum(len(c.body) for c in pr_context.comments)
    comment_tokens   = int((comment_chars / _CHARS_PER_TOKEN) * _SAFETY_MARGIN)

    context_tokens = (
        _METADATA_TOKENS_BASE
        + int(title_desc_chars / _CHARS_PER_TOKEN)
        + commit_tokens
        + file_list_tokens
        + comment_tokens
    )

    # ── 3. Prompt overhead ────────────────────────────────────────────────────
    prompt_tokens = _PROMPT_OVERHEAD_TOKENS

    # ── 4. Total ──────────────────────────────────────────────────────────────
    total = diff_tokens + context_tokens + prompt_tokens

    # ── 5. Chunking ───────────────────────────────────────────────────────────
    chunking_required = diff_tokens > _CHUNK_DIFF_BUDGET
    estimated_chunks = max(1, -(-diff_tokens // _CHUNK_DIFF_BUDGET))  # ceiling div

    # ── 6. Model selection ────────────────────────────────────────────────────
    recommended_model = _MODEL_FALLBACK
    for ctx_limit, model_name in _MODEL_TIERS:
        if total <= ctx_limit:
            recommended_model = model_name
            break

    fits_32k  = total <= _CTX_32K
    fits_128k = total <= _CTX_128K

    # ── 7. Cost estimate ──────────────────────────────────────────────────────
    estimated_cost = (total / 1000) * _COST_PER_1K_INPUT * estimated_chunks

    return TokenEstimate(
        diff_tokens=diff_tokens,
        context_tokens=context_tokens,
        prompt_tokens=prompt_tokens,
        total_estimate=total,
        fits_32k=fits_32k,
        fits_128k=fits_128k,
        recommended_model=recommended_model,
        chunking_required=chunking_required,
        estimated_chunks=estimated_chunks,
        estimated_cost_usd=round(estimated_cost, 5),
    )
