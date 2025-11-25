# GitHub Analytics Dashboard

A Python CLI tool for fetching and analyzing GitHub repository statistics.

## Features

- Fetch repo stats (stars, forks, watchers, issues)
- Compare multiple repositories
- Cache API responses
- Export to JSON, CSV, Markdown

## Installation

```bash
pip install -e .
```

## Usage

```bash
# Get stats for a repo
gh-analytics stats owner/repo

# Compare repos
gh-analytics compare owner/repo1 owner/repo2
```

## Development

```bash
pip install -e ".[dev]"
pytest
```
