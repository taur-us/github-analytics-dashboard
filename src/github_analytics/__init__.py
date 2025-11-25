"""GitHub Analytics Dashboard - CLI tool for GitHub repo statistics."""

__version__ = "0.1.0"

from .api_client import GitHubClient
from .exceptions import (
    GitHubAPIError,
    RateLimitExceededError,
    RepositoryNotFoundError,
)

__all__ = [
    "GitHubClient",
    "GitHubAPIError",
    "RateLimitExceededError",
    "RepositoryNotFoundError",
]
