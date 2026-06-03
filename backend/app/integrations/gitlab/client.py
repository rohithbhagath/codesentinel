import os
import gitlab
from typing import Dict, Any, List, Optional

class GitLabClient:
    """
    Client for interacting with the GitLab API using python-gitlab.
    Handles Personal Access Token (PAT) authentication, fetching Merge Requests,
    and posting review discussions/comments.
    """
    def __init__(self):
        self.gitlab_url = os.getenv("GITLAB_URL", "https://gitlab.com")
        self.token = os.getenv("GITLAB_PERSONAL_ACCESS_TOKEN")
        self.gl = None
        
        if self.token:
            # Initialize gitlab connection
            self.gl = gitlab.Gitlab(url=self.gitlab_url, private_token=self.token)

    def _get_client(self) -> gitlab.Gitlab:
        if not self.gl:
            raise ValueError("GitLab private token is not set. Cannot initialize client.")
        return self.gl

    def get_merge_request_changes(self, project_id: Any, mr_iid: int) -> List[Dict[str, Any]]:
        """
        Fetch the list of file changes and diffs for a specific GitLab Merge Request.
        """
        gl = self._get_client()
        project = gl.projects.get(project_id)
        mr = project.mergerequests.get(mr_iid)
        # Returns the diff changes
        return mr.changes().get("changes", [])

    def create_merge_request_discussion(
        self,
        project_id: Any,
        mr_iid: int,
        body: str,
        file_path: Optional[str] = None,
        line_number: Optional[int] = None,
        commit_sha: Optional[str] = None,
        base_sha: Optional[str] = None,
        start_sha: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Create a discussion thread (comment) on a Merge Request.
        If file_path and line_number are provided, comments on the specific diff line.
        """
        gl = self._get_client()
        project = gl.projects.get(project_id)
        mr = project.mergerequests.get(mr_iid)

        if file_path and line_number and commit_sha and base_sha and start_sha:
            # Inline comment on a specific line of code requires position metadata
            position = {
                "base_sha": base_sha,
                "start_sha": start_sha,
                "head_sha": commit_sha,
                "position_type": "text",
                "new_path": file_path,
                "old_path": file_path,
                "new_line": line_number
            }
            discussion = mr.discussions.create({
                "body": body,
                "position": position
            })
            return discussion.attributes
        else:
            # General comment/discussion
            discussion = mr.discussions.create({"body": body})
            return discussion.attributes

    def update_merge_request_status(self, project_id: Any, mr_iid: int, state_event: str) -> Dict[str, Any]:
        """
        Update MR state (e.g., 'close', 'reopen').
        """
        gl = self._get_client()
        project = gl.projects.get(project_id)
        mr = project.mergerequests.get(mr_iid)
        mr.state_event = state_event
        mr.save()
        return mr.attributes
