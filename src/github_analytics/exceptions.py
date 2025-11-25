"""Custom exceptions for GitHub API client."""

from typing import Optional


class GitHubAPIError(Exception):
    """Base exception for GitHub API errors."""

    def __init__(self, message: str, status_code: Optional[int] = None):
        self.status_code = status_code
        super().__init__(message)


class RepositoryNotFoundError(GitHubAPIError):
    """Raised when repository is not found (404)."""

    def __init__(self, owner: str, repo: str):
        self.owner = owner
        self.repo = repo
        super().__init__(
            f"Repository '{owner}/{repo}' not found",
            status_code=404
        )


class RateLimitExceededError(GitHubAPIError):
    """Raised when rate limit is exceeded after all retries."""

    def __init__(self, message: str, reset_time: Optional[int] = None):
        self.reset_time = reset_time
        super().__init__(message, status_code=429)
