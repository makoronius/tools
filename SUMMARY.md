# GitLab MR Fetcher - Tool Summary

## Overview

A standalone command-line tool to fetch GitLab merge requests and export them to Excel with support for `.env` configuration, repository listing, and per-repository branch filtering.

## New Features Added

### 1. .env File Support
Load configuration from environment files instead of command-line arguments:
- `GITLAB_URL` - GitLab instance URL
- `GITLAB_TOKEN` - API token
- `GITLAB_REPOS` - Repository specification with per-repo branch filters
- `GITLAB_GROUP` - Group to fetch projects from
- `GITLAB_BRANCHES` - Global branch filter
- `GITLAB_FROM_DATE` - Start date
- `GITLAB_TO_DATE` - End date
- `GITLAB_OUTPUT` - Output Excel file path

### 2. List Repositories
Query GitLab to list available repositories before fetching MRs:
```bash
python gitlab_mr_fetcher.py --url https://gitlab.com --token xxx --list-repos --group "my-group"
```

### 3. Per-Repository Branch Filters
Specify different branch filters for each repository:
```bash
--repos "repo1:main,master;repo2:release/*,hotfix/*;repo3"
```

Format: `repo1:branch1,branch2;repo2:branch3;repo3`
- Semicolon (`;`) separates repositories
- Colon (`:`) separates repo path from branch filter
- Comma (`,`) separates multiple branches for same repo
- Repos without `:` use global `--branches` filter or fetch all branches

## Files in tools/

- **gitlab_mr_fetcher.py** - Main script (579 lines)
- **requirements.txt** - Python dependencies
- **.env.example** - Example environment configuration
- **README.md** - Full documentation
- **QUICKSTART.md** - Quick start guide
- **SUMMARY.md** - This file

## Installation

```bash
cd tools
pip install -r requirements.txt
```

## Quick Examples

### Using .env file
```bash
# 1. Copy and configure .env
cp .env.example .env
# Edit .env with your GitLab URL, token, repos, etc.

# 2. Run with minimal args (reads from .env)
python gitlab_mr_fetcher.py
```

### List repositories
```bash
# List all repos in a group
python gitlab_mr_fetcher.py --url https://gitlab.com --token xxx --list-repos --group "my-org"

# Search for specific repos
python gitlab_mr_fetcher.py --url https://gitlab.com --token xxx --list-repos --search "api"
```

### Fetch with per-repo branch filters
```bash
python gitlab_mr_fetcher.py \
  --url https://gitlab.com \
  --token xxx \
  --repos "frontend/web:main,production;backend/api:release/*;mobile/app" \
  --branches "master" \
  --from-date 2025-01-01 \
  --output mrs_2025.xlsx
```

In this example:
- `frontend/web` - only MRs to `main` or `production` branches
- `backend/api` - only MRs to branches matching `release/*` pattern
- `mobile/app` - MRs to `master` branch (uses global `--branches`)

### Fetch from entire group
```bash
python gitlab_mr_fetcher.py \
  --url https://gitlab.com \
  --token xxx \
  --group "engineering" \
  --branches "main,master,production" \
  --from-date 2025-01-01 \
  --output engineering_mrs.xlsx
```

## Excel Output

The tool generates a formatted Excel file with:
- Blue header row
- Clickable MR URLs
- Formatted dates (YYYY-MM-DD HH:MM:SS)
- Auto-sized columns
- Frozen header row

Columns:
1. Repository
2. MR ID
3. MR URL (clickable)
4. Title
5. Author
6. Created Date
7. Merged Date
8. Target Branch
9. Source Branch

## Technical Details

### Date Filtering
- **Pre-filter**: Uses `created_at` (when MR was created) to reduce API calls
- **Final filter**: Uses `merged_at` (when MR was merged) for accurate date range

This ensures old MRs that were recently updated don't appear in recent reports.

### Branch Filtering
- Supports wildcards: `release/*` matches `release/1.0`, `release/2.0`, etc.
- Per-repository filters override global filter
- If no filter specified, fetches all branches

### Authentication
Requires GitLab API token with `read_api` scope.

## Troubleshooting

### "python-dotenv not installed"
Optional dependency for .env support:
```bash
pip install python-dotenv
```

### "No repositories found"
- Check group name is correct
- Verify token has access to group
- Try without `--group` to list all accessible repos

### "No merge requests found"
- Verify date range includes actual MRs
- Try without `--branches` filter first
- Use `-v` flag for verbose output

## Changelog

### Version 2.0 (Current)
- Added .env file support
- Added repository listing (`--list-repos`)
- Added per-repository branch filters
- Changed separator from comma to semicolon for repos
- Added `--env-file` option
- Made all arguments optional (can use .env)

### Version 1.0
- Initial release
- Basic MR fetching
- Global branch filtering
- Excel export
