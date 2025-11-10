# Python Developer Tools

A collection of Python utilities for developer productivity and GitLab workflows.

## Tools

### 1. GitLab Merge Request Fetcher (`gitlab_mr_fetcher.py`)

Fetch GitLab merge requests and export them to Excel with enhanced security and compliance features.

**Key Features:**
- Fetch MRs from specific repositories or entire GitLab groups
- Filter by date range and target branch (supports wildcards like `release/*`)
- Per-repository branch filtering for granular control
- JSON export for raw and filtered MR data
- Security features: sensitive data masking, input validation, HTTPS enforcement
- Persistent file logging with automatic rotation
- Audit trail generation
- Export to formatted Excel with clickable URLs

### 2. Print Source to PDF (`print_source_to_pdf.py`)

Export Python source code to beautifully formatted PDF with syntax highlighting.

**Key Features:**
- Pygments syntax highlighting with customizable color schemes
- Line numbers and continuation marks for wrapped lines
- Token-aware wrapping (preserves syntax coloring across line breaks)
- Cross-platform monospace font detection (Consolas/Menlo/DejaVu/Courier)
- Proper indentation and tab handling
- Professional formatting with headers and page breaks

## Installation

Install all required dependencies:

```bash
pip install -r requirements.txt
```

Or install dependencies for specific tools:

```bash
# For GitLab MR Fetcher
pip install python-gitlab openpyxl python-dotenv

# For Print Source to PDF
pip install reportlab pygments
```

## Usage

### GitLab Merge Request Fetcher

#### Basic Syntax

```bash
python gitlab_mr_fetcher.py --url <GITLAB_URL> --token <TOKEN> --output <OUTPUT_FILE> [OPTIONS]
```

#### Required Arguments

- `--url`: GitLab instance URL (e.g., `https://gitlab.example.com`)
- `--token`: GitLab API token with `read_api` permissions
- `--output`: Output Excel file path (e.g., `mrs.xlsx`)
- `--repos` OR `--group`: Either comma-separated repository paths or group name

### Optional Arguments

- `--branches`: Comma-separated list of target branch names/patterns (supports wildcards)
- `--from-date`: Start date in YYYY-MM-DD format (filters by merged date)
- `--to-date`: End date in YYYY-MM-DD format (filters by merged date)
- `-v, --verbose`: Enable verbose logging

#### Security & Logging Options

- `--log-file`: Path to log file for persistent logging (e.g., `gitlab_fetch.log`)
- `--log-level`: Log level for file logging (DEBUG, INFO, WARNING, ERROR, CRITICAL) - default: INFO
  - Note: In verbose mode, file automatically uses DEBUG to match console detail level
- `--no-log-rotation`: Disable automatic log file rotation
- `--allow-http`: Allow HTTP URLs (not recommended for production)
- `--env-file`: Path to .env file for configuration (default: `.env` in current directory)
- `--list-repos`: List available repositories and exit
- `--search`: Search term to filter repositories (use with `--list-repos`)

#### Performance & Accuracy Options

- `--pre-filter-buffer-days`: Days before from_date to start pre-filtering (default: 180)
  - Prevents missing MRs created before but merged within date range
  - Set to 0 to disable pre-filtering for 100% accuracy (fetches all MRs)
  - Higher values catch more long-running MRs but fetch more data
- `--no-pagination`: Disable efficient page-by-page processing
  - Uses original all-at-once fetching (higher memory usage)
  - May be needed for specific workflows requiring all data in memory
- `--json-output`: Export raw and filtered MR data to JSON file
  - Includes metadata about the fetch operation
  - Contains both raw (all fetched) and filtered MR data
  - Useful for audit trails and reprocessing

## Examples

### 1. Fetch all MRs from specific repositories

```bash
python gitlab_mr_fetcher.py \
  --url https://gitlab.example.com \
  --token glpat-xxxxxxxxxxxxxxxxxxxx \
  --repos "infrastructure/terraform,infrastructure/ansible" \
  --from-date 2025-01-01 \
  --to-date 2025-12-31 \
  --output infrastructure_mrs_2025.xlsx
```

### 2. Fetch MRs from all projects in a group

```bash
python gitlab_mr_fetcher.py \
  --url https://gitlab.example.com \
  --token glpat-xxxxxxxxxxxxxxxxxxxx \
  --group "my-company/backend" \
  --from-date 2025-06-01 \
  --output backend_mrs_q2.xlsx
```

### 3. Fetch MRs targeting specific branches

```bash
python gitlab_mr_fetcher.py \
  --url https://gitlab.example.com \
  --token glpat-xxxxxxxxxxxxxxxxxxxx \
  --repos "mobile/android-app" \
  --branches "main,master" \
  --from-date 2025-01-01 \
  --output android_production_mrs.xlsx
```

### 4. Fetch MRs targeting release branches (with wildcards)

```bash
python gitlab_mr_fetcher.py \
  --url https://gitlab.example.com \
  --token glpat-xxxxxxxxxxxxxxxxxxxx \
  --repos "backend/api" \
  --branches "release/*,hotfix/*" \
  --from-date 2025-01-01 \
  --output api_releases_2025.xlsx \
  --verbose
```

### 5. Fetch all MRs from a single repository (no branch filter)

```bash
python gitlab_mr_fetcher.py \
  --url https://gitlab.example.com \
  --token glpat-xxxxxxxxxxxxxxxxxxxx \
  --repos "frontend/web-app" \
  --from-date 2025-01-01 \
  --to-date 2025-03-31 \
  --output webapp_q1_mrs.xlsx
```

### 6. Fetch MRs from multiple repositories with date range

```bash
python gitlab_mr_fetcher.py \
  --url https://gitlab.example.com \
  --token glpat-xxxxxxxxxxxxxxxxxxxx \
  --repos "devops/ci-cd,devops/monitoring,devops/logging" \
  --from-date 2025-10-01 \
  --to-date 2025-12-31 \
  --output devops_q4_mrs.xlsx
```

### 7. Fetch MRs with file logging enabled

```bash
python gitlab_mr_fetcher.py \
  --url https://gitlab.example.com \
  --token glpat-xxxxxxxxxxxxxxxxxxxx \
  --repos "backend/api" \
  --from-date 2025-01-01 \
  --output api_mrs.xlsx \
  --log-file gitlab_fetch.log \
  --log-level INFO
```

### 8. List available repositories in a group

```bash
python gitlab_mr_fetcher.py \
  --url https://gitlab.example.com \
  --token glpat-xxxxxxxxxxxxxxxxxxxx \
  --list-repos \
  --group "my-company" \
  --search "backend"
```

### 9. Fetch MRs with per-repository branch filters

```bash
python gitlab_mr_fetcher.py \
  --url https://gitlab.example.com \
  --token glpat-xxxxxxxxxxxxxxxxxxxx \
  --repos "frontend/web:main,master;backend/api:release/*;mobile/app:develop" \
  --from-date 2025-01-01 \
  --output multi_project_mrs.xlsx \
  --log-file fetcher.log
```

### 10. Ensure 100% accuracy (no pre-filtering)

```bash
python gitlab_mr_fetcher.py \
  --url https://gitlab.example.com \
  --token glpat-xxxxxxxxxxxxxxxxxxxx \
  --repos "backend/api" \
  --from-date 2025-01-01 \
  --output all_mrs.xlsx \
  --pre-filter-buffer-days 0
```

This fetches ALL merged MRs and filters client-side, ensuring no MRs are missed.

### 11. Export to both Excel and JSON

```bash
python gitlab_mr_fetcher.py \
  --url https://gitlab.example.com \
  --token glpat-xxxxxxxxxxxxxxxxxxxx \
  --repos "backend/api" \
  --from-date 2025-01-01 \
  --to-date 2025-01-31 \
  --output january_mrs.xlsx \
  --json-output january_mrs.json \
  --log-file fetcher.log
```

The JSON file will contain:
- Metadata (timestamp, filters, statistics)
- Raw MRs (all fetched before filtering)
- Filtered MRs (those that passed all filters)

### 12. Use environment file for configuration

Create a `.env` file:

```env
GITLAB_URL=https://gitlab.example.com
GITLAB_TOKEN=glpat-xxxxxxxxxxxxxxxxxxxx
GITLAB_LOG_FILE=gitlab_fetcher.log
GITLAB_LOG_LEVEL=INFO
GITLAB_JSON_OUTPUT=mrs_data.json
```

Then run:

```bash
python gitlab_mr_fetcher.py \
  --repos "infrastructure/terraform" \
  --from-date 2025-01-01 \
  --output terraform_mrs.xlsx
```

## Creating a GitLab API Token

1. Log in to your GitLab instance
2. Go to **User Settings** → **Access Tokens**
3. Create a new token with `read_api` scope
4. Copy the token (you won't be able to see it again)

## Output

The tool generates an Excel file with:

- **Formatted headers** with blue background
- **Clickable URLs** for merge requests
- **Properly formatted dates**
- **Auto-sized columns**
- **Frozen header row** for easy scrolling

## Filtering Logic

1. **Pre-filter**: Uses `created_at` to reduce API calls (MRs created in the date range)
2. **Branch filter**: Filters by target branch (supports wildcards with `*`)
3. **Final filter**: Filters by `merged_at` to get MRs actually merged in the period

This ensures accurate results even when MRs have recent updates but were merged long ago.

## Troubleshooting

### Authentication Failed

- Verify your token is correct
- Ensure token has `read_api` scope
- Check if token has expired

### No MRs Found

- Verify repository paths are correct (use group/project format)
- Check date range is correct
- Try without branch filter first
- Use `--verbose` flag for detailed logging

### Permission Denied

- Ensure your GitLab user has access to the specified repositories
- Check if repositories are private and token has appropriate permissions

## Security & Compliance Features

### Data Protection

1. **Sensitive Data Masking**: All tokens, passwords, and credentials are automatically masked in logs
2. **Input Validation**: All inputs are validated to prevent injection attacks
3. **Path Traversal Protection**: File paths are sanitized to prevent directory traversal
4. **HTTPS Enforcement**: By default, only HTTPS URLs are allowed (use `--allow-http` to override)

### Logging & Audit

1. **File Logging**: Persistent logging to file with automatic rotation
   - Max file size: 10MB per log file
   - Keeps up to 5 backup files
   - Timestamps with millisecond precision
   - **Code location tracking**: Each log entry shows `[filename:line] [module.function]`
   - Example: `[gitlab_mr_fetcher.py:579] [gitlab_mr_fetcher.fetch_merge_requests]`
   - Detailed context for debugging and troubleshooting

2. **Audit Trail**: All operations are logged with:
   - Timestamp
   - User information
   - Action performed
   - Anonymized token hash

3. **Log Levels**: Configurable logging levels for different use cases:
   - `DEBUG`: Detailed information for troubleshooting
   - `INFO`: General operational information
   - `WARNING`: Warning messages
   - `ERROR`: Error messages only
   - `CRITICAL`: Critical issues only

### Environment Variables

The tool supports `.env` files for secure configuration. **All command-line options** have corresponding environment variables with the precedence: **CLI arguments > environment variables > defaults**.

```env
# Core GitLab Configuration
GITLAB_URL=https://gitlab.example.com
GITLAB_TOKEN=your_token_here
GITLAB_REPOS=repo1;repo2
GITLAB_GROUP=my-group
GITLAB_BRANCHES=main,master
GITLAB_FROM_DATE=2025-01-01
GITLAB_TO_DATE=2025-12-31

# Output Configuration
GITLAB_OUTPUT=output.xlsx
GITLAB_JSON_OUTPUT=output.json

# Logging Configuration
GITLAB_LOG_FILE=gitlab_fetcher.log
GITLAB_LOG_LEVEL=INFO

# Operational Flags (true/false, 1/0, yes/no, on/off)
GITLAB_VERBOSE=false
GITLAB_ALLOW_HTTP=false
GITLAB_NO_PAGINATION=false
GITLAB_NO_LOG_ROTATION=false

# Performance Tuning
GITLAB_PRE_FILTER_BUFFER_DAYS=180

# Repository Discovery
GITLAB_LIST_REPOS=false
GITLAB_SEARCH=
```

**Boolean Values**: Environment variables accepting boolean values support multiple formats:
- True: `true`, `1`, `yes`, `on`
- False: `false`, `0`, `no`, `off`

See `.env.example` for comprehensive documentation and examples.

## Notes

- The tool fetches **merged** merge requests only
- Date filtering is based on **merged_at** date (when MR was merged, not created)
- Branch filtering supports wildcards: `release/*` matches `release/1.0`, `release/2.0`, etc.
- Per-repository branch filters: Use `repo:branch1,branch2` syntax
- Large repositories may take time to fetch all MRs (progress is logged)
- Log files are automatically rotated when they reach 10MB

---

### Print Source to PDF

#### Basic Syntax

```bash
python print_source_to_pdf.py [input.py] [output.pdf]
```

#### Arguments

- `input.py`: Python source file to convert (optional, defaults to `gitlab_mr_fetcher.py`)
- `output.pdf`: Output PDF file path (optional, defaults to `<input>.pdf`)

#### Examples

1. **Convert with default settings**

```bash
python print_source_to_pdf.py my_script.py my_script.pdf
```

2. **Use default output filename**

```bash
python print_source_to_pdf.py my_script.py
# Creates my_script.pdf
```

3. **Use defaults (converts gitlab_mr_fetcher.py)**

```bash
python print_source_to_pdf.py
# Creates gitlab_mr_fetcher.pdf
```

#### Features

- **Syntax Highlighting**: Full Pygments support with color-coded tokens
  - Keywords (blue)
  - Functions (green)
  - Classes (dark blue)
  - Strings (brown)
  - Comments (gray)
  - Numbers (red)

- **Smart Formatting**:
  - Line numbers in gutter
  - Continuation marks (`>`) for wrapped lines
  - Tab expansion (4 spaces)
  - Automatic page breaks
  - Professional headers on each page

- **Cross-Platform**: Automatically detects and uses system monospace fonts:
  - Windows: Consolas, Courier New, Lucida Console
  - macOS: Menlo, Courier New
  - Linux: DejaVu Sans Mono, Liberation Mono

---
