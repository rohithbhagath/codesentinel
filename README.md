# CodeSentinel — Agentic Code Review Automation Platform

> **Production-grade AI code review** powered by LangGraph, Claude Sonnet, and 7 specialist agents. Integrates natively with GitHub and GitLab to automatically review pull requests, detect vulnerabilities, and provide actionable feedback.

---

## Architecture Overview

```
┌─────────────────────────────────────────────────────────────────────┐
│                        CodeSentinel Platform                         │
│                                                                       │
│  ┌──────────┐    ┌──────────┐    ┌──────────┐    ┌──────────────┐   │
│  │  GitHub   │    │  GitLab  │    │  Browser │    │  Prometheus  │   │
│  │   App     │    │ Webhooks │    │  (React) │    │   Grafana    │   │
│  └────┬─────┘    └────┬─────┘    └────┬─────┘    └──────┬───────┘   │
│       │               │               │                   │           │
│  ─────┴───────────────┴───────────────┴───────────────────┴────────  │
│                                                                       │
│       ┌─────────────────────────────────────┐                        │
│       │        FastAPI Backend (api)          │                        │
│       │  /webhooks  /api/v1  /metrics        │                        │
│       │  JWT Auth · RBAC · Rate Limiting     │                        │
│       └──────────────┬──────────────────────┘                        │
│                       │  Celery tasks                                 │
│       ┌──────────────▼──────────────────────┐                        │
│       │        Redis (Broker + Cache)         │                        │
│       └──────────────┬──────────────────────┘                        │
│                       │                                               │
│       ┌──────────────▼──────────────────────┐                        │
│       │     Celery Worker (worker)            │                        │
│       │  LangGraph Orchestration Pipeline    │                        │
│       │                                      │                        │
│       │  ┌─────────────────────────────┐    │                        │
│       │  │   LangGraph DAG             │    │                        │
│       │  │                             │    │                        │
│       │  │  PRIngestor                 │    │                        │
│       │  │      │                      │    │                        │
│       │  │  ReviewPlanner              │    │                        │
│       │  │      │                      │    │                        │
│       │  │  ┌───┴──────────────────┐   │    │                        │
│       │  │  │  Parallel Agents     │   │    │                        │
│       │  │  │  ┌────────────────┐  │   │    │                        │
│       │  │  │  │ BugDetector    │  │   │    │                        │
│       │  │  │  │ SecurityAudit  │  │   │    │                        │
│       │  │  │  │ Performance    │  │   │    │                        │
│       │  │  │  │ CodeQuality    │  │   │    │                        │
│       │  │  │  │ TestCoverage   │  │   │    │                        │
│       │  │  │  │ Architecture   │  │   │    │                        │
│       │  │  │  │ Documentation  │  │   │    │                        │
│       │  │  │  └────────────────┘  │   │    │                        │
│       │  │  └──────────┬───────────┘   │    │                        │
│       │  │             │               │    │                        │
│       │  │  ConflictResolver           │    │                        │
│       │  │  ReviewSynthesizer          │    │                        │
│       │  │  PRCommenter                │    │                        │
│       │  │  LearningFeedback           │    │                        │
│       │  └─────────────────────────────┘    │                        │
│       │                                      │                        │
│       │  ┌──────────────────────────────┐   │                        │
│       │  │   Static Analysis Sandbox     │   │                        │
│       │  │   (Docker-in-Docker, no net)  │   │                        │
│       │  │   Semgrep · Bandit · ESLint   │   │                        │
│       │  │   Flake8 · golangci · osv     │   │                        │
│       │  └──────────────────────────────┘   │                        │
│       │                                      │                        │
│       │  ┌──────────────────────────────┐   │                        │
│       │  │   Claude Sonnet Review Engine │   │                        │
│       │  │   Structured JSON findings    │   │                        │
│       │  │   Inline comments · Summary   │   │                        │
│       │  └──────────────────────────────┘   │                        │
│       └──────────────────────────────────────┘                        │
│                                                                       │
│       ┌──────────────────────────────────────┐                        │
│       │         PostgreSQL (postgres)          │                        │
│       │   Users · Repos · PRs · Jobs          │                        │
│       │   Findings · Feedback · Traces        │                        │
│       └──────────────────────────────────────┘                        │
└─────────────────────────────────────────────────────────────────────┘
```

## Services

| Service | Image | Port | Description |
|---------|-------|------|-------------|
| `api` | `codesentinel-api` | 8000 | FastAPI REST API + Webhooks |
| `worker` | `codesentinel-api` | — | Celery review job worker |
| `scheduler` | `codesentinel-api` | — | Celery Beat periodic tasks |
| `frontend` | `codesentinel-frontend` | 3000 | React + TypeScript + Tailwind UI |
| `static-runner` | `codesentinel-static-runner` | — | Sandboxed static analysis container |
| `postgres` | `postgres:16-alpine` | 5432 | Primary database |
| `redis` | `redis:7-alpine` | 6379 | Celery broker + cache |
| `prometheus` | `prom/prometheus` | 9090 | Metrics scraping |
| `grafana` | `grafana/grafana` | 3001 | Dashboards & alerting |

---

## Quick Start (Docker Compose)

### Prerequisites
- Docker ≥ 24.x and Docker Compose ≥ 2.x
- [GitHub App credentials](#github-app-setup) or [GitLab PAT](#gitlab-setup)
- [Anthropic API key](https://console.anthropic.com)

### 1. Clone and configure

```bash
git clone https://github.com/your-org/codesentinel.git
cd codesentinel

# Copy and fill in environment variables
cp .env.example .env
nano .env
```

Required variables to fill in `.env`:
```bash
SECRET_KEY=<openssl rand -hex 32>
JWT_SECRET_KEY=<openssl rand -hex 32>
POSTGRES_PASSWORD=<strong-password>
ANTHROPIC_API_KEY=sk-ant-...
GITHUB_APP_ID=<your-app-id>
GITHUB_WEBHOOK_SECRET=<your-webhook-secret>
GITLAB_PERSONAL_ACCESS_TOKEN=glpat-...
GITLAB_WEBHOOK_SECRET=<your-webhook-secret>
```

### 2. Start all services

```bash
# Build images
docker compose build

# Start infrastructure first
docker compose up -d postgres redis

# Run database migrations
docker compose run --rm api alembic upgrade head

# Start all services
docker compose up -d

# Tail logs
docker compose logs -f api worker
```

### 3. Access

| Service | URL |
|---------|-----|
| Frontend | http://localhost:3000 |
| API docs | http://localhost:8000/docs |
| Prometheus | http://localhost:9090 |
| Grafana | http://localhost:3001 (admin/admin) |

### 4. Create first user

```bash
curl -X POST http://localhost:8000/api/v1/auth/register \
  -H "Content-Type: application/json" \
  -d '{"email": "admin@yourorg.com", "password": "changeme"}'
```

---

## GitHub App Setup

### Create the App

1. Go to **GitHub → Settings → Developer Settings → GitHub Apps → New GitHub App**
2. Use the manifest file as a reference:
   ```bash
   cat github-app-manifest.json
   ```
3. Set **Webhook URL** to: `https://your-domain.com/webhooks/github`
4. Set **Webhook Secret** (must match `GITHUB_WEBHOOK_SECRET` in `.env`)
5. Under **Permissions**, ensure:
   - `Checks: Read & Write`
   - `Contents: Read`
   - `Pull Requests: Read & Write`
   - `Metadata: Read`
6. Subscribe to events: `Pull request`, `Check run`, `Check suite`
7. Click **Create GitHub App**

### Download Private Key

```bash
# Download from GitHub App settings page
# Save as: secrets/github_private_key.pem
mkdir -p secrets
chmod 700 secrets
```

Set in `.env`:
```bash
GITHUB_APP_ID=123456
GITHUB_APP_PRIVATE_KEY_PATH=/run/secrets/github_private_key
```

### Install on Repositories

Go to your GitHub App → **Install App** → select repositories.

---

## GitLab Setup

### Configure Webhook

1. In your GitLab repo: **Settings → Webhooks**
2. URL: `https://your-domain.com/webhooks/gitlab`
3. Secret Token: value of `GITLAB_WEBHOOK_SECRET`
4. Trigger: ✓ **Merge request events**
5. Click **Add webhook**

Set in `.env`:
```bash
GITLAB_PERSONAL_ACCESS_TOKEN=glpat-xxxxxxxxxxxxxxxxxxxx
GITLAB_WEBHOOK_SECRET=your-webhook-secret
GITLAB_BASE_URL=https://gitlab.com   # or your self-hosted URL
```

---

## Kubernetes Deployment

### Prerequisites
- Kubernetes cluster (GKE, EKS, AKS, or self-managed)
- `kubectl` configured
- `cert-manager` installed for TLS
- NGINX Ingress Controller

### 1. Build and push images

```bash
# Set your registry
REGISTRY=ghcr.io/your-org

docker build -t $REGISTRY/codesentinel-api:latest -f backend/Dockerfile .
docker build -t $REGISTRY/codesentinel-frontend:latest -f frontend/Dockerfile .
docker build -t $REGISTRY/codesentinel-static-runner:latest -f static-runner/Dockerfile .

docker push $REGISTRY/codesentinel-api:latest
docker push $REGISTRY/codesentinel-frontend:latest
docker push $REGISTRY/codesentinel-static-runner:latest
```

### 2. Configure secrets

```bash
# Edit the secrets in k8s/00-namespace-config.yaml
# Or use kubectl create secret:
kubectl create namespace codesentinel

kubectl create secret generic codesentinel-secrets \
  --namespace codesentinel \
  --from-literal=POSTGRES_PASSWORD="your-password" \
  --from-literal=SECRET_KEY="$(openssl rand -hex 32)" \
  --from-literal=JWT_SECRET_KEY="$(openssl rand -hex 32)" \
  --from-literal=ANTHROPIC_API_KEY="sk-ant-..." \
  --from-literal=GITHUB_APP_ID="123456" \
  --from-literal=GITHUB_WEBHOOK_SECRET="your-secret" \
  --from-literal=GITLAB_PERSONAL_ACCESS_TOKEN="glpat-..." \
  --from-literal=GITLAB_WEBHOOK_SECRET="your-secret"
```

### 3. Update domain in manifests

```bash
# Replace placeholder domain with your actual domain
sed -i 's/your-domain.com/codesentinel.yourorg.com/g' k8s/*.yaml
sed -i 's/your-org/yourorg/g' k8s/*.yaml
```

### 4. Apply manifests

```bash
# Apply in order
kubectl apply -f k8s/00-namespace-config.yaml
kubectl apply -f k8s/01-datastores.yaml

# Wait for datastores
kubectl wait --for=condition=ready pod -l app=postgres -n codesentinel --timeout=60s
kubectl wait --for=condition=ready pod -l app=redis   -n codesentinel --timeout=60s

# Run migrations
kubectl run alembic-init \
  --image=ghcr.io/yourorg/codesentinel-api:latest \
  --namespace=codesentinel \
  --restart=Never --rm --attach \
  --env-from=configmap/codesentinel-config \
  --env-from=secret/codesentinel-secrets \
  -- sh -c "alembic upgrade head"

# Deploy services
kubectl apply -f k8s/02-backend.yaml
kubectl apply -f k8s/03-frontend-ingress.yaml

# Verify
kubectl get pods -n codesentinel
kubectl get ingress -n codesentinel
```

### 5. Monitor rollout

```bash
kubectl rollout status deployment/api      -n codesentinel
kubectl rollout status deployment/worker   -n codesentinel
kubectl rollout status deployment/frontend -n codesentinel
```

---

## CI/CD Pipeline

The GitHub Actions workflow (`.github/workflows/ci-cd.yml`) runs:

| Stage | Trigger | Description |
|-------|---------|-------------|
| **lint** | All PRs + push | Black, isort, flake8, tsc, eslint |
| **test** | After lint | 149+ pytest tests with Postgres + Redis |
| **build** | `main` push | Multi-arch Docker images → GHCR |
| **scan** | After build | Trivy vulnerability scan (CRITICAL/HIGH) |
| **deploy-staging** | `main` push | Auto-deploy to staging cluster |
| **deploy-production** | Release tag | Deploy to production with smoke test |

### Required GitHub Secrets

```
KUBE_CONFIG_STAGING   # base64-encoded kubeconfig for staging cluster
KUBE_CONFIG_PROD      # base64-encoded kubeconfig for prod cluster
```

---

## Monitoring

### Prometheus Metrics

The API exposes metrics at `GET /metrics` (prometheus format):

| Metric | Type | Description |
|--------|------|-------------|
| `codesentinel_reviews_started_total` | Counter | Reviews started by depth/provider |
| `codesentinel_reviews_completed_total` | Counter | Completed reviews by verdict |
| `codesentinel_reviews_in_progress` | Gauge | Active review count |
| `codesentinel_review_duration_seconds` | Histogram | Review latency by depth |
| `codesentinel_findings_total` | Counter | Findings by severity/category/agent |
| `codesentinel_false_positives_total` | Counter | FP markings by severity/agent |
| `codesentinel_llm_tokens_used_total` | Counter | Claude token usage |
| `codesentinel_llm_request_duration_seconds` | Histogram | LLM latency |
| `codesentinel_http_request_duration_seconds` | Histogram | API p50/p95/p99 |
| `codesentinel_static_analysis_duration_seconds` | Histogram | Tool execution time |

### Grafana

Dashboard auto-provisions at http://localhost:3001 with:
- **Overview row** – review KPIs (started/completed/failed/in-progress)
- **HTTP Performance** – request rate + p50/p95/p99 latency per endpoint
- **Review Jobs & Agents** – duration distributions, finding rates by severity
- **LLM Usage** – token consumption rate, LLM latency

---

## Development

### Backend

```bash
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# Run migrations
alembic upgrade head

# Start dev server with hot-reload
uvicorn main:app --reload --port 8000
```

### Frontend

```bash
cd frontend
npm install
npm run dev   # → http://localhost:3000

# Type check
npx tsc --noEmit

# Build for production
npm run build
```

### Run Tests

```bash
# Backend tests
PYTHONPATH=backend ./backend/.venv/bin/python -m pytest backend/tests/ -v

# With coverage
pytest backend/tests/ --cov=app --cov-report=html
```

---

## Project Structure

```
codesentinel/
├── backend/
│   ├── app/
│   │   ├── agents/           # 7 specialist LangGraph agents
│   │   ├── api/v1/           # FastAPI routers (auth, reviews, repos, feedback, stats)
│   │   ├── db/               # SQLAlchemy models + async session
│   │   ├── integrations/     # GitHub App + GitLab integration
│   │   │   ├── github/       # JWT auth, installation tokens, webhooks
│   │   │   └── gitlab/       # PAT auth, MR APIs, webhooks
│   │   ├── llm/              # Claude Sonnet review engine
│   │   ├── metrics.py        # Prometheus instrumentation
│   │   ├── static_analysis/  # Semgrep, Bandit, ESLint, Flake8 runners
│   │   └── tasks/            # Celery task definitions
│   ├── alembic/              # Database migrations
│   ├── tests/                # 149+ pytest tests
│   ├── Dockerfile
│   └── main.py
├── frontend/
│   ├── src/
│   │   ├── api/              # Axios client + TypeScript types
│   │   ├── components/       # UI components (DiffViewer, Charts, Queue)
│   │   ├── pages/            # Dashboard, Reviews, Analytics, Repos, Admin
│   │   └── store/            # Zustand auth store
│   ├── Dockerfile
│   └── nginx.conf
├── static-runner/
│   └── Dockerfile            # Sandboxed analysis toolchain
├── k8s/
│   ├── 00-namespace-config.yaml
│   ├── 01-datastores.yaml    # Postgres + Redis StatefulSets
│   ├── 02-backend.yaml       # API + Worker + Scheduler deployments + HPA
│   └── 03-frontend-ingress.yaml
├── monitoring/
│   ├── prometheus.yml
│   └── grafana/
│       ├── dashboards/codesentinel.json
│       └── provisioning/
├── .github/
│   └── workflows/ci-cd.yml
├── docker-compose.yml
├── .env.example
├── github-app-manifest.json
└── README.md
```

---

## Security Considerations

- **Non-root containers** – all images run as UID 1001 (backend) or 101 (nginx)
- **Static analysis sandbox** – runs with `network_mode: none` and `read_only: true`
- **JWT tokens** – short-lived (24h default), RS256 signing recommended for production
- **Webhook signatures** – HMAC-SHA256 verified on all GitHub and GitLab events
- **NetworkPolicy** – Kubernetes network policies restrict pod-to-pod communication
- **TLS** – Let's Encrypt via cert-manager on Kubernetes; terminate at ingress

---

## License

MIT — see [LICENSE](LICENSE) for details.
