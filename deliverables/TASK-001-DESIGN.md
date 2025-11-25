# Technical Design Document: TASK-001

## GitHub API Client Module

**Task ID:** TASK-001
**Author:** Technical Lead
**Date:** 2024-11-25
**Status:** Draft

---

## 1. Problem Summary

The GitHub Analytics Dashboard requires a foundational module to interact with the GitHub REST API. Currently, there is no mechanism to fetch repository statistics from GitHub. This task creates the core API client that will enable the application to retrieve repository metrics (stars, forks, watchers, open issues) for any public GitHub repository.

The client must handle GitHub's API rate limiting gracefully using exponential backoff, ensuring reliable operation even under high usage or when rate limits are approached.

---

## 2. Current State

### Existing Codebase Analysis

| Component | Status |
|-----------|--------|
| `src/github_analytics/` | Exists - contains only `__init__.py` with version info |
| `src/github_analytics/api_client.py` | **Does not exist** - needs to be created |
| `tests/` | Exists - empty, contains only `__init__.py` |
| `tests/test_api_client.py` | **Does not exist** - needs to be created |

### Dependencies
- `requests>=2.28.0` - Already specified in `pyproject.toml`
- `pytest>=7.0.0` - Already specified in dev dependencies
- `pytest-cov>=4.0.0` - Already specified for coverage reporting

### Project Structure
```
github-analytics-dashboard/
├── src/
│   └── github_analytics/
│       └── __init__.py       # Exists (version only)
├── tests/
│   └── __init__.py           # Exists (empty)
└── pyproject.toml            # Configured with requests dependency
```

---

## 3. Proposed Solution

### High-Level Approach

Create a `GitHubClient` class that encapsulates all GitHub API interactions with built-in resilience patterns:

1. **HTTP Client Wrapper**: Use `requests.Session` for connection pooling and consistent headers
2. **Rate Limit Handling**: Implement exponential backoff with jitter for 429 responses
3. **Error Classification**: Distinct exception types for different failure modes
4. **Response Parsing**: Extract and normalize repository statistics into a consistent format

### Architecture Diagram

```
┌─────────────────────────────────────────────────────────────┐
│                      GitHubClient                           │
├─────────────────────────────────────────────────────────────┤
│  + __init__(base_url, timeout)                              │
│  + get_repo_stats(owner, repo) -> RepoStats                 │
├─────────────────────────────────────────────────────────────┤
│  - _make_request(endpoint) -> Response                      │
│  - _handle_rate_limit(response) -> bool                     │
│  - _exponential_backoff(attempt) -> float                   │
└─────────────────────────────────────────────────────────────┘
                              │
                              │ raises
                              ▼
┌─────────────────────────────────────────────────────────────┐
│                      Exceptions                             │
├─────────────────────────────────────────────────────────────┤
│  GitHubAPIError (base)                                      │
│  ├── RepositoryNotFoundError (404)                          │
│  └── RateLimitExceededError (429 after retries exhausted)   │
└─────────────────────────────────────────────────────────────┘
```

---

## 4. Components

### 4.1 New Files to Create

| File | Purpose |
|------|---------|
| `src/github_analytics/api_client.py` | Main API client module |
| `src/github_analytics/exceptions.py` | Custom exception classes |
| `tests/test_api_client.py` | Unit tests for API client |

### 4.2 Class: `GitHubClient`

**Location:** `src/github_analytics/api_client.py`

```python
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
        token: Optional[str] = None
    ) -> None:
        """Initialize GitHub API client."""

    def get_repo_stats(self, owner: str, repo: str) -> dict:
        """
        Fetch repository statistics.

        Args:
            owner: Repository owner (user or organization)
            repo: Repository name

        Returns:
            Dict with keys: stars, forks, watchers, open_issues

        Raises:
            RepositoryNotFoundError: Repository does not exist or is private
            RateLimitExceededError: Rate limit exceeded after max retries
            GitHubAPIError: Other API errors
        """

    def _make_request(self, endpoint: str) -> requests.Response:
        """Make HTTP request with retry logic."""

    def _calculate_backoff(self, attempt: int) -> float:
        """Calculate exponential backoff with jitter."""
```

### 4.3 Exception Classes

**Location:** `src/github_analytics/exceptions.py`

```python
class GitHubAPIError(Exception):
    """Base exception for GitHub API errors."""
    def __init__(self, message: str, status_code: Optional[int] = None):
        self.status_code = status_code
        super().__init__(message)

class RepositoryNotFoundError(GitHubAPIError):
    """Raised when repository is not found (404)."""
    pass

class RateLimitExceededError(GitHubAPIError):
    """Raised when rate limit is exceeded after all retries."""
    def __init__(self, message: str, reset_time: Optional[int] = None):
        self.reset_time = reset_time
        super().__init__(message, status_code=429)
```

---

## 5. Data Models

### 5.1 Repository Statistics Response

**Return Type:** `dict`

```python
{
    "stars": int,           # stargazers_count from API
    "forks": int,           # forks_count from API
    "watchers": int,        # subscribers_count from API (actual watchers)
    "open_issues": int      # open_issues_count from API
}
```

**Note on Watchers:** GitHub's API has a legacy quirk where `watchers_count` actually returns stars. The correct field for actual watchers (users watching for notifications) is `subscribers_count`.

### 5.2 GitHub API Response (Relevant Fields)

```json
{
    "stargazers_count": 1234,
    "forks_count": 567,
    "subscribers_count": 89,
    "open_issues_count": 12
}
```

---

## 6. API Contracts

### 6.1 Public Interface

#### `GitHubClient.__init__`

```python
def __init__(
    self,
    base_url: str = "https://api.github.com",
    timeout: int = 30,
    token: Optional[str] = None
) -> None
```

| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `base_url` | `str` | `"https://api.github.com"` | GitHub API base URL |
| `timeout` | `int` | `30` | Request timeout in seconds |
| `token` | `Optional[str]` | `None` | Personal access token (increases rate limit) |

#### `GitHubClient.get_repo_stats`

```python
def get_repo_stats(self, owner: str, repo: str) -> dict
```

| Parameter | Type | Description |
|-----------|------|-------------|
| `owner` | `str` | Repository owner (username or organization) |
| `repo` | `str` | Repository name |

**Returns:** `dict` with keys `stars`, `forks`, `watchers`, `open_issues`

**Raises:**
- `RepositoryNotFoundError`: When HTTP 404 received
- `RateLimitExceededError`: When HTTP 429 received after 3 retries
- `GitHubAPIError`: For other HTTP errors (5xx, etc.)

### 6.2 GitHub API Endpoint Used

```
GET /repos/{owner}/{repo}
```

**Rate Limits:**
- Unauthenticated: 60 requests/hour
- Authenticated: 5,000 requests/hour

**Response Headers for Rate Limiting:**
- `X-RateLimit-Limit`: Total allowed requests
- `X-RateLimit-Remaining`: Remaining requests
- `X-RateLimit-Reset`: Unix timestamp when limit resets

---

## 7. Error Handling

### 7.1 Error Classification Matrix

| HTTP Status | Condition | Exception | Retry? |
|-------------|-----------|-----------|--------|
| 200 | Success | None | N/A |
| 404 | Repo not found | `RepositoryNotFoundError` | No |
| 403 | Rate limited (with rate limit headers) | Retry with backoff | Yes (max 3) |
| 429 | Rate limited | Retry with backoff | Yes (max 3) |
| 429 | After 3 retries | `RateLimitExceededError` | No |
| 5xx | Server error | `GitHubAPIError` | Yes (max 3) |
| Other | Unexpected | `GitHubAPIError` | No |

### 7.2 Exponential Backoff Strategy

```python
def _calculate_backoff(self, attempt: int) -> float:
    """
    Calculate backoff time with jitter.

    Formula: min(base * 2^attempt + random_jitter, max_backoff)

    Attempt 0: 1-2 seconds
    Attempt 1: 2-4 seconds
    Attempt 2: 4-8 seconds
    """
    base_delay = self.INITIAL_BACKOFF * (2 ** attempt)
    jitter = random.uniform(0, base_delay * 0.5)
    return min(base_delay + jitter, 60.0)  # Cap at 60 seconds
```

### 7.3 Retry Flow

```
Request → 429/5xx? → Yes → Attempts < 3? → Yes → Sleep(backoff) → Retry
                                        → No  → Raise Exception
         → No → Return Response
```

---

## 8. Implementation Plan

### Phase 1: Foundation (Priority: High)

| Step | Task | File |
|------|------|------|
| 1.1 | Create exception classes | `src/github_analytics/exceptions.py` |
| 1.2 | Create GitHubClient skeleton | `src/github_analytics/api_client.py` |
| 1.3 | Implement `__init__` with session setup | `api_client.py` |
| 1.4 | Update `__init__.py` exports | `src/github_analytics/__init__.py` |

### Phase 2: Core Functionality (Priority: High)

| Step | Task | File |
|------|------|------|
| 2.1 | Implement `_make_request` with basic error handling | `api_client.py` |
| 2.2 | Implement `_calculate_backoff` | `api_client.py` |
| 2.3 | Add retry logic to `_make_request` | `api_client.py` |
| 2.4 | Implement `get_repo_stats` | `api_client.py` |

### Phase 3: Testing (Priority: High)

| Step | Task | File |
|------|------|------|
| 3.1 | Set up test fixtures and mocks | `tests/test_api_client.py` |
| 3.2 | Test successful repo stats retrieval | `tests/test_api_client.py` |
| 3.3 | Test 404 error handling | `tests/test_api_client.py` |
| 3.4 | Test rate limit handling with retries | `tests/test_api_client.py` |
| 3.5 | Test exponential backoff calculation | `tests/test_api_client.py` |
| 3.6 | Test max retries exceeded | `tests/test_api_client.py` |
| 3.7 | Verify 95%+ coverage | Run pytest with coverage |

### Estimated Effort

| Phase | Estimated Time |
|-------|---------------|
| Phase 1 | 1 hour |
| Phase 2 | 2 hours |
| Phase 3 | 2 hours |
| **Total** | **5 hours** |

---

## 9. Risks & Mitigations

### Risk 1: GitHub API Changes

| Aspect | Detail |
|--------|--------|
| **Risk** | GitHub may change API response format or endpoints |
| **Impact** | Medium - Could break stats parsing |
| **Likelihood** | Low - GitHub maintains backward compatibility |
| **Mitigation** | Use defensive parsing, document expected fields, add validation |

### Risk 2: Rate Limit Exhaustion in Production

| Aspect | Detail |
|--------|--------|
| **Risk** | Heavy usage could exhaust rate limits quickly |
| **Impact** | High - Service degradation |
| **Likelihood** | Medium - Depends on usage patterns |
| **Mitigation** | Support authentication tokens, implement caching (future task), monitor rate limit headers |

### Risk 3: Network Timeouts/Failures

| Aspect | Detail |
|--------|--------|
| **Risk** | Network issues cause request failures |
| **Impact** | Medium - Temporary service disruption |
| **Likelihood** | Medium - Network is inherently unreliable |
| **Mitigation** | Configurable timeouts, retry logic with backoff, clear error messages |

### Risk 4: Test Flakiness with Mocked Responses

| Aspect | Detail |
|--------|--------|
| **Risk** | Tests may not accurately reflect real API behavior |
| **Impact** | Low - Reduced confidence in tests |
| **Likelihood** | Low - Standard testing practice |
| **Mitigation** | Use `responses` or `unittest.mock` for HTTP mocking, add integration test markers for optional real API tests |

---

## 10. Success Criteria

### Functional Requirements

| ID | Requirement | Verification Method |
|----|-------------|---------------------|
| F1 | `get_repo_stats` returns correct stats dict | Unit test with mocked API response |
| F2 | 404 response raises `RepositoryNotFoundError` | Unit test with mocked 404 |
| F3 | 429 response triggers retry with backoff | Unit test with mocked 429 then 200 |
| F4 | Max 3 retries before raising `RateLimitExceededError` | Unit test with 4 consecutive 429s |
| F5 | Backoff follows exponential pattern | Unit test for backoff calculation |

### Non-Functional Requirements

| ID | Requirement | Verification Method |
|----|-------------|---------------------|
| N1 | 95%+ test coverage for `api_client.py` | `pytest --cov` report |
| N2 | No external API calls in unit tests | Review tests use mocking |
| N3 | Code follows project conventions | Manual review |
| N4 | All tests pass | `pytest` exit code 0 |

### Definition of Done Checklist

- [ ] `src/github_analytics/api_client.py` exists with `GitHubClient` class
- [ ] `src/github_analytics/exceptions.py` exists with custom exceptions
- [ ] `get_repo_stats(owner, repo)` method returns dict with stars, forks, watchers, open_issues
- [ ] 404 responses raise `RepositoryNotFoundError`
- [ ] 429 responses trigger up to 3 retries with exponential backoff
- [ ] After 3 failed retries, `RateLimitExceededError` is raised
- [ ] `tests/test_api_client.py` exists with comprehensive tests
- [ ] Test coverage is 95% or higher for `api_client.py`
- [ ] All tests pass with `pytest`
- [ ] Code is documented with docstrings

---

## Appendix A: Sample Usage

```python
from github_analytics.api_client import GitHubClient
from github_analytics.exceptions import RepositoryNotFoundError, RateLimitExceededError

# Basic usage
client = GitHubClient()
stats = client.get_repo_stats("microsoft", "vscode")
print(f"Stars: {stats['stars']}")
print(f"Forks: {stats['forks']}")
print(f"Watchers: {stats['watchers']}")
print(f"Open Issues: {stats['open_issues']}")

# With authentication (higher rate limit)
client = GitHubClient(token="ghp_xxxxxxxxxxxx")

# Error handling
try:
    stats = client.get_repo_stats("nonexistent", "repo")
except RepositoryNotFoundError:
    print("Repository not found")
except RateLimitExceededError as e:
    print(f"Rate limited. Resets at: {e.reset_time}")
```

---

## Appendix B: Test Strategy

### Mocking Approach

Use `unittest.mock.patch` to mock `requests.Session.get`:

```python
import unittest
from unittest.mock import Mock, patch
from github_analytics.api_client import GitHubClient
from github_analytics.exceptions import RepositoryNotFoundError

class TestGitHubClient(unittest.TestCase):

    @patch('github_analytics.api_client.requests.Session.get')
    def test_get_repo_stats_success(self, mock_get):
        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "stargazers_count": 100,
            "forks_count": 50,
            "subscribers_count": 25,
            "open_issues_count": 10
        }
        mock_get.return_value = mock_response

        client = GitHubClient()
        stats = client.get_repo_stats("owner", "repo")

        self.assertEqual(stats["stars"], 100)
        self.assertEqual(stats["forks"], 50)
        self.assertEqual(stats["watchers"], 25)
        self.assertEqual(stats["open_issues"], 10)
```

### Coverage Target

Target 95%+ coverage with the following test cases:
1. Successful API response parsing
2. 404 error handling
3. 429 rate limit with successful retry
4. 429 rate limit exhausting all retries
5. 5xx server error handling
6. Backoff calculation verification
7. Token authentication header
8. Custom base URL and timeout
