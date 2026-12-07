"""Publish settings: the `publish:` block, R2 credentials from .env and the resolved rclone remote."""

from __future__ import annotations

import os
import shutil
from pathlib import Path

README_HINT = "see 'Publish to your phone' in README.md"
PUBLISH_TEXT_KEYS = ("remote", "base_url", "title", "description", "author", "cover")
R2_KEYS = ("R2_ACCOUNT_ID", "R2_ACCESS_KEY_ID", "R2_SECRET_ACCESS_KEY")  # in .env at the repo root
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
        return ["publish must be a mapping (remote, base_url, title, description, author, cover)"]
    problems = []
    for key in sorted(set(block) - set(PUBLISH_TEXT_KEYS)):
        problems.append(f"publish.{key} is not a known setting (use: {', '.join(PUBLISH_TEXT_KEYS)})")
    for key in PUBLISH_TEXT_KEYS:
        v = block.get(key)
        if v is not None and (not isinstance(v, str) or not v.strip()):
            problems.append(f"publish.{key} must be a text value, got {v!r}")
    url, cover = block.get("base_url"), block.get("cover")
    if isinstance(url, str) and url.strip() and not url.startswith(("http://", "https://")):
        problems.append(f"publish.base_url must start with https://, got {url!r}")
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


def r2_credentials(root: Path | None) -> dict[str, str]:
    """The R2 keys that are set; values already in the process environment win over .env."""
    file_values = read_env_file(root / ".env") if root is not None else {}
    found = {}
    for key in R2_KEYS:
        value = (os.environ.get(key) or file_values.get(key) or "").strip()
        if value:
            found[key] = value
    return found


def is_bucket_name(remote: str) -> bool:
    """`lessons` or `lessons/feed` is an R2 bucket; `name:bucket` is an rclone remote and paths are folders."""
    return bool(remote) and ":" not in remote and not remote.startswith(("/", ".", "~"))


def r2_problems(config: dict, root: Path) -> list[str]:
    """Missing R2 keys when publish is set up for R2 (names only, never values)."""
    remote = (pub(config).get("remote") or "").strip()
    if not is_bucket_name(remote):
        return []
    missing = [key for key in R2_KEYS if key not in r2_credentials(root)]
    if not missing:
        return []
    return [f"R2 keys missing from .env: {', '.join(missing)}; {README_HINT}"]


def require_upload_setup(config: dict, root: Path) -> str:
    """The resolved rclone remote (bucket plus prefix), or a FeedError saying what is missing.

    Checked before anything is built: remote, base_url, rclone on PATH, R2 keys."""
    remote = (pub(config).get("remote") or "").strip()
    if not remote:
        raise FeedError(f"publish.remote is not set in podcast.yaml; {README_HINT}")
    if not (pub(config).get("base_url") or "").strip():
        raise FeedError(f"publish.base_url is not set in podcast.yaml; {README_HINT}")
    if not shutil.which("rclone"):
        raise FeedError(f"rclone is not installed (brew install rclone); {README_HINT}")
    if is_bucket_name(remote):
        creds = r2_credentials(root)
        missing = [key for key in R2_KEYS if key not in creds]
        if missing:
            raise FeedError(f"publish.remote {remote!r} is an R2 bucket, but these keys are missing from .env: "
                            f"{', '.join(missing)}; {README_HINT}")
        return f"{R2_REMOTE}:{remote}"
    return remote
