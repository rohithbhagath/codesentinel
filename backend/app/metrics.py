"""
CodeSentinel Prometheus Metrics
================================
Exposes a /metrics endpoint via prometheus_client.
Import and call `instrument_app(app)` from main.py.
"""
from __future__ import annotations

import time
from functools import wraps
from typing import Callable

from prometheus_client import (
    Counter, Gauge, Histogram, Info,
    CollectorRegistry, generate_latest, CONTENT_TYPE_LATEST,
    multiprocess, REGISTRY,
)
from fastapi import FastAPI, Request, Response
from fastapi.routing import APIRoute

# ── Metric definitions ──────────────────────────────────────────

# App info
APP_INFO = Info(
    "codesentinel_app",
    "CodeSentinel application metadata",
)
APP_INFO.info({"version": "1.0.0", "environment": "production"})

# HTTP metrics
HTTP_REQUESTS_TOTAL = Counter(
    "codesentinel_http_requests_total",
    "Total HTTP requests",
    ["method", "endpoint", "status_code"],
)
HTTP_REQUEST_DURATION_SECONDS = Histogram(
    "codesentinel_http_request_duration_seconds",
    "HTTP request duration in seconds",
    ["method", "endpoint"],
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0),
)
HTTP_REQUESTS_IN_FLIGHT = Gauge(
    "codesentinel_http_requests_in_flight",
    "Number of HTTP requests currently being processed",
)

# Webhook metrics
WEBHOOKS_RECEIVED_TOTAL = Counter(
    "codesentinel_webhooks_received_total",
    "Total webhooks received",
    ["provider", "event_type", "status"],
)

# Review job metrics
REVIEWS_STARTED_TOTAL = Counter(
    "codesentinel_reviews_started_total",
    "Total review jobs started",
    ["provider", "review_depth"],
)
REVIEWS_COMPLETED_TOTAL = Counter(
    "codesentinel_reviews_completed_total",
    "Total review jobs completed",
    ["verdict"],
)
REVIEWS_FAILED_TOTAL = Counter(
    "codesentinel_reviews_failed_total",
    "Total review jobs that failed",
    ["reason"],
)
REVIEWS_IN_PROGRESS = Gauge(
    "codesentinel_reviews_in_progress",
    "Number of reviews currently in progress",
)
REVIEW_DURATION_SECONDS = Histogram(
    "codesentinel_review_duration_seconds",
    "Time taken to complete a review",
    ["review_depth"],
    buckets=(5, 10, 30, 60, 120, 300, 600, 1800),
)
REVIEW_QUEUE_DEPTH = Gauge(
    "codesentinel_review_queue_depth",
    "Number of reviews in the Celery queue",
    ["queue_name"],
)

# Finding metrics
FINDINGS_TOTAL = Counter(
    "codesentinel_findings_total",
    "Total findings generated",
    ["severity", "category", "agent"],
)
FALSE_POSITIVES_TOTAL = Counter(
    "codesentinel_false_positives_total",
    "Total findings marked as false positive",
    ["severity", "agent"],
)

# Agent metrics
AGENT_INVOCATIONS_TOTAL = Counter(
    "codesentinel_agent_invocations_total",
    "Total agent invocations",
    ["agent_name"],
)
AGENT_DURATION_SECONDS = Histogram(
    "codesentinel_agent_duration_seconds",
    "Time taken by each agent",
    ["agent_name"],
    buckets=(0.1, 0.5, 1.0, 2.5, 5.0, 10.0, 30.0, 60.0),
)
AGENT_FINDINGS_PER_RUN = Histogram(
    "codesentinel_agent_findings_per_run",
    "Number of findings produced per agent run",
    ["agent_name"],
    buckets=(0, 1, 2, 5, 10, 20, 50, 100),
)

# LLM metrics
LLM_REQUESTS_TOTAL = Counter(
    "codesentinel_llm_requests_total",
    "Total LLM API requests",
    ["model", "status"],
)
LLM_TOKENS_USED_TOTAL = Counter(
    "codesentinel_llm_tokens_used_total",
    "Total LLM tokens consumed",
    ["model", "token_type"],  # token_type: input | output
)
LLM_REQUEST_DURATION_SECONDS = Histogram(
    "codesentinel_llm_request_duration_seconds",
    "LLM API request duration",
    ["model"],
    buckets=(0.5, 1.0, 2.0, 5.0, 10.0, 30.0, 60.0),
)

# Static analysis metrics
STATIC_ANALYSIS_DURATION_SECONDS = Histogram(
    "codesentinel_static_analysis_duration_seconds",
    "Static analysis tool execution time",
    ["tool"],
    buckets=(1.0, 5.0, 15.0, 30.0, 60.0, 120.0, 300.0),
)
STATIC_ANALYSIS_FINDINGS_TOTAL = Counter(
    "codesentinel_static_analysis_findings_total",
    "Total findings from static analysis tools",
    ["tool", "severity"],
)

# Database metrics
DB_CONNECTIONS_ACTIVE = Gauge(
    "codesentinel_db_connections_active",
    "Number of active database connections",
)
DB_QUERY_DURATION_SECONDS = Histogram(
    "codesentinel_db_query_duration_seconds",
    "Database query duration",
    ["operation"],
    buckets=(0.001, 0.005, 0.01, 0.025, 0.05, 0.1, 0.5, 1.0),
)

# Repository metrics
REPOS_ACTIVE = Gauge(
    "codesentinel_repos_active",
    "Number of active repositories",
    ["provider"],
)


# ── FastAPI instrumentation middleware ─────────────────────────

def instrument_app(app: FastAPI) -> None:
    """Attach Prometheus middleware and /metrics endpoint to the app."""

    @app.middleware("http")
    async def prometheus_middleware(request: Request, call_next: Callable) -> Response:
        # Skip metrics endpoint itself to avoid recursion
        if request.url.path == "/metrics":
            return await call_next(request)

        # Normalize path (strip IDs from path params for cardinality control)
        path = _normalize_path(request.url.path)

        HTTP_REQUESTS_IN_FLIGHT.inc()
        start = time.perf_counter()
        status_code = 500

        try:
            response = await call_next(request)
            status_code = response.status_code
            return response
        finally:
            duration = time.perf_counter() - start
            HTTP_REQUESTS_IN_FLIGHT.dec()
            HTTP_REQUESTS_TOTAL.labels(
                method=request.method,
                endpoint=path,
                status_code=str(status_code),
            ).inc()
            HTTP_REQUEST_DURATION_SECONDS.labels(
                method=request.method,
                endpoint=path,
            ).observe(duration)

    @app.get("/metrics", include_in_schema=False)
    async def metrics_endpoint() -> Response:
        """Expose Prometheus metrics."""
        return Response(
            content=generate_latest(REGISTRY),
            media_type=CONTENT_TYPE_LATEST,
        )


def _normalize_path(path: str) -> str:
    """Replace UUID-like segments with {id} to reduce cardinality."""
    import re
    uuid_pattern = re.compile(
        r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}",
        re.IGNORECASE,
    )
    return uuid_pattern.sub("{id}", path)


# ── Helper context managers ─────────────────────────────────────

class track_review:
    """Context manager to track review lifecycle metrics."""

    def __init__(self, review_depth: str = "standard", provider: str = "github"):
        self.review_depth = review_depth
        self.provider = provider
        self._start = 0.0

    def __enter__(self):
        self._start = time.perf_counter()
        REVIEWS_STARTED_TOTAL.labels(
            provider=self.provider,
            review_depth=self.review_depth,
        ).inc()
        REVIEWS_IN_PROGRESS.inc()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        duration = time.perf_counter() - self._start
        REVIEWS_IN_PROGRESS.dec()
        REVIEW_DURATION_SECONDS.labels(review_depth=self.review_depth).observe(duration)
        if exc_type is None:
            REVIEWS_COMPLETED_TOTAL.labels(verdict="unknown").inc()
        else:
            REVIEWS_FAILED_TOTAL.labels(reason=exc_type.__name__).inc()
        return False  # Don't suppress exceptions


def record_finding(severity: str, category: str, agent: str) -> None:
    FINDINGS_TOTAL.labels(
        severity=severity,
        category=category,
        agent=agent,
    ).inc()


def record_false_positive(severity: str, agent: str) -> None:
    FALSE_POSITIVES_TOTAL.labels(severity=severity, agent=agent).inc()


def record_llm_call(model: str, status: str, input_tokens: int, output_tokens: int, duration: float) -> None:
    LLM_REQUESTS_TOTAL.labels(model=model, status=status).inc()
    LLM_TOKENS_USED_TOTAL.labels(model=model, token_type="input").inc(input_tokens)
    LLM_TOKENS_USED_TOTAL.labels(model=model, token_type="output").inc(output_tokens)
    LLM_REQUEST_DURATION_SECONDS.labels(model=model).observe(duration)


def record_static_analysis(tool: str, duration: float, findings_by_severity: dict[str, int]) -> None:
    STATIC_ANALYSIS_DURATION_SECONDS.labels(tool=tool).observe(duration)
    for severity, count in findings_by_severity.items():
        STATIC_ANALYSIS_FINDINGS_TOTAL.labels(tool=tool, severity=severity).inc(count)
