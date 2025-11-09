# GitLab MR Fetcher - Quick Start Guide

## 1. Installation (One-time setup)

```bash
# Install dependencies
pip install -r gitlab_mr_fetcher_requirements.txt
```

## 2. Get Your GitLab Token

1. Log in to GitLab
2. Go to: **User Settings** → **Access Tokens**
3. Create token with `read_api` scope
4. Copy the token

## 3. Run the Tool

### Simple Example - Fetch from one repository

```bash
python gitlab_mr_fetcher.py \
  --url https://gitlab.com \
  --token YOUR_TOKEN_HERE \
  --repos "username/project-name" \
  --from-date 2025-01-01 \
  --output my_mrs.xlsx
```

### Fetch from multiple repositories

```bash
python gitlab_mr_fetcher.py \
  --url https://gitlab.com \
  --token YOUR_TOKEN_HERE \
  --repos "org/project1,org/project2,org/project3" \
  --from-date 2025-01-01 \
  --output multi_repo_mrs.xlsx
```

### Fetch from entire group

```bash
python gitlab_mr_fetcher.py \
  --url https://gitlab.com \
  --token YOUR_TOKEN_HERE \
  --group "my-organization" \
  --from-date 2025-01-01 \
  --output group_mrs.xlsx
```

### Filter by specific branches

```bash
python gitlab_mr_fetcher.py \
  --url https://gitlab.com \
  --token YOUR_TOKEN_HERE \
  --repos "org/project" \
  --branches "main,master,production" \
  --from-date 2025-01-01 \
  --output main_branches_mrs.xlsx
```

### Filter by branch patterns (wildcards)

```bash
python gitlab_mr_fetcher.py \
  --url https://gitlab.com \
  --token YOUR_TOKEN_HERE \
  --repos "org/project" \
  --branches "release/*,hotfix/*" \
  --from-date 2025-01-01 \
  --output releases_mrs.xlsx
```

## 4. View Results

Open the generated `.xlsx` file in Excel, LibreOffice, or Google Sheets.

The file contains:
- Repository name
- MR ID
- Clickable MR URL
- Title
- Author
- Created date
- Merged date
- Target branch
- Source branch

## Common Use Cases

### Use Case 1: Monthly Report for Team

```bash
# Get all MRs merged in November 2025
python gitlab_mr_fetcher.py \
  --url https://gitlab.example.com \
  --token YOUR_TOKEN \
  --group "backend-team" \
  --from-date 2025-11-01 \
  --to-date 2025-11-30 \
  --output november_2025_mrs.xlsx
```

### Use Case 2: Audit Release Branches

```bash
# Get all MRs to release branches in 2025
python gitlab_mr_fetcher.py \
  --url https://gitlab.example.com \
  --token YOUR_TOKEN \
  --repos "company/main-product" \
  --branches "release/*" \
  --from-date 2025-01-01 \
  --to-date 2025-12-31 \
  --output releases_2025.xlsx
```

### Use Case 3: Track Production Changes

```bash
# Get all MRs to production branch this quarter
python gitlab_mr_fetcher.py \
  --url https://gitlab.example.com \
  --token YOUR_TOKEN \
  --repos "company/web-app" \
  --branches "production,main" \
  --from-date 2025-10-01 \
  --to-date 2025-12-31 \
  --output q4_production_changes.xlsx
```

### Use Case 4: Developer Activity Report

```bash
# Get all MRs from multiple projects for specific period
python gitlab_mr_fetcher.py \
  --url https://gitlab.example.com \
  --token YOUR_TOKEN \
  --repos "team/api,team/frontend,team/mobile" \
  --from-date 2025-06-01 \
  --to-date 2025-08-31 \
  --output q2_developer_activity.xlsx
```

## Tips

- **Date Format**: Always use `YYYY-MM-DD` format (e.g., `2025-01-15`)
- **Repository Path**: Use full path like `group/project` or `group/subgroup/project`
- **Branches**: Separate multiple branches with commas (no spaces)
- **Wildcards**: Use `*` in branch names like `release/*` to match patterns
- **Verbose Mode**: Add `-v` flag to see detailed progress
- **Large Results**: Tool handles pagination automatically, but may take time for large repos

## Troubleshooting

### "Authentication failed"
- Check your token is correct
- Verify token has `read_api` permission
- Make sure token hasn't expired

### "No merge requests found"
- Verify repository path is correct
- Try without `--branches` filter first
- Check date range includes actual MRs
- Add `-v` flag to see what's happening

### "Permission denied"
- Ensure you have access to the repository
- Check if repository is private
- Verify token permissions

## Getting Help

Run with `--help` to see all options:

```bash
python gitlab_mr_fetcher.py --help
```
