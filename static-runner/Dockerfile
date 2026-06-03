# ─────────────────────────────────────────────────────────────────
#  Static Analysis Runner Dockerfile
#  Runs Semgrep, Bandit, ESLint, Flake8, golangci-lint, osv-scanner
#  inside an isolated container with no network access at runtime.
# ─────────────────────────────────────────────────────────────────
FROM python:3.11-slim AS runner

LABEL org.opencontainers.image.title="CodeSentinel Static Runner"
LABEL org.opencontainers.image.description="Sandboxed static analysis toolchain"

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    GOPATH=/go \
    PATH=$PATH:/go/bin:/usr/local/go/bin

WORKDIR /sandbox

# System packages
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    wget \
    git \
    nodejs \
    npm \
    golang-go \
    && rm -rf /var/lib/apt/lists/*

# Python tools
RUN pip install --no-cache-dir \
    semgrep==1.72.0 \
    bandit==1.7.8 \
    flake8==7.0.0

# Node tools
RUN npm install -g eslint@8 @eslint/js 2>/dev/null || true

# golangci-lint
RUN curl -sSfL https://raw.githubusercontent.com/golangci/golangci-lint/master/install.sh \
    | sh -s -- -b /usr/local/bin v1.58.1 || true

# osv-scanner
RUN wget -qO /usr/local/bin/osv-scanner \
    https://github.com/google/osv-scanner/releases/download/v1.7.4/osv-scanner_linux_amd64 \
    && chmod +x /usr/local/bin/osv-scanner || true

# Non-root user
RUN groupadd --gid 2000 sandboxgroup && \
    useradd  --uid 2000 --gid sandboxgroup --no-create-home sandboxuser

# Working directory for scanned code
RUN mkdir -p /code && chown sandboxuser:sandboxgroup /code

USER sandboxuser

WORKDIR /code

# Default: print tool versions (overridden at runtime by sandbox runner)
CMD ["sh", "-c", "semgrep --version && bandit --version && flake8 --version"]
