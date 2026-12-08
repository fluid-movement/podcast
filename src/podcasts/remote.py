"""The bucket prefix publish owns, reached through rclone. Every call is one rclone command on one object."""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

from .pubsettings import S3_REMOTE, FeedError, Target

# Messages rclone prints when it cannot reach the network at all.
_OFFLINE_HINTS = ("no such host", "dial tcp", "i/o timeout", "network is unreachable", "connection refused",
                  "temporary failure in name resolution", "context deadline exceeded", "no route to host",
                  "connection reset", "tls handshake timeout")
QUICK = ["--contimeout", "10s", "--retries", "1", "--low-level-retries", "1"]  # for calls that must not hang


class Offline(FeedError):
    """The remote could not be reached."""


def _is_local(spec: str) -> bool:
    return ":" not in spec or spec.startswith(("/", ".", "~"))


def lock_key(spec: str) -> str:
    """What identifies the bucket+prefix for the machine-wide publish lock."""
    return str(Path(spec).expanduser().resolve()) if _is_local(spec) else spec


class Remote:
    def __init__(self, target: Target):
        self.spec = target.spec
        self.secrets = [v for v in target.creds.values() if v]  # redacted from rclone errors
        self.env = dict(os.environ)
        if target.endpoint:  # defined for the subprocess only; no config file is touched
            prefix = f"RCLONE_CONFIG_{S3_REMOTE.upper()}_"
            self.env.update({
                prefix + "TYPE": "s3",
                prefix + "PROVIDER": "Other",
                prefix + "ACCESS_KEY_ID": target.creds["S3_ACCESS_KEY_ID"],
                prefix + "SECRET_ACCESS_KEY": target.creds["S3_SECRET_ACCESS_KEY"],
                prefix + "ENDPOINT": target.endpoint,
                prefix + "NO_CHECK_BUCKET": "true",  # a key limited to one bucket cannot create buckets
            })
            if target.region:
                self.env[prefix + "REGION"] = target.region

    def dest(self, name: str = "") -> str:
        if not name:
            return self.spec
        return self.spec + name if self.spec.endswith((":", "/")) else f"{self.spec}/{name}"

    def _run(self, cmd: list[str], ok: tuple[int, ...] = (0,)) -> subprocess.CompletedProcess:
        try:
            res = subprocess.run(cmd, capture_output=True, text=True, env=self.env)
        except OSError as e:
            raise FeedError(f"cannot run rclone: {e}") from e
        if res.returncode not in ok:
            detail = (res.stderr or res.stdout).strip()
            for secret in self.secrets:
                detail = detail.replace(secret, "***")
            what = f"rclone failed ({' '.join(cmd[:2])}): {detail}"
            if any(h in detail.lower() for h in _OFFLINE_HINTS):
                raise Offline(f"offline: cannot reach {self.spec}; {what}")
            raise FeedError(what)
        return res

    def list(self, extra: list[str] | None = None) -> dict[str, int]:
        """Every object under the prefix: key -> size. A non-zero exit raises (nothing is assumed empty)."""
        res = self._run(["rclone", "lsjson", "-R", "--files-only", *(extra or []), self.spec])
        try:
            entries = json.loads(res.stdout or "null")
            return {e["Path"]: int(e.get("Size", -1)) for e in entries if not e.get("IsDir")}
        except (ValueError, TypeError, KeyError, AttributeError) as e:
            raise FeedError(f"rclone lsjson of {self.spec} returned something unreadable ({e})") from e

    def cat(self, name: str) -> str:
        return self._run(["rclone", "cat", self.dest(name)]).stdout

    def put(self, src: Path, name: str, headers: tuple[str, ...] = (), always: bool = False) -> None:
        cmd = ["rclone", "copyto", str(src), self.dest(name)]
        for h in headers:
            cmd += ["--header-upload", h]
        if always:
            cmd.append("--ignore-times")
        self._run(cmd)

    def delete(self, name: str) -> None:
        self._run(["rclone", "deletefile", self.dest(name)], ok=(0, 4))  # 4: already gone
