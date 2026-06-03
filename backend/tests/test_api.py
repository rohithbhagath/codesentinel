import sys
import os
import uuid
import pytest
import jwt
from unittest.mock import AsyncMock, MagicMock, patch
from fastapi.testclient import TestClient

# Adjust path to find backend modules
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from main import app
from app.db.session import get_db
from app.db.models.user import User
from app.db.models.repository import Repository
from app.db.models.pull_request import PullRequest
from app.db.models.review_job import ReviewJob
from app.db.models.finding import Finding
from app.db.models.feedback import Feedback
from app.api.deps import SECRET_KEY, ALGORITHM


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def mock_db_session():
    session = AsyncMock()
    # Mock default database operations
    mock_result = MagicMock()
    mock_result.scalars.return_value.first.return_value = None
    mock_result.scalars.return_value.all.return_value = []
    mock_result.all.return_value = []
    session.execute.return_value = mock_result
    return session


@pytest.fixture
def client(mock_db_session):
    async def override_get_db():
        yield mock_db_session

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


# Helper to generate test tokens
def get_auth_headers(email: str, role: str = "developer") -> dict:
    import jwt
    from datetime import datetime, timedelta, timezone
    expire = datetime.now(timezone.utc) + timedelta(hours=1)
    payload = {"sub": email, "exp": expire}
    token = jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)
    return {"Authorization": f"Bearer {token}"}


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

def test_read_root(client):
    response = client.get("/")
    assert response.status_code == 200
    assert response.json()["service"] == "CodeSentinel API"


def test_auth_token_generation(client, mock_db_session):
    # Mock user query to return None initially, simulating register on login
    mock_user = User(
        id=uuid.uuid4(),
        email="test@codesentinel.com",
        full_name="Test",
        role="developer",
        is_active=True
    )
    
    mock_result = MagicMock()
    mock_result.scalars.return_value.first.return_value = mock_user
    mock_db_session.execute.return_value = mock_result

    payload = {"email": "test@codesentinel.com", "password": "secure_password", "role": "developer"}
    response = client.post("/api/v1/auth/token", json=payload)
    
    assert response.status_code == 200
    data = response.json()
    assert "access_token" in data
    assert data["role"] == "developer"
    
    # Decode and verify JWT
    decoded = jwt.decode(data["access_token"], SECRET_KEY, algorithms=[ALGORITHM])
    assert decoded["sub"] == "test@codesentinel.com"


def test_jwt_auth_protection(client):
    # No auth header -> 401
    response = client.get("/api/v1/repos")
    assert response.status_code == 401
    
    # Invalid auth header -> 401
    response = client.get("/api/v1/repos", headers={"Authorization": "Bearer invalid_token"})
    assert response.status_code == 401


def test_rbac_protection(client, mock_db_session):
    # Mock user as a viewer
    viewer_user = User(
        id=uuid.uuid4(),
        email="viewer@codesentinel.com",
        full_name="Viewer",
        role="viewer",
        is_active=True
    )
    
    mock_result = MagicMock()
    mock_result.scalars.return_value.first.return_value = viewer_user
    mock_db_session.execute.return_value = mock_result
    
    repo_id = uuid.uuid4()
    headers = get_auth_headers("viewer@codesentinel.com", role="viewer")
    
    # Viewer tries to edit repo configuration -> expect 403 Forbidden
    payload = {"is_active": False}
    response = client.put(f"/api/v1/repos/{repo_id}", json=payload, headers=headers)
    assert response.status_code == 403
    
    # Mock user as an admin
    admin_user = User(
        id=uuid.uuid4(),
        email="admin@codesentinel.com",
        full_name="Admin",
        role="admin",
        is_active=True
    )
    
    # Mock repo query for database update
    mock_repo = Repository(
        id=repo_id,
        name="test-repo",
        full_name="org/test-repo",
        provider="github",
        remote_id="123",
        owner_id=admin_user.id,
        is_active=True
    )
    
    # Setup database mocks to return admin user first, and then the repository
    mock_result_admin = MagicMock()
    mock_result_admin.scalars.return_value.first.side_effect = [admin_user, mock_repo]
    mock_db_session.execute.return_value = mock_result_admin
    
    admin_headers = get_auth_headers("admin@codesentinel.com", role="admin")
    response = client.put(f"/api/v1/repos/{repo_id}", json=payload, headers=admin_headers)
    assert response.status_code == 200
    assert response.json()["is_active"] is False


@patch("app.tasks.celery_worker.run_code_review_task.delay")
def test_trigger_review_endpoint(mock_celery_delay, client, mock_db_session):
    # Mock dev user
    dev_user = User(
        id=uuid.uuid4(),
        email="dev@codesentinel.com",
        full_name="Developer",
        role="developer",
        is_active=True
    )
    
    # Mock repo query returns None (will cause manual trigger helper to mock-create)
    mock_result = MagicMock()
    mock_result.scalars.return_value.first.side_effect = [dev_user, None, None]
    mock_db_session.execute.return_value = mock_result
    
    headers = get_auth_headers("dev@codesentinel.com", role="developer")
    payload = {
        "repo_full_name": "org/calc-app",
        "pr_number": 12,
        "commit_sha": "a1b2c3d4e5f6"
    }
    
    response = client.post("/api/v1/review/trigger", json=payload, headers=headers)
    assert response.status_code == 201
    data = response.json()
    assert data["trigger_type"] == "manual"
    assert data["status"] == "pending"
    assert data["commit_sha"] == "a1b2c3d4e5f6"
    
    # Verify Celery delay was called
    mock_celery_delay.assert_called_once()


def test_stats_endpoint(client, mock_db_session):
    # Mock dev user
    dev_user = User(
        id=uuid.uuid4(),
        email="dev@codesentinel.com",
        full_name="Developer",
        role="developer",
        is_active=True
    )
    
    # Mock DB counts: Total Jobs=5, Status groupings, Findings=10, Severity groupings, Category groupings, Duration results
    mock_result = MagicMock()
    mock_result.scalars.return_value.first.return_value = dev_user
    
    # Sequence of responses to various query aggregates:
    # 1. get_current_user (dev_user)
    # 2. total jobs count (5)
    # 3. status counts ([('completed', 3), ('failed', 2)])
    # 4. total findings count (10)
    # 5. severity counts ([('critical', 2), ('warning', 8)])
    # 6. category counts ([('bug', 4), ('security', 6)])
    # 7. completed runs duration (empty for simplicity)
    mock_result.scalar.side_effect = [5, 10]
    mock_result.all.side_effect = [
        [('completed', 3), ('failed', 2)],
        [('critical', 2), ('warning', 8)],
        [('bug', 4), ('security', 6)],
        []
    ]
    mock_db_session.execute.return_value = mock_result
    
    headers = get_auth_headers("dev@codesentinel.com", role="developer")
    response = client.get("/api/v1/stats", headers=headers)
    
    assert response.status_code == 200
    data = response.json()
    assert data["total_reviews"] == 5
    assert data["completed_reviews"] == 3
    assert data["failed_reviews"] == 2
    
    # findings_by_severity is a list of FindingsBySeverityItem
    severities = {item["severity"]: item["count"] for item in data["findings_by_severity"]}
    assert severities["critical"] == 2
    assert severities["warning"] == 8

    # findings_by_category is a list of FindingsByCategoryItem
    categories = {item["category"]: item["count"] for item in data["findings_by_category"]}
    assert categories["bug"] == 4
    assert categories["security"] == 6


def test_feedback_endpoint(client, mock_db_session):
    # Mock dev user
    dev_user = User(
        id=uuid.uuid4(),
        email="dev@codesentinel.com",
        full_name="Developer",
        role="developer",
        is_active=True
    )
    
    finding_id = uuid.uuid4()
    mock_finding = Finding(
        id=finding_id,
        review_job_id=uuid.uuid4(),
        file_path="src/main.py",
        severity="warning",
        category="bug",
        message="A finding",
        rule_id="BUG-01"
    )
    
    # 1. get_current_user
    # 2. find finding
    # 3. check existing feedback (None)
    mock_result = MagicMock()
    mock_result.scalars.return_value.first.side_effect = [dev_user, mock_finding, None]
    mock_db_session.execute.return_value = mock_result
    
    headers = get_auth_headers("dev@codesentinel.com", role="developer")
    payload = {
        "finding_id": str(finding_id),
        "rating": 5,
        "comment": "Very precise warning.",
        "is_useful": True
    }
    
    response = client.post("/api/v1/feedback", json=payload, headers=headers)
    assert response.status_code == 201
    data = response.json()
    assert data["rating"] == 5
    assert data["is_useful"] is True


@patch("app.integrations.github.webhooks.verify_signature", return_value=True)
def test_github_webhook_endpoint(mock_verify, client, mock_db_session):
    # Setup DB queries for webhook handler (resolves system user, mocks repo, PR, creates job)
    mock_user = User(id=uuid.uuid4(), email="sender@github.com", full_name="sender")
    mock_result = MagicMock()
    mock_result.scalars.return_value.first.side_effect = [mock_user, None, None]
    mock_db_session.execute.return_value = mock_result

    payload = {
        "action": "opened",
        "number": 42,
        "pull_request": {
            "number": 42,
            "title": "Add helper",
            "user": {"login": "sender"},
            "head": {"ref": "feat/helper", "sha": "headsha123"},
            "base": {"ref": "main"}
        },
        "repository": {
            "id": 12345,
            "name": "calc",
            "full_name": "org/calc"
        },
        "sender": {"login": "sender"}
    }
    
    headers = {
        "X-GitHub-Event": "pull_request",
        "X-Hub-Signature-256": "sha256=validsig"
    }
    
    response = client.post("/webhooks/github", json=payload, headers=headers)
    assert response.status_code == 200
    assert response.json()["status"] == "processing"


def test_gitlab_webhook_endpoint(client, mock_db_session):
    # Setup DB queries for gitlab webhook handler
    mock_user = User(id=uuid.uuid4(), email="gitlab_sender@gitlab.com", full_name="gitlab_sender")
    mock_result = MagicMock()
    mock_result.scalars.return_value.first.side_effect = [mock_user, None, None]
    mock_db_session.execute.return_value = mock_result

    payload = {
        "object_kind": "merge_request",
        "user": {
            "username": "gitlab_sender",
            "name": "GitLab Sender"
        },
        "project": {
            "id": 987,
            "name": "gitlab-calc",
            "path_with_namespace": "org/gitlab-calc"
        },
        "object_attributes": {
            "iid": 10,
            "title": "Fix calculation bugs",
            "action": "open",
            "source_branch": "bugfix",
            "target_branch": "main",
            "last_commit": {"id": "gitlabheadsha"}
        }
    }
    
    # Mock webhook secret comparison
    with patch.dict(os.environ, {"GITLAB_WEBHOOK_SECRET": "gitlab_secret"}):
        headers = {"X-Gitlab-Token": "gitlab_secret"}
        response = client.post("/webhooks/gitlab", json=payload, headers=headers)
        assert response.status_code == 200
        assert response.json()["status"] == "processing"
