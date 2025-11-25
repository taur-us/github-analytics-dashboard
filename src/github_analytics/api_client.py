"""GitHub API client for fetching repository statistics."""

import random
import time
from typing import Optional

import requests

from .exceptions import (
    GitHubAPIError,
    RateLimitExceededError,
    RepositoryNotFoundError,
)


class GitHubClient:
    """Client for interacting with GitHub REST API."""

    DEFAULT_BASE_URL = "https://api.github.com"
    DEFAULT_TIMEOUT = 30
    MAX_RETRIES = 3
    INITIAL_BACKOFF = 1.0  # seconds

    def __init__(
        self,
        base_url: str = DEFAULT_BASE_URL,
        timeout: int = DEFAULT_TIMEOUT,
        token: Optional[str] = None,
    ) -> None:
        """
        Initialize GitHub API client.

        Args:
            base_url: GitHub API base URL.
            timeout: Request timeout in seconds.
            token: Personal access token for authentication.
        """
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self._session = requests.Session()
        self._session.headers.update({
            "Accept": "application/vnd.github.v3+json",
            "User-Agent": "github-analytics-dashboard",
        })
        if token:
            self._session.headers["Authorization"] = f"token {token}"

    def get_repo_stats(self, owner: str, repo: str) -> dict:
        """
        Fetch repository statistics.

        Args:
            owner: Repository owner (user or organization).
            repo: Repository name.

        Returns:
            Dict with keys: stars, forks, watchers, open_issues.

        Raises:
            RepositoryNotFoundError: Repository does not exist or is private.
            RateLimitExceededError: Rate limit exceeded after max retries.
            GitHubAPIError: Other API errors.
        """
        endpoint = f"/repos/{owner}/{repo}"
        response = self._make_request(endpoint, owner, repo)
        data = response.json()

        return {
            "stars": data.get("stargazers_count", 0),
            "forks": data.get("forks_count", 0),
            "watchers": data.get("subscribers_count", 0),
            "open_issues": data.get("open_issues_count", 0),
        }

    def _make_request(
        self, endpoint: str, owner: str, repo: str
    ) -> requests.Response:
        """
        Make HTTP request with retry logic.

        Args:
            endpoint: API endpoint path.
            owner: Repository owner (for error messages).
            repo: Repository name (for error messages).

        Returns:
            Successful response object.

        Raises:
            RepositoryNotFoundError: On 404 response.
            RateLimitExceededError: On 429 after max retries.
            GitHubAPIError: On other errors.
        """
        url = f"{self.base_url}{endpoint}"
        last_exception: Optional[Exception] = None

        for attempt in range(self.MAX_RETRIES):
            try:
                response = self._session.get(url, timeout=self.timeout)

                if response.status_code == 200:
                    return response

                if response.status_code == 404:
                    raise RepositoryNotFoundError(owner, repo)

                if response.status_code in (403, 429):
                    # Check if it's a rate limit error
                    remaining = response.headers.get("X-RateLimit-Remaining")
                    if remaining == "0" or response.status_code == 429:
                        reset_time = response.headers.get("X-RateLimit-Reset")
                        reset_timestamp = (
                            int(reset_time) if reset_time else None
                        )

                        if attempt < self.MAX_RETRIES - 1:
                            backoff = self._calculate_backoff(attempt)
                            time.sleep(backoff)
                            continue

                        raise RateLimitExceededError(
                            "Rate limit exceeded after max retries",
                            reset_time=reset_timestamp,
                        )

                if response.status_code >= 500:
                    # Server error - retry with backoff
                    if attempt < self.MAX_RETRIES - 1:
                        backoff = self._calculate_backoff(attempt)
                        time.sleep(backoff)
                        continue

                    raise GitHubAPIError(
                        f"Server error: {response.status_code}",
                        status_code=response.status_code,
                    )

                # Other unexpected errors
                raise GitHubAPIError(
                    f"Unexpected error: {response.status_code}",
                    status_code=response.status_code,
                )

            except requests.RequestException as e:
                last_exception = e
                if attempt < self.MAX_RETRIES - 1:
                    backoff = self._calculate_backoff(attempt)
                    time.sleep(backoff)
                    continue
                raise GitHubAPIError(f"Request failed: {e}") from e

        # Should not reach here, but just in case
        if last_exception:
            raise GitHubAPIError(
                f"Request failed after {self.MAX_RETRIES} retries"
            ) from last_exception
        raise GitHubAPIError(f"Request failed after {self.MAX_RETRIES} retries")

    def _calculate_backoff(self, attempt: int) -> float:
        """
        Calculate exponential backoff with jitter.

        Formula: min(base * 2^attempt + random_jitter, max_backoff)

        Args:
            attempt: Current retry attempt (0-indexed).

        Returns:
            Backoff time in seconds.
        """
        base_delay = self.INITIAL_BACKOFF * (2 ** attempt)
        jitter = random.uniform(0, base_delay * 0.5)
        return min(base_delay + jitter, 60.0)
