#!/usr/bin/env python3
"""
GitLab Merge Request Fetcher - Security Enhanced Version
Standalone tool to fetch GitLab merge requests and export to Excel with enhanced security and logging

Usage:
    python gitlab_mr_fetcher_improved.py --url https://gitlab.example.com --token YOUR_TOKEN --from-date 2025-01-01 --to-date 2025-12-31 --output mrs.xlsx

Examples:
    # Use .env file for configuration with file logging
    python gitlab_mr_fetcher_improved.py --from-date 2025-01-01 --output mrs.xlsx --log-file gitlab_fetcher.log

    # List available repositories in a group
    python gitlab_mr_fetcher_improved.py --url https://gitlab.example.com --token xxx --list-repos --group "my-group"

    # Fetch all MRs from specific repos with logging
    python gitlab_mr_fetcher_improved.py --url https://gitlab.example.com --token xxx --repos "group/project1;group/project2" --from-date 2025-01-01 --output mrs.xlsx --log-file fetcher.log

    # Fetch MRs with per-repo branch filters
    python gitlab_mr_fetcher_improved.py --url https://gitlab.example.com --token xxx --repos "group/project1:main,master;group/project2:release/*" --from-date 2025-01-01 --output mrs.xlsx

    # Fetch MRs targeting specific branches (all repos)
    python gitlab_mr_fetcher_improved.py --url https://gitlab.example.com --token xxx --repos "group/project" --branches "main,master" --from-date 2025-01-01 --output mrs.xlsx
"""

import argparse
import sys
import logging
import logging.handlers
import os
import re
import hashlib
import json
from datetime import datetime, timezone, timedelta
from typing import List, Optional, Dict, Tuple, Any
from pathlib import Path
from urllib.parse import urlparse
import fnmatch

try:
    import gitlab
except ImportError:
    print("ERROR: python-gitlab not installed. Install with: pip install python-gitlab")
    sys.exit(1)

try:
    import openpyxl
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
except ImportError:
    print("ERROR: openpyxl not installed. Install with: pip install openpyxl")
    sys.exit(1)

try:
    from dotenv import load_dotenv
    DOTENV_AVAILABLE = True
except ImportError:
    DOTENV_AVAILABLE = False


# Security constants
MAX_LOG_FILE_SIZE = 10 * 1024 * 1024  # 10 MB
MAX_LOG_BACKUP_COUNT = 5
ALLOWED_URL_SCHEMES = ['https']  # Only allow HTTPS in production
ALLOWED_OUTPUT_EXTENSIONS = ['.xlsx', '.xls']
MAX_PATH_LENGTH = 260  # Windows MAX_PATH

# Module-level logger
logger = logging.getLogger(__name__)


def get_logger(name: Optional[str] = None) -> logging.Logger:
    """
    Get a logger instance with proper module name.

    Args:
        name: Optional logger name. If None, uses the calling module's name.

    Returns:
        Logger instance with proper naming for code location tracking.
    """
    if name:
        return logging.getLogger(name)

    # Get the calling frame to determine the module name
    import inspect
    frame = inspect.currentframe()
    if frame and frame.f_back:
        module_name = frame.f_back.f_globals.get('__name__', 'gitlab_mr_fetcher')
    else:
        module_name = __name__

    return logging.getLogger(module_name)


class SensitiveDataFilter(logging.Filter):
    """
    Logging filter to mask sensitive data in log messages.

    This filter redacts tokens, passwords, and other sensitive information
    to prevent accidental exposure in log files.
    """

    # Patterns to mask sensitive data
    PATTERNS = [
        # GitLab tokens (various formats)
        (r'(token["\']?\s*[:=]\s*["\']?)([A-Za-z0-9\-_]+)(["\']?)', r'\1[REDACTED]\3'),
        (r'(private_token=)([A-Za-z0-9\-_]+)', r'\1[REDACTED]'),
        (r'(GITLAB_TOKEN=)([A-Za-z0-9\-_]+)', r'\1[REDACTED]'),
        # API tokens in headers
        (r'(Authorization:\s*Bearer\s+)([A-Za-z0-9\-_.]+)', r'\1[REDACTED]'),
        # Passwords
        (r'(password["\']?\s*[:=]\s*["\']?)([^"\'\s]+)(["\']?)', r'\1[REDACTED]\3'),
        # URLs with embedded credentials
        (r'(https?://)([^:]+):([^@]+)(@)', r'\1[REDACTED]:[REDACTED]\4'),
    ]

    def filter(self, record: logging.LogRecord) -> bool:
        """
        Filter and mask sensitive data in log records.

        Args:
            record: The log record to filter

        Returns:
            True to allow the record through (always returns True after masking)
        """
        if hasattr(record, 'msg'):
            msg = str(record.msg)
            for pattern, replacement in self.PATTERNS:
                msg = re.sub(pattern, replacement, msg, flags=re.IGNORECASE)
            record.msg = msg

        if hasattr(record, 'args') and record.args:
            new_args = []
            for arg in record.args:
                if isinstance(arg, (int, float, bool, type(None))):
                    # Preserve numeric and simple types exactly
                    new_args.append(arg)
                else:
                    arg_str = str(arg)
                    for pattern, replacement in self.PATTERNS:
                        arg_str = re.sub(pattern, replacement, arg_str, flags=re.IGNORECASE)
                    new_args.append(arg_str)
            record.args = tuple(new_args)

        return True


def cast_bool(value) -> bool:
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in ('1', 'true', 'yes', 'on')


def validate_url(url: str, allow_http: bool = False) -> bool:
    """
    Validate a GitLab URL for security compliance.

    Args:
        url: The URL to validate
        allow_http: Whether to allow HTTP URLs (default: False, only HTTPS)

    Returns:
        True if the URL is valid and secure

    Raises:
        ValueError: If the URL is invalid or insecure
    """
    if not url:
        raise ValueError("URL cannot be empty")

    try:
        parsed = urlparse(url)
    except Exception as e:
        raise ValueError(f"Invalid URL format: {e}")

    # Check scheme
    allowed_schemes = ['https', 'http'] if allow_http else ALLOWED_URL_SCHEMES
    if parsed.scheme not in allowed_schemes:
        raise ValueError(f"URL scheme must be one of {allowed_schemes}, got: {parsed.scheme}")

    # Check for embedded credentials (security risk)
    if parsed.username or parsed.password:
        raise ValueError("URLs with embedded credentials are not allowed for security reasons")

    # Check hostname
    if not parsed.hostname:
        raise ValueError("URL must have a valid hostname")

    # Warn about HTTP in production
    if parsed.scheme == 'http':
        logging.warning("⚠️ Using HTTP is not recommended for production. Consider using HTTPS.")

    return True


def get_env_or_arg(arg_value, env_value, default=None, arg_default=None, cast=str):
    """
    Return CLI arg if user explicitly set it, else env, else default.

    Args:
        arg_value: The argument value from argparse.
        env_value: The environment (.env) value.
        default: Fallback default if neither provided.
        arg_default: The parser's default value (used to detect whether user supplied CLI arg).
        cast: Type conversion function.

    Returns:
        The final resolved value with correct precedence.
    """
    if arg_value is not None and arg_value != arg_default:
        return cast(arg_value)
    if env_value is not None:
        return cast(env_value)
    return default


def validate_file_path(file_path: str, must_exist: bool = False,
                       allowed_extensions: Optional[List[str]] = None) -> Path:
    """
    Validate and sanitize file paths to prevent directory traversal attacks.

    Args:
        file_path: The file path to validate
        must_exist: Whether the file must already exist
        allowed_extensions: List of allowed file extensions (e.g., ['.xlsx', '.xls'])

    Returns:
        Sanitized Path object

    Raises:
        ValueError: If the path is invalid or insecure
    """
    if not file_path:
        raise ValueError("File path cannot be empty")

    # Convert to Path object and resolve to absolute path
    try:
        path = Path(file_path).resolve()
    except Exception as e:
        raise ValueError(f"Invalid file path: {e}")

    # Check path length (Windows limitation)
    if len(str(path)) > MAX_PATH_LENGTH:
        raise ValueError(f"Path too long (max {MAX_PATH_LENGTH} characters)")

    # Check for directory traversal attempts
    if '..' in file_path or file_path.startswith('/etc/') or file_path.startswith('/root/'):
        raise ValueError("Path traversal detected - access denied")

    # Check file extension
    if allowed_extensions:
        if not any(str(path).lower().endswith(ext) for ext in allowed_extensions):
            raise ValueError(f"File must have one of these extensions: {allowed_extensions}")

    # Check existence if required
    if must_exist and not path.exists():
        raise ValueError(f"File does not exist: {path}")

    # Check parent directory exists for output files
    if not must_exist and not path.parent.exists():
        raise ValueError(f"Parent directory does not exist: {path.parent}")

    return path


def setup_logging(verbose: bool = False, log_file: Optional[str] = None,
                 log_level: str = 'INFO', enable_rotation: bool = True):
    """
    Configure comprehensive logging for the application with file and console output.

    Args:
        verbose: If True, sets console to DEBUG level with location info.
                File logging will also use DEBUG unless log_level is more detailed.
        log_file: Path to log file. If None, only console logging is used
        log_level: Logging level for file output (DEBUG, INFO, WARNING, ERROR, CRITICAL)
                  In verbose mode, file uses the more detailed between this and DEBUG
        enable_rotation: If True, enables log rotation for file output

    Note:
        File logging is always at least as detailed as console logging to ensure
        no information is lost when debugging from log files.
    """
    # Create logger
    logger = logging.getLogger()
    logger.setLevel(logging.DEBUG)  # Capture all levels, handlers will filter

    # Clear existing handlers
    logger.handlers.clear()

    # Create formatters with code location information
    # Console formatter - simpler for readability, detailed in verbose mode
    if verbose:
        console_formatter = logging.Formatter(
            '%(asctime)s [%(levelname)s] [%(filename)s:%(lineno)d] %(funcName)s() - %(message)s',
            datefmt='%Y-%m-%d %H:%M:%S'
        )
    else:
        console_formatter = logging.Formatter(
            '%(asctime)s [%(levelname)s] %(message)s',
            datefmt='%Y-%m-%d %H:%M:%S'
        )

    # File formatter - always detailed with full code location
    file_formatter = logging.Formatter(
        '%(asctime)s.%(msecs)03d [%(levelname)s] [%(filename)s:%(lineno)d] [%(module)s.%(funcName)s] - %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S'
    )

    # Console handler
    console_handler = logging.StreamHandler()
    console_level = logging.DEBUG if verbose else logging.INFO
    console_handler.setLevel(console_level)
    console_handler.setFormatter(console_formatter)
    console_handler.addFilter(SensitiveDataFilter())  # Add sensitive data filter
    logger.addHandler(console_handler)

    # File handler (if specified)
    if log_file:
        try:
            # Validate log file path
            log_path = validate_file_path(log_file, must_exist=False,
                                        allowed_extensions=['.log', '.txt'])

            # Create log directory if it doesn't exist
            log_path.parent.mkdir(parents=True, exist_ok=True)

            if enable_rotation:
                # Rotating file handler
                file_handler = logging.handlers.RotatingFileHandler(
                    str(log_path),
                    maxBytes=MAX_LOG_FILE_SIZE,
                    backupCount=MAX_LOG_BACKUP_COUNT,
                    encoding='utf-8'
                )
            else:
                # Simple file handler
                file_handler = logging.FileHandler(str(log_path), encoding='utf-8')

            # Set file logging level
            # When verbose mode is enabled, file should be at least as detailed as console
            try:
                requested_level = getattr(logging, log_level.upper())
                if verbose:
                    # In verbose mode, use the more detailed level between DEBUG and requested
                    file_level = min(logging.DEBUG, requested_level)
                else:
                    file_level = requested_level
                file_handler.setLevel(file_level)
            except AttributeError:
                logging.warning(f"Invalid log level: {log_level}. Using INFO.")
                file_handler.setLevel(logging.DEBUG if verbose else logging.INFO)

            file_handler.setFormatter(file_formatter)
            file_handler.addFilter(SensitiveDataFilter())  # Add sensitive data filter
            logger.addHandler(file_handler)

            # Log the actual levels being used
            level_name = logging.getLevelName(file_handler.level)
            console_level_name = logging.getLevelName(console_level)

            logging.info(f"📝 File logging enabled: {log_path}")
            logging.info(f"📊 Logging levels - Console: {console_level_name}, File: {level_name}")
            if enable_rotation:
                logging.info(
                    "🔄 Log rotation enabled: max %.1fMB, %d backups",
                    float(MAX_LOG_FILE_SIZE) / 1024 / 1024,
                    int(MAX_LOG_BACKUP_COUNT),
                )

        except Exception as e:
            logging.error(f"Failed to setup file logging: {e}")
            logging.warning("Continuing with console logging only")

    # Log security audit info
    logging.info("🔒 Security features enabled: Input validation, sensitive data masking, URL validation")


def generate_audit_log_entry(action: str, details: Dict[str, Any]) -> str:
    """
    Generate an audit log entry for compliance tracking.

    Args:
        action: The action being performed (e.g., 'FETCH_MRS', 'EXPORT_EXCEL')
        details: Dictionary of details about the action

    Returns:
        Formatted audit log entry string
    """
    timestamp = datetime.now(timezone.utc).isoformat()
    user = os.getenv('USER', os.getenv('USERNAME', 'unknown'))

    # Hash sensitive data for audit trail
    if 'token' in details:
        details['token_hash'] = hashlib.sha256(details['token'].encode()).hexdigest()[:8]
        del details['token']

    audit_entry = {
        'timestamp': timestamp,
        'action': action,
        'user': user,
        'details': details
    }

    return f"AUDIT: {audit_entry}"


def load_env_file(env_file: Optional[str] = None) -> Dict[str, str]:
    """
    Load configuration from .env file with validation and extended parameter support.

    Args:
        env_file: Path to .env file (default: .env in current directory)

    Returns:
        Dictionary of environment variables with defaults applied
    """
    if not DOTENV_AVAILABLE:
        logging.debug("python-dotenv not installed. Skipping .env file loading.")
        return {}

    env_file = env_file or '.env'

    try:
        env_path = validate_file_path(env_file, must_exist=False)
        if not env_path.exists():
            logging.debug(f"No .env file found at: {env_path}")
            return {}

        logging.info(f"Loading configuration from: {env_path}")
        load_dotenv(env_path)
    except ValueError as e:
        logging.warning(f"Invalid .env file path: {e}")
        return {}

    config = {
        # Core GitLab parameters
        'GITLAB_URL': os.getenv('GITLAB_URL'),
        'GITLAB_TOKEN': os.getenv('GITLAB_TOKEN'),
        'GITLAB_REPOS': os.getenv('GITLAB_REPOS'),
        'GITLAB_GROUP': os.getenv('GITLAB_GROUP'),
        'GITLAB_BRANCHES': os.getenv('GITLAB_BRANCHES'),
        'GITLAB_FROM_DATE': os.getenv('GITLAB_FROM_DATE'),
        'GITLAB_TO_DATE': os.getenv('GITLAB_TO_DATE'),
        'GITLAB_OUTPUT': os.getenv('GITLAB_OUTPUT'),
        'GITLAB_JSON_OUTPUT': os.getenv('GITLAB_JSON_OUTPUT'),

        # Logging and verbosity
        'GITLAB_LOG_FILE': os.getenv('GITLAB_LOG_FILE'),
        'GITLAB_LOG_LEVEL': os.getenv('GITLAB_LOG_LEVEL', 'INFO'),
        'GITLAB_VERBOSE': os.getenv('GITLAB_VERBOSE', 'false').lower() in ('1', 'true', 'yes'),

        # Operational flags
        'GITLAB_ALLOW_HTTP': os.getenv('GITLAB_ALLOW_HTTP', 'false').lower() in ('1', 'true', 'yes'),
        'GITLAB_NO_PAGINATION': os.getenv('GITLAB_NO_PAGINATION', 'false').lower() in ('1', 'true', 'yes'),
        'GITLAB_NO_LOG_ROTATION': os.getenv('GITLAB_NO_LOG_ROTATION', 'false').lower() in ('1', 'true', 'yes'),

        # Advanced tuning
        'GITLAB_PRE_FILTER_BUFFER_DAYS': os.getenv('GITLAB_PRE_FILTER_BUFFER_DAYS', '180'),
        'GITLAB_SEARCH': os.getenv('GITLAB_SEARCH'),
        'GITLAB_LIST_REPOS': os.getenv('GITLAB_LIST_REPOS', 'false').lower() in ('1', 'true', 'yes'),
    }

    return {k: v for k, v in config.items() if v is not None}


def parse_date(date_str: str) -> datetime:
    """Parse date string to datetime object with validation.

    Args:
        date_str: Date string to parse

    Returns:
        Parsed datetime object

    Raises:
        ValueError: If the date string is invalid
    """
    if not date_str:
        raise ValueError("Date string cannot be empty")

    # Security: Limit date string length to prevent DoS
    if len(date_str) > 50:
        raise ValueError("Date string too long")

    # Remove any potential injection characters
    date_str = re.sub(r'[^\d\-/:\s]', '', date_str)

    try:
        return datetime.fromisoformat(date_str)
    except ValueError:
        # Try common formats if ISO parsing fails
        for fmt in ['%Y-%m-%d', '%Y/%m/%d', '%d-%m-%Y', '%d/%m/%Y']:
            try:
                return datetime.strptime(date_str, fmt)
            except ValueError:
                continue
        raise ValueError(f"Unable to parse date: {date_str}. Use format: YYYY-MM-DD")


def parse_repos_with_branches(repos_spec: str) -> List[Tuple[str, Optional[List[str]]]]:
    """Parse repository specification with validation.

    Args:
        repos_spec: Repository specification string

    Returns:
        List of tuples (repo_path, branch_list)
    """
    if not repos_spec:
        return []

    # Security: Limit input length
    if len(repos_spec) > 1000:
        raise ValueError("Repository specification too long")

    repos = []

    for repo_spec in repos_spec.split(';'):
        repo_spec = repo_spec.strip()
        if not repo_spec:
            continue

        # Validate repo path format
        if not re.match(r'^[\w\-/]+$', repo_spec.split(':')[0]):
            logging.warning(f"Skipping invalid repository path: {repo_spec}")
            continue

        if ':' in repo_spec:
            # Repo with branch filter
            repo_path, branches_str = repo_spec.split(':', 1)
            branches = [b.strip() for b in branches_str.split(',') if b.strip()]
            repos.append((repo_path.strip(), branches))
        else:
            # Repo without branch filter
            repos.append((repo_spec, None))

    return repos


def list_repositories(
    gitlab_url: str,
    gitlab_token: str,
    group: Optional[str] = None,
    search: Optional[str] = None,
    allow_http: bool = False
) -> List[Dict[str, str]]:
    """
    List available repositories from GitLab with security validation.

    Args:
        gitlab_url: GitLab instance URL
        gitlab_token: GitLab API token
        group: GitLab group to list projects from
        search: Search term to filter projects
        allow_http: Whether to allow HTTP URLs

    Returns:
        List of repository dictionaries
    """
    # Validate URL
    validate_url(gitlab_url, allow_http=allow_http)

    # Log audit entry
    logging.info(generate_audit_log_entry('LIST_REPOS', {
        'url': gitlab_url,
        'group': group,
        'search': search
    }))

    logging.info(f"Connecting to GitLab: {gitlab_url}")
    gl = gitlab.Gitlab(gitlab_url, private_token=gitlab_token)
    gl.auth()
    logging.info("Successfully authenticated to GitLab")

    projects = []

    if group:
        # Validate group name
        if not re.match(r'^[\w\-/]+$', group):
            raise ValueError(f"Invalid group name: {group}")

        logging.info(f"Fetching projects from group: {group}")
        try:
            group_obj = gl.groups.get(group)
            projects = group_obj.projects.list(all=True, include_subgroups=True)
        except Exception as e:
            logging.error(f"Failed to fetch projects from group {group}: {e}")
            return []
    else:
        logging.info("Fetching all accessible projects")
        try:
            if search:
                # Validate search term
                if len(search) > 100:
                    raise ValueError("Search term too long")
                projects = gl.projects.list(search=search, all=True)
            else:
                projects = gl.projects.list(all=True, owned=True)
        except Exception as e:
            logging.error(f"Failed to fetch projects: {e}")
            return []

    repos = []
    for project in projects:
        repos.append({
            'path': project.path_with_namespace,
            'name': project.name,
            'description': getattr(project, 'description', '') or '',
            'last_activity': getattr(project, 'last_activity_at', '')
        })

    # Sort by path
    repos.sort(key=lambda x: x['path'])

    return repos


def fetch_merge_requests(
    gitlab_url: str,
    gitlab_token: str,
    repos: Optional[List[Tuple[str, Optional[List[str]]]]] = None,
    branches: Optional[List[str]] = None,
    from_date: Optional[str] = None,
    to_date: Optional[str] = None,
    group: Optional[str] = None,
    allow_http: bool = False,
    use_pagination: bool = True,
    pre_filter_buffer_days: int = 180,
    json_output: Optional[str] = None
) -> List[dict]:
    """Fetch merge requests from GitLab with enhanced security and compliance.

    Args:
        gitlab_url: GitLab instance URL
        gitlab_token: GitLab API token
        repos: List of tuples (repo_path, branch_filter_list)
        branches: Global branch filter
        from_date: Start date in ISO format (filters by merged_at date)
        to_date: End date in ISO format (filters by merged_at date)
        group: GitLab group path
        allow_http: Whether to allow HTTP URLs (default: False)
        use_pagination: If True, process MRs page by page for efficiency (default: True)
        pre_filter_buffer_days: Days to subtract from from_date for pre-filtering (default: 180)
                                Set to 0 to disable pre-filtering entirely
        json_output: Optional path to save raw JSON data (both fetched and filtered MRs)

    Returns:
        List of merge request dictionaries
    """
    # Validate inputs
    validate_url(gitlab_url, allow_http=allow_http)

    # Log audit entry
    logging.info(generate_audit_log_entry('FETCH_MRS', {
        'url': gitlab_url,
        'repos_count': len(repos) if repos else 0,
        'group': group,
        'from_date': from_date,
        'to_date': to_date
    }))

    logging.info(f"Connecting to GitLab: {gitlab_url}")

    try:
        gl = gitlab.Gitlab(gitlab_url, private_token=gitlab_token)
        gl.auth()
        logging.info("Successfully authenticated to GitLab")
    except Exception as exc:
        logging.error(f"Failed to authenticate to GitLab: {exc}")
        raise

    # Determine which projects to scan with their branch filters
    projects_to_scan = []

    if group:
        # Validate group name
        if not re.match(r'^[\w\-/]+$', group):
            raise ValueError(f"Invalid group name: {group}")

        logging.info(f"Fetching all projects from group: {group}")
        try:
            group_obj = gl.groups.get(group)
            group_projects = group_obj.projects.list(all=True, include_subgroups=True)
            logging.info(f"Found {len(group_projects)} projects in group {group}")
            for project in group_projects:
                projects_to_scan.append((project, branches))
        except Exception as e:
            logging.error(f"Failed to fetch projects from group {group}: {e}")
            import traceback
            logging.debug(f"Full exception: {traceback.format_exc()}")
            return []
    elif repos:
        logging.info(f"Fetching specified repositories")
        for repo_path, repo_branches in repos:
            try:
                project = gl.projects.get(repo_path)
                effective_branches = repo_branches if repo_branches else branches
                projects_to_scan.append((project, effective_branches))
                logging.info(f"  {repo_path} - branches: {effective_branches or 'all'}")
            except Exception as e:
                logging.error(f"Failed to fetch repository {repo_path}: {e}")
                import traceback
                logging.debug(f"Full exception: {traceback.format_exc()}")
    else:
        logging.error("Either --repos or --group must be specified")
        return []

    # Build MR filter parameters
    mr_params = {
        'state': 'merged',
        'scope': 'all',
        'order_by': 'updated_at',
        'sort': 'desc'
    }

    # Add date filters with buffer to catch MRs created before but merged within range
    if from_date and pre_filter_buffer_days > 0:
        try:
            from_dt = datetime.fromisoformat(from_date)
            if from_dt.tzinfo is None:
                from_dt = from_dt.replace(tzinfo=timezone.utc)
            buffer_date = from_dt - timedelta(days=pre_filter_buffer_days)
            mr_params['created_after'] = buffer_date.date().isoformat()
            logging.info(f"  Using pre-filter buffer: MRs created after {buffer_date.date()} (buffer: {pre_filter_buffer_days} days)")
        except ValueError as e:
            logging.warning(f"Failed to apply pre-filter buffer: {e}")
    elif from_date and pre_filter_buffer_days == 0:
        logging.info("  Pre-filtering disabled (buffer_days=0) - fetching all merged MRs")
        # Don't add created_after filter

    # Keep to_date filter with buffer as well
    if to_date and pre_filter_buffer_days > 0:
        try:
            to_dt = datetime.fromisoformat(to_date)
            if to_dt.tzinfo is None:
                to_dt = to_dt.replace(tzinfo=timezone.utc)
            # Add buffer to to_date as well (MRs could be updated after merge)
            buffer_date = to_dt + timedelta(days=30)  # Small buffer for to_date
            mr_params['created_before'] = buffer_date.date().isoformat()
        except ValueError:
            pass  # Ignore if date parsing fails

    all_mrs = []
    all_raw_mrs = []  # For JSON export - raw data before filtering
    all_filtered_mrs = []  # For JSON export - after filtering
    total_projects = len(projects_to_scan)

    # Fetch MRs from each project
    for project_idx, (project, project_branches) in enumerate(projects_to_scan, 1):
        repo_name = project.path_with_namespace
        branches_info = f" (branches: {', '.join(project_branches)})" if project_branches else ""
        logging.info(f"[{project_idx}/{total_projects}] Scanning repository: {repo_name}{branches_info}")

        try:
            filtered_mrs = []
            branch_filtered = 0
            date_filtered = 0
            total_processed = 0

            if use_pagination:
                # Paginated fetching for efficiency
                page = 1
                per_page = 100

                while True:
                    # Fetch one page at a time
                    mrs_page = project.mergerequests.list(
                        page=page,
                        per_page=per_page,
                        **mr_params
                    )

                    if not mrs_page:
                        break  # No more pages

                    logging.info(f"  Processing page {page} ({len(mrs_page)} MRs)...")

                    for mr in mrs_page:
                        total_processed += 1

                        # Collect raw MR data for JSON export
                        if json_output:
                            raw_mr_data = {
                                'repository': repo_name,
                                'mr_id': mr.iid,
                                'mr_url': mr.web_url,
                                'title': mr.title,
                                'author': mr.author.get('name', mr.author.get('username', 'Unknown')),
                                'created_at': mr.created_at,
                                'merged_at': mr.merged_at,
                                'updated_at': getattr(mr, 'updated_at', None),
                                'target_branch': mr.target_branch,
                                'source_branch': mr.source_branch,
                                'state': mr.state,
                                'description': getattr(mr, 'description', ''),
                                'labels': getattr(mr, 'labels', [])
                            }
                            all_raw_mrs.append(raw_mr_data)

                        # Branch filter
                        if project_branches:
                            target_branch = mr.target_branch
                            matches_branch = any(
                                fnmatch.fnmatch(target_branch, pattern) or target_branch == pattern
                                for pattern in project_branches
                            )
                            if not matches_branch:
                                branch_filtered += 1
                                continue

                        # Date filter
                        if from_date or to_date:
                            merged_at = getattr(mr, 'merged_at', None)
                            if merged_at:
                                try:
                                    merged_dt = datetime.fromisoformat(merged_at.replace('Z', '+00:00'))
                                    if from_date:
                                        # Make from_date timezone-aware (assume UTC for date-only input)
                                        from_dt = datetime.fromisoformat(from_date)
                                        if from_dt.tzinfo is None:
                                            from_dt = from_dt.replace(tzinfo=timezone.utc)
                                        if merged_dt < from_dt:
                                            continue
                                    if to_date:
                                        # Make to_date timezone-aware (assume UTC for date-only input)
                                        to_dt = datetime.fromisoformat(to_date)
                                        if to_dt.tzinfo is None:
                                            to_dt = to_dt.replace(tzinfo=timezone.utc)
                                        if merged_dt > to_dt:
                                            continue
                                except (ValueError, AttributeError) as e:
                                    logging.debug(f"Failed to parse merged_at date for MR !{mr.iid} in {repo_name}: {e}")
                                    date_filtered += 1
                                    continue

                        filtered_mrs.append(mr)

                    page += 1

                logging.info(f"  Processed {total_processed} MRs total across all pages")

            else:
                # Original all-at-once fetching
                mrs = project.mergerequests.list(all=True, **mr_params)
                logging.info(f"  Found {len(mrs)} merged MRs (fetched all at once)")

                for mr_idx, mr in enumerate(mrs, 1):
                    if len(mrs) > 100 and mr_idx % 50 == 0:
                        logging.debug(f"  Processing MR {mr_idx}/{len(mrs)}...")

                    # Collect raw MR data for JSON export
                    if json_output:
                        raw_mr_data = {
                            'repository': repo_name,
                            'mr_id': mr.iid,
                            'mr_url': mr.web_url,
                            'title': mr.title,
                            'author': mr.author.get('name', mr.author.get('username', 'Unknown')),
                            'created_at': mr.created_at,
                            'merged_at': mr.merged_at,
                            'updated_at': getattr(mr, 'updated_at', None),
                            'target_branch': mr.target_branch,
                            'source_branch': mr.source_branch,
                            'state': mr.state,
                            'description': getattr(mr, 'description', ''),
                            'labels': getattr(mr, 'labels', [])
                        }
                        all_raw_mrs.append(raw_mr_data)

                    # Branch filter
                    if project_branches:
                        target_branch = mr.target_branch
                        matches_branch = any(
                            fnmatch.fnmatch(target_branch, pattern) or target_branch == pattern
                            for pattern in project_branches
                        )
                        if not matches_branch:
                            branch_filtered += 1
                            continue

                    # Date filter
                    if from_date or to_date:
                        merged_at = getattr(mr, 'merged_at', None)
                        if merged_at:
                            try:
                                merged_dt = datetime.fromisoformat(merged_at.replace('Z', '+00:00'))
                                if from_date:
                                    # Make from_date timezone-aware (assume UTC for date-only input)
                                    from_dt = datetime.fromisoformat(from_date)
                                    if from_dt.tzinfo is None:
                                        from_dt = from_dt.replace(tzinfo=timezone.utc)
                                    if merged_dt < from_dt:
                                        continue
                                if to_date:
                                    # Make to_date timezone-aware (assume UTC for date-only input)
                                    to_dt = datetime.fromisoformat(to_date)
                                    if to_dt.tzinfo is None:
                                        to_dt = to_dt.replace(tzinfo=timezone.utc)
                                    if merged_dt > to_dt:
                                        continue
                            except (ValueError, AttributeError) as e:
                                logging.debug(f"Failed to parse merged_at date for MR !{mr.iid} in {repo_name}: {e}")
                                date_filtered += 1
                                continue

                    filtered_mrs.append(mr)

            logging.info(f"  {len(filtered_mrs)} MRs match criteria")
            if branch_filtered > 0:
                logging.debug(f"  Filtered out {branch_filtered} MRs due to branch mismatch")
            if date_filtered > 0:
                logging.debug(f"  Filtered out {date_filtered} MRs due to date mismatch/parse errors")

            # Extract relevant data
            for mr in filtered_mrs:
                mr_data = {
                    'repository': repo_name,
                    'mr_id': mr.iid,
                    'mr_url': mr.web_url,
                    'title': mr.title,
                    'author': mr.author.get('name', mr.author.get('username', 'Unknown')),
                    'created_at': mr.created_at,
                    'merged_at': mr.merged_at,
                    'target_branch': mr.target_branch,
                    'source_branch': mr.source_branch
                }
                all_mrs.append(mr_data)

        except Exception as e:
            logging.error(f"Failed to fetch MRs from {repo_name}: {e}")
            import traceback
            logging.debug(f"Full exception: {traceback.format_exc()}")
            continue

    # Log summary
    logging.info("=" * 60)
    logging.info(f"SUMMARY: Total MRs fetched: {len(all_mrs)}")
    logging.info(f"SUMMARY: Scanned {total_projects} repositories")
    if all_mrs:
        dates = [mr['merged_at'] for mr in all_mrs if mr.get('merged_at')]
        if dates:
            logging.info(f"SUMMARY: Date range: {min(dates)} to {max(dates)}")
    logging.info("=" * 60)

    # Export to JSON if requested
    if json_output:
        try:
            json_data = {
                'metadata': {
                    'generated_at': datetime.now(timezone.utc).isoformat(),
                    'gitlab_url': gitlab_url,
                    'repositories': [repo[0] for repo in (repos or [])],
                    'group': group,
                    'filters': {
                        'from_date': from_date,
                        'to_date': to_date,
                        'branches': branches,
                        'pre_filter_buffer_days': pre_filter_buffer_days
                    },
                    'statistics': {
                        'total_raw_mrs': len(all_raw_mrs),
                        'total_filtered_mrs': len(all_mrs),
                        'repositories_scanned': total_projects
                    }
                },
                'raw_mrs': all_raw_mrs,  # All fetched MRs before filtering
                'filtered_mrs': all_mrs   # MRs that passed all filters
            }

            # Validate and save JSON file
            json_path = validate_file_path(json_output, must_exist=False,
                                          allowed_extensions=['.json'])

            with open(json_path, 'w', encoding='utf-8') as f:
                json.dump(json_data, f, indent=2, ensure_ascii=False, default=str)

            logging.info(f"📄 JSON data exported to: {json_path}")
            logging.info(f"   - Raw MRs: {len(all_raw_mrs)}")
            logging.info(f"   - Filtered MRs: {len(all_mrs)}")

        except Exception as e:
            logging.error(f"Failed to export JSON: {e}")
            # Don't fail the entire operation if JSON export fails

    return all_mrs


def export_to_excel(mrs: List[dict], output_file: str):
    """Export merge requests to Excel with validation.

    Args:
        mrs: List of merge request dictionaries
        output_file: Path to output Excel file
    """
    logging.info(f"Exporting {len(mrs)} MRs to Excel: {output_file}")

    # Validate output file path
    try:
        output_path = validate_file_path(output_file, must_exist=False,
                                        allowed_extensions=ALLOWED_OUTPUT_EXTENSIONS)
    except ValueError as e:
        logging.error(f"Invalid output file: {e}")
        raise

    # Log audit entry
    logging.info(generate_audit_log_entry('EXPORT_EXCEL', {
        'output_file': str(output_path),
        'mrs_count': len(mrs)
    }))

    # Check if we can write to the output file
    if output_path.exists():
        if not os.access(output_file, os.W_OK):
            logging.error(f"No write permission for file: {output_file}")
            raise PermissionError(f"No write permission for file: {output_file}")

    # Create workbook
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Merge Requests"

    # Define headers
    headers = [
        'Repository',
        'MR ID',
        'MR URL',
        'Title',
        'Author',
        'Created Date',
        'Merged Date',
        'Target Branch',
        'Source Branch'
    ]

    # Define styling
    header_fill = PatternFill(start_color='2FA2DB', end_color='2FA2DB', fill_type='solid')
    header_font = Font(bold=True, color='FFFFFF')
    border = Border(
        left=Side(style='thin', color='E5E7EB'),
        right=Side(style='thin', color='E5E7EB'),
        top=Side(style='thin', color='E5E7EB'),
        bottom=Side(style='thin', color='E5E7EB')
    )

    # Write headers
    for col_idx, header in enumerate(headers, 1):
        cell = ws.cell(row=1, column=col_idx, value=header)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal='center', vertical='center')
        cell.border = border

    # Write data
    for row_idx, mr in enumerate(mrs, 2):
        ws.cell(row=row_idx, column=1, value=mr['repository']).border = border
        ws.cell(row=row_idx, column=2, value=mr['mr_id']).border = border

        # Make URL clickable
        url_cell = ws.cell(row=row_idx, column=3, value=mr['mr_url'])
        url_cell.hyperlink = mr['mr_url']
        url_cell.font = Font(color='0563C1', underline='single')
        url_cell.border = border

        ws.cell(row=row_idx, column=4, value=mr['title']).border = border
        ws.cell(row=row_idx, column=5, value=mr['author']).border = border

        # Format dates
        try:
            created_dt = datetime.fromisoformat(mr['created_at'].replace('Z', '+00:00'))
            ws.cell(row=row_idx, column=6, value=created_dt.strftime('%Y-%m-%d %H:%M:%S')).border = border
        except (ValueError, AttributeError, TypeError) as e:
            logging.debug(f"Failed to parse created_at date for MR {mr.get('mr_id', 'unknown')}: {e}")
            ws.cell(row=row_idx, column=6, value=mr['created_at']).border = border

        try:
            merged_dt = datetime.fromisoformat(mr['merged_at'].replace('Z', '+00:00'))
            ws.cell(row=row_idx, column=7, value=merged_dt.strftime('%Y-%m-%d %H:%M:%S')).border = border
        except (ValueError, AttributeError, TypeError) as e:
            logging.debug(f"Failed to parse merged_at date for MR {mr.get('mr_id', 'unknown')}: {e}")
            ws.cell(row=row_idx, column=7, value=mr['merged_at']).border = border

        ws.cell(row=row_idx, column=8, value=mr['target_branch']).border = border
        ws.cell(row=row_idx, column=9, value=mr['source_branch']).border = border

    # Auto-size columns
    for col_idx, header in enumerate(headers, 1):
        max_length = len(header)
        for row_idx in range(2, len(mrs) + 2):
            cell_value = ws.cell(row=row_idx, column=col_idx).value
            if cell_value:
                max_length = max(max_length, len(str(cell_value)))

        adjusted_width = min(max_length + 2, 50)
        ws.column_dimensions[openpyxl.utils.get_column_letter(col_idx)].width = adjusted_width

    # Freeze header row
    ws.freeze_panes = 'A2'

    # Save workbook
    try:
        wb.save(str(output_path))
        logging.info(f"✅ Excel file saved: {output_path}")
    except Exception as e:
        logging.error(f"Failed to save Excel file: {e}")
        raise


def main():
    """Main entry point with enhanced security and compliance."""
    parser = argparse.ArgumentParser(
        description='GitLab MR Fetcher - Security Enhanced Version',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__
    )

    # Configuration
    parser.add_argument('--env-file', help='Path to .env file')
    parser.add_argument('--url', help='GitLab instance URL')
    parser.add_argument('--token', help='GitLab API token')
    parser.add_argument('--output', help='Output Excel file path')

    # Logging configuration
    parser.add_argument('--log-file', help='Path to log file for persistent logging')
    parser.add_argument('--log-level', default='INFO',
                       choices=['DEBUG', 'INFO', 'WARNING', 'ERROR', 'CRITICAL'],
                       help='Log level for file logging (default: INFO)')
    parser.add_argument('--no-log-rotation', action='store_true',
                       help='Disable log file rotation')

    # List repositories
    parser.add_argument('--list-repos', action='store_true', help='List available repositories')
    parser.add_argument('--search', help='Search term for repositories')

    # Repository selection
    parser.add_argument('--repos', help='Repository paths with optional branch filters')
    parser.add_argument('--group', help='GitLab group name')

    # Filters
    parser.add_argument('--branches', help='Global branch filter')
    parser.add_argument('--from-date', help='Start date (YYYY-MM-DD)')
    parser.add_argument('--to-date', help='End date (YYYY-MM-DD)')

    # Flags
    parser.add_argument('-v', '--verbose', action='store_true', help='Enable verbose logging')
    parser.add_argument('--allow-http', action='store_true',
                       help='Allow HTTP URLs (not recommended for production)')

    # Performance options
    parser.add_argument('--no-pagination', action='store_true',
                       help='Disable pagination and fetch all MRs at once (less efficient for large repos)')
    parser.add_argument('--pre-filter-buffer-days', type=int, default=180,
                       help='Days to subtract from from_date for pre-filtering (default: 180, set to 0 to disable)')

    # JSON export option
    parser.add_argument('--json-output',
                       help='Optional JSON file path to export raw and filtered MR data')

    args = parser.parse_args()

    # Load environment configuration
    env_config = load_env_file(args.env_file)
    logging.debug(f"Configuration resolved from .env and CLI: {json.dumps(env_config, indent=2)}")

    # --- Apply unified precedence resolution ---
    gitlab_url = get_env_or_arg(args.url, env_config.get('GITLAB_URL'))
    gitlab_token = get_env_or_arg(args.token, env_config.get('GITLAB_TOKEN'))
    repos_spec = get_env_or_arg(args.repos, env_config.get('GITLAB_REPOS'))
    group = get_env_or_arg(args.group, env_config.get('GITLAB_GROUP'))
    branches_spec = get_env_or_arg(args.branches, env_config.get('GITLAB_BRANCHES'))
    from_date = get_env_or_arg(args.from_date, env_config.get('GITLAB_FROM_DATE'))
    to_date = get_env_or_arg(args.to_date, env_config.get('GITLAB_TO_DATE'))
    output_file = get_env_or_arg(args.output, env_config.get('GITLAB_OUTPUT'))
    json_output = get_env_or_arg(args.json_output, env_config.get('GITLAB_JSON_OUTPUT'))

    # Logging options
    log_file = get_env_or_arg(args.log_file, env_config.get('GITLAB_LOG_FILE'))

    log_level= get_env_or_arg(
        args.log_level,
        env_config.get('GITLAB_LOG_LEVEL', False),
        arg_default=parser.get_default('log_level'),
        cast=str
    )

    verbose = get_env_or_arg(
        args.verbose,
        env_config.get('GITLAB_VERBOSE', False),
        arg_default=parser.get_default('verbose'),
        cast=bool
    )
    no_log_rotation = get_env_or_arg(
        args.no_log_rotation,
        env_config.get('GITLAB_NO_LOG_ROTATION', False),
        arg_default=parser.get_default('no_log_rotation'),
        cast=cast_bool
    )

    # HTTP & Pagination
    allow_http = get_env_or_arg(
        args.allow_http,
        env_config.get('GITLAB_ALLOW_HTTP', False),
        arg_default=parser.get_default('allow_http'),
        cast=cast_bool
    )
    no_pagination = get_env_or_arg(
        args.no_pagination,
        env_config.get('GITLAB_NO_PAGINATION', False),
        arg_default=parser.get_default('no_pagination'),
        cast=cast_bool
    )

    # Filtering and list operations
    search = get_env_or_arg(args.search, env_config.get('GITLAB_SEARCH'))
    list_repos = get_env_or_arg(
        args.list_repos,
        env_config.get('GITLAB_LIST_REPOS', False),
        arg_default=parser.get_default('list_repos'),
        cast=cast_bool
    )

    pre_filter_buffer_days = get_env_or_arg(
        args.pre_filter_buffer_days,
        env_config.get('GITLAB_PRE_FILTER_BUFFER_DAYS'),
        default=180,
        arg_default=parser.get_default('pre_filter_buffer_days'),
        cast=int
    )

    # Setup logging
    setup_logging(
        verbose=verbose,
        log_file=log_file,
        log_level=log_level,
        enable_rotation=not no_log_rotation
    )

    # Log startup
    logging.info("=" * 60)
    logging.info("GitLab MR Fetcher - Starting")
    logging.info(f"Version: Security Enhanced")
    logging.info(f"User: {os.getenv('USER', os.getenv('USERNAME', 'unknown'))}")
    logging.info("=" * 60)

    # Validate required arguments
    if not gitlab_url:
        parser.error("--url is required (or set GITLAB_URL in .env)")
    if not gitlab_token:
        parser.error("--token is required (or set GITLAB_TOKEN in .env)")

    # Validate URL
    try:
        validate_url(gitlab_url, allow_http=allow_http)
    except ValueError as e:
        logging.error(f"Invalid GitLab URL: {e}")
        sys.exit(1)

    # List repositories mode
    if list_repos:
        try:
            repos = list_repositories(gitlab_url, gitlab_token, group, search, allow_http=allow_http)
            if not repos:
                logging.warning("No repositories found")
                return
            print(f"\nFound {len(repos)} repositories:\n")
            print(f"{'Path':<60} {'Name':<30} {'Last Activity':<20}")
            print("-" * 110)
            for repo in repos:
                last_activity = repo['last_activity'][:10] if repo['last_activity'] else 'N/A'
                print(f"{repo['path']:<60} {repo['name']:<30} {last_activity:<20}")
            print(f"\nTotal: {len(repos)} repositories")
            return
        except Exception as e:
            logging.error(f"Failed to list repositories: {e}")
            if verbose:
                import traceback
                traceback.print_exc()
            sys.exit(1)

    # Normal fetch mode
    if not output_file:
        parser.error("--output is required (or set GITLAB_OUTPUT in .env)")
    if not repos_spec and not group:
        parser.error("Either --repos or --group is required")

    # Validate dates
    for date_value, label in [(from_date, "from-date"), (to_date, "to-date")]:
        if date_value:
            try:
                parse_date(date_value)
            except ValueError as e:
                logging.error(f"Invalid {label}: {e}")
                sys.exit(1)

    # Parse repos and branches
    repos = parse_repos_with_branches(repos_spec) if repos_spec else None
    branches = [b.strip() for b in branches_spec.split(',')] if branches_spec else None

    # Fetch MRs
    try:
        mrs = fetch_merge_requests(
            gitlab_url=gitlab_url,
            gitlab_token=gitlab_token,
            repos=repos,
            branches=branches,
            from_date=from_date,
            to_date=to_date,
            group=group,
            allow_http=allow_http,
            use_pagination=not no_pagination,
            pre_filter_buffer_days=pre_filter_buffer_days,
            json_output=json_output
        )

        if not mrs:
            logging.warning("No merge requests found matching criteria")
            sys.exit(0)

        # Export to Excel
        export_to_excel(mrs, output_file)

        logging.info(generate_audit_log_entry('COMPLETE', {
            'mrs_exported': len(mrs),
            'output_file': output_file
        }))
        logging.info("✅ Done!")

    except Exception as e:
        logging.error(f"Failed to fetch merge requests: {e}")
        if verbose:
            import traceback
            logging.error(f"Full traceback:\n{traceback.format_exc()}")
        sys.exit(1)



if __name__ == '__main__':
    main()