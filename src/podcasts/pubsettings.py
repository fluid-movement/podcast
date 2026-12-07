"""Publish settings: the `publish:` block, R2 credentials from .env and the resolved rclone remote."""

from __future__ import annotations

import os
import shutil
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlparse

README_HINT = "see 'Publish to your phone' in README.md"
PUBLISH_TEXT_KEYS = ("prefix", "title", "description", "author", "cover")
# In .env at the repo root, never in the tracked podcast.yaml: everything that names the account or bucket.
R2_KEYS = ("R2_S3_URL", "R2_PUBLIC_URL", "R2_ACCESS_KEY_ID", "R2_SECRET_ACCESS_KEY")
# Internal, for tests: publish into this local folder instead of R2 (then only R2_PUBLIC_URL is needed).
LOCAL_DIR_KEY = "PODCAST_PUBLISH_DIR"
R2_HOST_SUFFIX = ".r2.cloudflarestorage.com"
R2_REMOTE = "podcastr2"  # rclone remote defined through RCLONE_CONFIG_* for the rclone subprocess only
DEFAULTS = {
    "title": "Audio Lessons",
    "description": "Audio lessons generated from my own notes.",
}


class FeedError(Exception):
    """An expected publish failure: shown as one clean error line, never a traceback."""


def pub(config: dict) -> dict:
    block = config.get("publish")
    return block if isinstance(block, dict) else {}


def check_publish(config: dict, root: Path | None = None) -> list[str]:
    """Problems in the `publish:` block of the effective settings."""
    block = config.get("publish")
    if block is None:
        return []
    if not isinstance(block, dict):
        return ["publish must be a mapping (prefix, title, description, author, cover)"]
    problems = []
    moved = {"remote": "R2_S3_URL", "base_url": "R2_PUBLIC_URL"}  # account-specific: they live in .env now
    for key in sorted(set(block) - set(PUBLISH_TEXT_KEYS)):
        if key in moved:
            problems.append(f"publish.{key} is not a known setting: set {moved[key]} in .env instead; {README_HINT}")
        else:
            problems.append(f"publish.{key} is not a known setting (use: {', '.join(PUBLISH_TEXT_KEYS)})")
    for key in PUBLISH_TEXT_KEYS:
        v = block.get(key)
        if v is not None and (not isinstance(v, str) or not v.strip()):
            problems.append(f"publish.{key} must be a text value, got {v!r}")
    prefix, cover = block.get("prefix"), block.get("cover")
    if isinstance(prefix, str) and prefix.strip() and prefix_problem(prefix):
        problems.append(f"publish.prefix {prefix_problem(prefix)}, got {prefix!r}")
    if isinstance(cover, str) and cover.strip():
        if Path(cover).suffix.lower() not in (".png", ".jpg", ".jpeg"):
            problems.append(f"publish.cover must be a .png or .jpg file, got {cover!r}")
        elif root is not None and not (root / cover).is_file():
            problems.append(f"publish.cover: file {cover} not found")
    return problems


def read_env_file(path: Path) -> dict[str, str]:
    """KEY=VALUE lines from a .env file; blank lines, comments and matching quotes are handled."""
    values: dict[str, str] = {}
    if not path.is_file():
        return values
    for raw in path.read_text().splitlines():
        line = raw.strip()
        if line.startswith("export "):
            line = line[len("export "):].lstrip()
        if not line or line.startswith("#"):
            continue
        key, sep, value = line.partition("=")
        if not sep:
            continue
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        values[key.strip()] = value
    return values


def prefix_problem(prefix: str) -> str | None:
    parts = prefix.strip().split("/")
    if prefix.strip() != prefix or prefix.startswith("/") or prefix.endswith("/") or any(
            p in ("", ".", "..") for p in parts):
        return "must be a sub-path like feed or lessons/feed (no leading or trailing slash, no . or ..)"
    return None


def env_values(root: Path | None) -> dict[str, str]:
    """The publish keys that are set; values already in the process environment win over .env."""
    file_values = read_env_file(root / ".env") if root is not None else {}
    found = {}
    for key in (*R2_KEYS, LOCAL_DIR_KEY):
        value = (os.environ.get(key) or file_values.get(key) or "").strip()
        if value:
            found[key] = value
    return found


def parse_s3_url(url: str) -> tuple[str, str, str]:
    """(endpoint, bucket, account id) from https://<account>.r2.cloudflarestorage.com/<bucket>.

    Raises ValueError with a message that never repeats the value."""
    u = urlparse(url.strip())
    host = (u.hostname or "").lower()
    if u.scheme != "https" or not host.endswith(R2_HOST_SUFFIX) or host == R2_HOST_SUFFIX[1:]:
        raise ValueError(f"must be https://<account-id>{R2_HOST_SUFFIX}/<bucket>")
    if u.query or u.fragment or u.username or u.password:
        raise ValueError(f"must be https://<account-id>{R2_HOST_SUFFIX}/<bucket> with nothing after the bucket")
    parts = [p for p in u.path.split("/") if p]
    if not parts:
        raise ValueError("has no bucket: add /<bucket> after the host, as Cloudflare shows it")
    if len(parts) > 1:
        raise ValueError("must end at the bucket; put a sub-path in publish.prefix in podcast.yaml")
    return f"https://{host}", parts[0], host.split(".")[0]


def _setup_problems(values: dict[str, str]) -> list[str]:
    """What is missing or malformed in the publish keys (names only, never values)."""
    local = LOCAL_DIR_KEY in values
    required = ("R2_PUBLIC_URL",) if local else R2_KEYS
    problems = []
    missing = [key for key in required if key not in values]
    if missing:
        problems.append(f"R2 keys missing from .env: {', '.join(missing)}; {README_HINT}")
    if "R2_S3_URL" in values and not local:
        try:
            parse_s3_url(values["R2_S3_URL"])
        except ValueError as e:
            problems.append(f"R2_S3_URL in .env {e}; {README_HINT}")
    public = values.get("R2_PUBLIC_URL")
    if public and (urlparse(public).scheme != "https" or not urlparse(public).hostname):
        problems.append(f"R2_PUBLIC_URL in .env must be the bucket's public https:// URL; {README_HINT}")
    return problems


def r2_problems(config: dict, root: Path) -> list[str]:
    """Problems in the publish keys once any of them is set; none at all means publish is not set up."""
    values = env_values(root)
    return _setup_problems(values) if values else []


@dataclass
class Target:
    """Where publish writes: an rclone destination and the public URL of the same prefix."""

    spec: str  # rclone destination: podcastr2:<bucket>[/<prefix>] or a local folder
    base: str  # public URL of the prefix, without a trailing slash
    endpoint: str = ""  # R2 S3 endpoint; empty for a local folder
    creds: dict[str, str] = field(default_factory=dict)  # access keys and account id; redacted from errors


def resolve_target(config: dict, root: Path) -> Target:
    """The publish target from .env and publish.prefix, or a FeedError saying what is missing.

    Checked before anything is built: the keys in .env, rclone on PATH."""
    values = env_values(root)
    if not values:
        raise FeedError(f"publish is not set up: add {', '.join(R2_KEYS)} to .env; {README_HINT}")
    problems = _setup_problems(values)
    if problems:
        raise FeedError(problems[0])
    if not shutil.which("rclone"):
        raise FeedError(f"rclone is not installed (brew install rclone); {README_HINT}")
    prefix = (pub(config).get("prefix") or "").strip()
    suffix = f"/{prefix}" if prefix else ""
    base = values["R2_PUBLIC_URL"].rstrip("/") + suffix
    if LOCAL_DIR_KEY in values:
        return Target(spec=values[LOCAL_DIR_KEY].rstrip("/") + suffix, base=base)
    endpoint, bucket, account = parse_s3_url(values["R2_S3_URL"])
    creds = {k: values[k] for k in ("R2_ACCESS_KEY_ID", "R2_SECRET_ACCESS_KEY")} | {"account": account}
    return Target(spec=f"{R2_REMOTE}:{bucket}{suffix}", base=base, endpoint=endpoint, creds=creds)
