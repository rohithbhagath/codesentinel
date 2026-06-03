import os
import time
import jwt
import httpx
from typing import Dict, Any, Optional

class GitHubAppClient:
    """
    Client for interacting with GitHub as a GitHub App installation.
    Handles JWT generation, installation token retrieval/caching, and API actions.
    """
    def __init__(self):
        self.app_id = os.getenv("GITHUB_APP_ID")
        # Accept either file path or direct string content
        self.private_key = os.getenv("GITHUB_APP_PRIVATE_KEY", "").replace("\\n", "\n")
        self.api_url = "https://api.github.com"
        
        # In-memory token cache: {installation_id: (token, expires_at)}
        self._token_cache: Dict[int, tuple] = {}

    def _generate_jwt(self) -> str:
        """
        Generate a JWT to authenticate as the GitHub App.
        The JWT is valid for 10 minutes (we set it to 9 minutes to prevent clock skew issues).
        """
        if not self.app_id or not self.private_key:
            raise ValueError("GITHUB_APP_ID and GITHUB_APP_PRIVATE_KEY must be set in environment variables")
            
        now = int(time.time())
        payload = {
            "iat": now - 60,  # backdate 1 minute for clock skew
            "exp": now + (9 * 60),  # expires in 9 minutes
            "iss": int(self.app_id)
        }
        
        # Sign the JWT with RS256 algorithm using the App private key
        return jwt.encode(payload, self.private_key, algorithm="RS256")

    async def get_installation_access_token(self, installation_id: int) -> str:
        """
        Get a repository installation access token, leveraging cache if still valid.
        """
        # Check cache (valid if expires_at is at least 2 minutes in the future)
        if installation_id in self._token_cache:
            token, expires_at = self._token_cache[installation_id]
            if expires_at > time.time() + 120:
                return token

        jwt_token = self._generate_jwt()
        headers = {
            "Authorization": f"Bearer {jwt_token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28"
        }
        
        async with httpx.AsyncClient() as client:
            url = f"{self.api_url}/app/installations/{installation_id}/access_tokens"
            response = await client.post(url, headers=headers)
            if response.status_code != 201:
                raise Exception(f"Failed to retrieve installation token: {response.text}")
                
            data = response.json()
            token = data["token"]
            
            # Parse expires_at (ISO 8601 string, e.g. "2016-07-11T19:14:56Z")
            # Convert to epoch timestamp
            expires_at_str = data["expires_at"].replace("Z", "+00:00")
            from datetime import datetime
            expires_at = datetime.fromisoformat(expires_at_str).timestamp()
            
            # Cache the token
            self._token_cache[installation_id] = (token, expires_at)
            return token

    async def _get_auth_headers(self, installation_id: int) -> Dict[str, str]:
        """
        Helper to construct auth headers for an installation.
        """
        token = await self.get_installation_access_token(installation_id)
        return {
            "Authorization": f"token {token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28"
        }

    async def create_check_run(
        self, 
        installation_id: int, 
        owner: str, 
        repo: str, 
        name: str, 
        head_sha: str
    ) -> Dict[str, Any]:
        """
        Create a GitHub Check Run on a commit.
        """
        headers = await self._get_auth_headers(installation_id)
        url = f"{self.api_url}/repos/{owner}/{repo}/check-runs"
        payload = {
            "name": name,
            "head_sha": head_sha,
            "status": "in_progress",
            "started_at": datetime_now_iso()
        }
        
        async with httpx.AsyncClient() as client:
            response = await client.post(url, json=payload, headers=headers)
            if response.status_code != 201:
                raise Exception(f"Failed to create check run: {response.text}")
            return response.json()

    async def update_check_run(
        self,
        installation_id: int,
        owner: str,
        repo: str,
        check_run_id: int,
        status: str,  # 'queued', 'in_progress', or 'completed'
        conclusion: Optional[str] = None,  # 'success', 'failure', 'neutral', 'cancelled', etc.
        output: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Update the status and conclusion of an existing Check Run.
        """
        headers = await self._get_auth_headers(installation_id)
        url = f"{self.api_url}/repos/{owner}/{repo}/check-runs/{check_run_id}"
        
        payload = {"status": status}
        if status == "completed":
            payload["completed_at"] = datetime_now_iso()
            if conclusion:
                payload["conclusion"] = conclusion
        if output:
            payload["output"] = output
            
        async with httpx.AsyncClient() as client:
            response = await client.patch(url, json=payload, headers=headers)
            if response.status_code != 200:
                raise Exception(f"Failed to update check run: {response.text}")
            return response.json()

    async def create_pull_request_review_comment(
        self,
        installation_id: int,
        owner: str,
        repo: str,
        pull_number: int,
        commit_id: str,
        path: str,
        line: int,
        body: str,
        side: str = "RIGHT"
    ) -> Dict[str, Any]:
        """
        Post a review comment to a line on a PR's diff.
        """
        headers = await self._get_auth_headers(installation_id)
        url = f"{self.api_url}/repos/{owner}/{repo}/pulls/{pull_number}/comments"
        
        payload = {
            "body": body,
            "commit_id": commit_id,
            "path": path,
            "line": line,
            "side": side
        }
        
        async with httpx.AsyncClient() as client:
            response = await client.post(url, json=payload, headers=headers)
            if response.status_code != 201:
                raise Exception(f"Failed to post pull request comment: {response.text}")
            return response.json()

def datetime_now_iso() -> str:
    """Helper to return current UTC time in ISO format"""
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
