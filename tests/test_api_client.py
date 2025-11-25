"""Tests for GitHub API client module."""

import unittest
from unittest.mock import Mock, patch

import requests

from github_analytics.api_client import GitHubClient
from github_analytics.exceptions import (
    GitHubAPIError,
    RateLimitExceededError,
    RepositoryNotFoundError,
)


class TestGitHubClientInit(unittest.TestCase):
    """Tests for GitHubClient initialization."""

    def test_default_initialization(self):
        """Test client initializes with default values."""
        client = GitHubClient()
        self.assertEqual(client.base_url, "https://api.github.com")
        self.assertEqual(client.timeout, 30)
        self.assertIn("Accept", client._session.headers)
        self.assertIn("User-Agent", client._session.headers)
        self.assertNotIn("Authorization", client._session.headers)

    def test_custom_base_url(self):
        """Test client accepts custom base URL."""
        client = GitHubClient(base_url="https://custom.github.com/")
        self.assertEqual(client.base_url, "https://custom.github.com")

    def test_custom_timeout(self):
        """Test client accepts custom timeout."""
        client = GitHubClient(timeout=60)
        self.assertEqual(client.timeout, 60)

    def test_token_authentication(self):
        """Test client sets authorization header with token."""
        client = GitHubClient(token="ghp_test123")
        self.assertEqual(
            client._session.headers["Authorization"], "token ghp_test123"
        )


class TestGetRepoStats(unittest.TestCase):
    """Tests for get_repo_stats method."""

    def setUp(self):
        """Set up test fixtures."""
        self.client = GitHubClient()

    @patch.object(requests.Session, "get")
    def test_successful_stats_retrieval(self, mock_get):
        """Test successful repository stats retrieval."""
        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "stargazers_count": 100,
            "forks_count": 50,
            "subscribers_count": 25,
            "open_issues_count": 10,
        }
        mock_get.return_value = mock_response

        stats = self.client.get_repo_stats("owner", "repo")

        self.assertEqual(stats["stars"], 100)
        self.assertEqual(stats["forks"], 50)
        self.assertEqual(stats["watchers"], 25)
        self.assertEqual(stats["open_issues"], 10)
        mock_get.assert_called_once_with(
            "https://api.github.com/repos/owner/repo", timeout=30
        )

    @patch.object(requests.Session, "get")
    def test_missing_fields_default_to_zero(self, mock_get):
        """Test missing fields default to zero."""
        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.json.return_value = {}
        mock_get.return_value = mock_response

        stats = self.client.get_repo_stats("owner", "repo")

        self.assertEqual(stats["stars"], 0)
        self.assertEqual(stats["forks"], 0)
        self.assertEqual(stats["watchers"], 0)
        self.assertEqual(stats["open_issues"], 0)


class TestErrorHandling(unittest.TestCase):
    """Tests for error handling."""

    def setUp(self):
        """Set up test fixtures."""
        self.client = GitHubClient()

    @patch.object(requests.Session, "get")
    def test_repository_not_found_error(self, mock_get):
        """Test 404 raises RepositoryNotFoundError."""
        mock_response = Mock()
        mock_response.status_code = 404
        mock_get.return_value = mock_response

        with self.assertRaises(RepositoryNotFoundError) as context:
            self.client.get_repo_stats("nonexistent", "repo")

        self.assertEqual(context.exception.owner, "nonexistent")
        self.assertEqual(context.exception.repo, "repo")
        self.assertEqual(context.exception.status_code, 404)
        self.assertIn("nonexistent/repo", str(context.exception))

    @patch.object(requests.Session, "get")
    def test_unexpected_error_raises_github_api_error(self, mock_get):
        """Test unexpected status codes raise GitHubAPIError."""
        mock_response = Mock()
        mock_response.status_code = 418  # I'm a teapot
        mock_response.headers = {}
        mock_get.return_value = mock_response

        with self.assertRaises(GitHubAPIError) as context:
            self.client.get_repo_stats("owner", "repo")

        self.assertEqual(context.exception.status_code, 418)


class TestRateLimitHandling(unittest.TestCase):
    """Tests for rate limit handling with exponential backoff."""

    def setUp(self):
        """Set up test fixtures."""
        self.client = GitHubClient()

    @patch("github_analytics.api_client.time.sleep")
    @patch.object(requests.Session, "get")
    def test_rate_limit_retry_success(self, mock_get, mock_sleep):
        """Test rate limit triggers retry and eventually succeeds."""
        rate_limit_response = Mock()
        rate_limit_response.status_code = 429
        rate_limit_response.headers = {
            "X-RateLimit-Remaining": "0",
            "X-RateLimit-Reset": "1234567890",
        }

        success_response = Mock()
        success_response.status_code = 200
        success_response.json.return_value = {
            "stargazers_count": 100,
            "forks_count": 50,
            "subscribers_count": 25,
            "open_issues_count": 10,
        }

        mock_get.side_effect = [rate_limit_response, success_response]

        stats = self.client.get_repo_stats("owner", "repo")

        self.assertEqual(stats["stars"], 100)
        self.assertEqual(mock_get.call_count, 2)
        mock_sleep.assert_called_once()

    @patch("github_analytics.api_client.time.sleep")
    @patch.object(requests.Session, "get")
    def test_rate_limit_403_with_zero_remaining(self, mock_get, mock_sleep):
        """Test 403 with zero remaining rate limit triggers retry."""
        rate_limit_response = Mock()
        rate_limit_response.status_code = 403
        rate_limit_response.headers = {
            "X-RateLimit-Remaining": "0",
            "X-RateLimit-Reset": "1234567890",
        }

        success_response = Mock()
        success_response.status_code = 200
        success_response.json.return_value = {
            "stargazers_count": 100,
            "forks_count": 50,
            "subscribers_count": 25,
            "open_issues_count": 10,
        }

        mock_get.side_effect = [rate_limit_response, success_response]

        stats = self.client.get_repo_stats("owner", "repo")

        self.assertEqual(stats["stars"], 100)
        self.assertEqual(mock_get.call_count, 2)

    @patch("github_analytics.api_client.time.sleep")
    @patch.object(requests.Session, "get")
    def test_max_retries_exceeded_raises_error(self, mock_get, mock_sleep):
        """Test exceeding max retries raises RateLimitExceededError."""
        rate_limit_response = Mock()
        rate_limit_response.status_code = 429
        rate_limit_response.headers = {
            "X-RateLimit-Remaining": "0",
            "X-RateLimit-Reset": "1234567890",
        }
        mock_get.return_value = rate_limit_response

        with self.assertRaises(RateLimitExceededError) as context:
            self.client.get_repo_stats("owner", "repo")

        self.assertEqual(context.exception.reset_time, 1234567890)
        self.assertEqual(context.exception.status_code, 429)
        self.assertEqual(mock_get.call_count, 3)  # MAX_RETRIES

    @patch("github_analytics.api_client.time.sleep")
    @patch.object(requests.Session, "get")
    def test_rate_limit_without_reset_header(self, mock_get, mock_sleep):
        """Test rate limit error without reset time header."""
        rate_limit_response = Mock()
        rate_limit_response.status_code = 429
        rate_limit_response.headers = {}
        mock_get.return_value = rate_limit_response

        with self.assertRaises(RateLimitExceededError) as context:
            self.client.get_repo_stats("owner", "repo")

        self.assertIsNone(context.exception.reset_time)


class TestServerErrorHandling(unittest.TestCase):
    """Tests for server error handling."""

    def setUp(self):
        """Set up test fixtures."""
        self.client = GitHubClient()

    @patch("github_analytics.api_client.time.sleep")
    @patch.object(requests.Session, "get")
    def test_server_error_retry_success(self, mock_get, mock_sleep):
        """Test 5xx error triggers retry and eventually succeeds."""
        server_error_response = Mock()
        server_error_response.status_code = 503
        server_error_response.headers = {}

        success_response = Mock()
        success_response.status_code = 200
        success_response.json.return_value = {
            "stargazers_count": 100,
            "forks_count": 50,
            "subscribers_count": 25,
            "open_issues_count": 10,
        }

        mock_get.side_effect = [server_error_response, success_response]

        stats = self.client.get_repo_stats("owner", "repo")

        self.assertEqual(stats["stars"], 100)
        self.assertEqual(mock_get.call_count, 2)
        mock_sleep.assert_called_once()

    @patch("github_analytics.api_client.time.sleep")
    @patch.object(requests.Session, "get")
    def test_server_error_max_retries_exceeded(self, mock_get, mock_sleep):
        """Test server error max retries exceeded raises GitHubAPIError."""
        server_error_response = Mock()
        server_error_response.status_code = 500
        server_error_response.headers = {}
        mock_get.return_value = server_error_response

        with self.assertRaises(GitHubAPIError) as context:
            self.client.get_repo_stats("owner", "repo")

        self.assertEqual(context.exception.status_code, 500)
        self.assertIn("Server error", str(context.exception))
        self.assertEqual(mock_get.call_count, 3)


class TestRequestException(unittest.TestCase):
    """Tests for network request exceptions."""

    def setUp(self):
        """Set up test fixtures."""
        self.client = GitHubClient()

    @patch("github_analytics.api_client.time.sleep")
    @patch.object(requests.Session, "get")
    def test_request_exception_retry_success(self, mock_get, mock_sleep):
        """Test network error triggers retry and eventually succeeds."""
        success_response = Mock()
        success_response.status_code = 200
        success_response.json.return_value = {
            "stargazers_count": 100,
            "forks_count": 50,
            "subscribers_count": 25,
            "open_issues_count": 10,
        }

        mock_get.side_effect = [
            requests.ConnectionError("Network error"),
            success_response,
        ]

        stats = self.client.get_repo_stats("owner", "repo")

        self.assertEqual(stats["stars"], 100)
        self.assertEqual(mock_get.call_count, 2)

    @patch("github_analytics.api_client.time.sleep")
    @patch.object(requests.Session, "get")
    def test_request_exception_max_retries_exceeded(self, mock_get, mock_sleep):
        """Test network error max retries exceeded raises GitHubAPIError."""
        mock_get.side_effect = requests.ConnectionError("Network error")

        with self.assertRaises(GitHubAPIError) as context:
            self.client.get_repo_stats("owner", "repo")

        self.assertIn("Request failed", str(context.exception))
        self.assertEqual(mock_get.call_count, 3)


class TestExponentialBackoff(unittest.TestCase):
    """Tests for exponential backoff calculation."""

    def setUp(self):
        """Set up test fixtures."""
        self.client = GitHubClient()

    @patch("github_analytics.api_client.random.uniform")
    def test_backoff_attempt_0(self, mock_uniform):
        """Test backoff for first attempt."""
        mock_uniform.return_value = 0.25  # 25% jitter
        backoff = self.client._calculate_backoff(0)
        # base = 1.0 * 2^0 = 1.0, jitter range = 0-0.5, returns 0.25
        self.assertEqual(backoff, 1.25)

    @patch("github_analytics.api_client.random.uniform")
    def test_backoff_attempt_1(self, mock_uniform):
        """Test backoff for second attempt."""
        mock_uniform.return_value = 0.5  # 25% jitter
        backoff = self.client._calculate_backoff(1)
        # base = 1.0 * 2^1 = 2.0, jitter range = 0-1.0, returns 0.5
        self.assertEqual(backoff, 2.5)

    @patch("github_analytics.api_client.random.uniform")
    def test_backoff_attempt_2(self, mock_uniform):
        """Test backoff for third attempt."""
        mock_uniform.return_value = 1.0  # 25% jitter
        backoff = self.client._calculate_backoff(2)
        # base = 1.0 * 2^2 = 4.0, jitter range = 0-2.0, returns 1.0
        self.assertEqual(backoff, 5.0)

    @patch("github_analytics.api_client.random.uniform")
    def test_backoff_capped_at_60_seconds(self, mock_uniform):
        """Test backoff is capped at 60 seconds."""
        mock_uniform.return_value = 100.0  # Large jitter
        backoff = self.client._calculate_backoff(10)  # Would be very large
        self.assertEqual(backoff, 60.0)


class TestExceptions(unittest.TestCase):
    """Tests for custom exceptions."""

    def test_github_api_error(self):
        """Test GitHubAPIError creation."""
        error = GitHubAPIError("Test error", status_code=500)
        self.assertEqual(str(error), "Test error")
        self.assertEqual(error.status_code, 500)

    def test_github_api_error_no_status(self):
        """Test GitHubAPIError without status code."""
        error = GitHubAPIError("Test error")
        self.assertEqual(str(error), "Test error")
        self.assertIsNone(error.status_code)

    def test_repository_not_found_error(self):
        """Test RepositoryNotFoundError creation."""
        error = RepositoryNotFoundError("owner", "repo")
        self.assertEqual(error.owner, "owner")
        self.assertEqual(error.repo, "repo")
        self.assertEqual(error.status_code, 404)
        self.assertIn("owner/repo", str(error))

    def test_rate_limit_exceeded_error(self):
        """Test RateLimitExceededError creation."""
        error = RateLimitExceededError("Rate limited", reset_time=1234567890)
        self.assertEqual(error.reset_time, 1234567890)
        self.assertEqual(error.status_code, 429)
        self.assertIn("Rate limited", str(error))

    def test_rate_limit_exceeded_error_no_reset(self):
        """Test RateLimitExceededError without reset time."""
        error = RateLimitExceededError("Rate limited")
        self.assertIsNone(error.reset_time)


if __name__ == "__main__":
    unittest.main()
