"""Publish: keep the live feed.xml as the only published state.

Order: lock, checks, list the prefix, build items from the live feed, upload missing objects, PUT feed.xml,
delete what neither the feed nor a young retired entry references. Interrupted at any point, the previous or
the new feed is live and complete, and the next publish repairs what was left behind.
"""

from __future__ import annotations

import fcntl
import hashlib
import os
import tempfile
import urllib.error
import urllib.parse
import urllib.request
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import feed as feedmod
from . import page
from .feed import FEED_FILE, ITUNES, Episode, LiveFeed
from .project import Lesson, check_lesson
from .pubsettings import FeedError, Target, check_publish, resolve_target
from .remote import QUICK, Remote, lock_key

GRACE = timedelta(days=7)          # an object stays this long after the feed stopped referencing it
FUTURE_LIMIT = timedelta(days=1)   # a live date further ahead than this is a clock accident: refuse
NO_CACHE = "Cache-Control: no-cache"
CHAPTERS_HEADER = f"Content-Type: {feedmod.CHAPTERS_TYPE}"
HUB_TIMEOUT = 10  # seconds


def notify_hub(feed_url: str) -> str:
    """Tell the WebSub hub the feed changed, so subscribed apps fetch it now: "notified" or "failed: why"."""
    body = urllib.parse.urlencode({"hub.mode": "publish", "hub.url": feed_url}).encode()
    try:
        with urllib.request.urlopen(urllib.request.Request(feedmod.WEBSUB_HUB, data=body, method="POST"),
                                    timeout=HUB_TIMEOUT) as resp:
            status = resp.status
    except urllib.error.HTTPError as e:
        status = e.code
    except (OSError, ValueError) as e:
        return f"failed: {e}"
    return "notified" if 200 <= status < 300 else f"failed: hub answered HTTP {status}"


def lock_path(spec: str) -> Path:
    env = os.environ.get("PODCAST_PUBLISH_LOCK_DIR")
    directory = Path(env) if env else Path.home() / ".cache" / "podcast"
    return directory / f"publish-{hashlib.sha256(lock_key(spec).encode()).hexdigest()[:12]}.lock"


@contextmanager
def publish_lock(spec: str):
    """One publish per bucket+prefix on this machine (flock; the kernel drops it when the process dies)."""
    path = lock_path(spec)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a") as fh:
        try:
            fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise FeedError(f"publish already running for {spec} (lock {path}); wait for it to finish") from None
        yield


@dataclass
class State:
    """What publish found: the project, the live feed and the objects under the prefix."""
    base: str
    lessons: list[Lesson]
    episodes: list[Episode]
    listing: dict[str, int]
    live: LiveFeed | None
    cover_path: Path
    cover_key: str


def _check(root: Path, config: dict, lessons: list[Lesson]) -> None:
    problems = check_publish(config, root)
    for lesson in lessons:
        problems += check_lesson(lesson)
    if problems:
        raise FeedError("fix these first:\n  " + "\n  ".join(dict.fromkeys(problems)))


def _inspect(root: Path, config: dict, target: Target, remote: Remote, scratch: Path,
             quick: bool = False) -> State:
    """Steps 1 and 2: check the project, then read the prefix. Raises when anything is doubtful."""
    base = target.base
    lessons = feedmod.load_lessons(root)  # a FormatError names duplicate or missing ids
    _check(root, config, lessons)
    listing = remote.list(QUICK if quick else None)
    has_feed = FEED_FILE in listing
    if not has_feed and any(k.startswith("episodes/") for k in listing):
        raise FeedError(f"feed lost: {remote.dest(FEED_FILE)} is missing but episode objects are under "
                        f"{remote.spec}; publishing would date every episode anew. Restore feed.xml, or delete "
                        "everything under the prefix to start over")
    live = feedmod.parse_live(remote.cat(FEED_FILE), remote.dest(FEED_FILE), base) if has_feed else None
    cover_path, cover_key = feedmod.prepare_cover(root, config, scratch)
    episodes = feedmod.collect_episodes(root, probe=False, lessons=lessons)
    return State(base, lessons, episodes, listing, live, cover_path, cover_key)


def _expected_number(ep: Episode) -> str | None:
    return str(ep.number) if ep.number is not None else None


def diff(state: State, config: dict) -> dict:
    """Live feed against the project: new, changed (with what changed), removed items and channel changes."""
    live_items = state.live.items if state.live else {}
    ids = {lesson.key for lesson in state.lessons}
    new, changed = [], []
    for ep in sorted(state.episodes, key=lambda e: e.guid):
        old = live_items.get(ep.guid)
        if old is None:
            new.append({"guid": ep.guid, "title": ep.title})
            continue
        fields = []
        if old.key != ep.key:
            fields.append("audio")
        if feedmod.clean(ep.title) != old.text("title"):
            fields.append("title")
        if feedmod.clean(ep.description) != old.text("description"):
            fields.append("description")
        if _expected_number(ep) != old.text(f"{{{ITUNES}}}episode"):
            fields.append("episode")
        if fields:
            changed.append({"guid": ep.guid, "title": ep.title, "fields": fields})
    removed = [{"guid": g, "title": item.text("title") or g}
               for g, item in sorted(live_items.items()) if g not in ids]
    channel = []
    if state.live is not None:
        if state.live.cover_key != state.cover_key:
            channel.append("cover")
        ch = state.live.channel
        for name, tag in (("title", "title"), ("description", "description"),
                          ("author", f"{{{ITUNES}}}author"), ("language", "language")):
            if ch.findtext(tag) != feedmod.channel_fields(config)[name]:
                channel.append(name)
        if page.INDEX_FILE not in state.listing:  # an existing page is not diffed: it is rewritten each publish
            channel.append(page.INDEX_FILE)
    return {"published": state.live is not None, "new": new, "changed": changed, "removed": removed,
            "feed": channel}


def dry_run(root: Path, config: dict) -> dict:
    """What a publish would change against the live feed. Needs the bucket: offline is an error."""
    target = resolve_target(config, root)
    with tempfile.TemporaryDirectory(prefix="podcast-dry-") as scratch:
        state = _inspect(root, config, target, Remote(target), Path(scratch), quick=True)
        return diff(state, config)


def _removal_message(removed: list[dict]) -> str:
    lines = [f"{r['guid']} ({r['title']})" for r in removed]
    return ("these live episodes have no lesson any more and would be removed from the feed:\n  "
            + "\n  ".join(lines) + "\nrun with --remove to remove them, or restore their lessons")


def _duration(ep: Episode, live_text: str | None, reuse: bool) -> str:
    if reuse and live_text:
        return live_text
    try:
        return feedmod.duration_text(feedmod.probe_duration(ep.audio))
    except FeedError as e:
        raise FeedError(f"lesson {ep.lesson.notes.name}: {e}") from e


def publish(root: Path, config: dict, now: datetime | None = None, remove: bool = False) -> dict:
    now = (now or datetime.now(timezone.utc)).replace(microsecond=0)
    target = resolve_target(config, root)
    spec, remote = target.spec, Remote(target)
    with publish_lock(spec), tempfile.TemporaryDirectory(prefix="podcast-publish-") as scratch_dir:
        scratch = Path(scratch_dir)
        state = _inspect(root, config, target, remote, scratch)
        changes = diff(state, config)
        live_items = state.live.items if state.live else {}
        if changes["removed"] and not remove:
            raise FeedError(_removal_message(changes["removed"]))
        for ep in state.episodes:  # chapters come from the MP3 itself, so they cannot drift from it
            try:
                chapters = feedmod.read_chapters(ep.audio)
            except FeedError as e:
                raise FeedError(f"lesson {ep.lesson.notes.name}: {e}") from e
            ep.chapters = feedmod.chapters_json(chapters) if chapters else None
        newest = max((i.date for i in live_items.values()), default=None)
        if newest is not None and newest > now + FUTURE_LIMIT:
            raise FeedError(f"the newest episode in the live feed is dated {newest.isoformat()}, more than a day "
                            "ahead of this machine's clock; fix the clock or the feed before publishing")

        # (3) items: dates of live episodes come from the live feed, new ones are now + i seconds in series order
        fresh = sorted((e for e in state.episodes if e.guid not in live_items),
                       key=lambda e: (e.lesson.series, e.number or 0, e.guid))
        new_dates = {e.guid: now + timedelta(seconds=i) for i, e in enumerate(fresh)}
        ids = {lesson.key for lesson in state.lessons}
        items = []
        for ep in state.episodes:
            old = live_items.get(ep.guid)
            same_audio = old is not None and old.key == ep.key
            duration = _duration(ep, old.text(f"{{{ITUNES}}}duration") if old else None, same_audio)
            items.append((old.date if old else new_dates[ep.guid],
                          feedmod.item_element(ep, old.date if old else new_dates[ep.guid], state.base, duration)))
        have = {ep.guid for ep in state.episodes}
        items += [(item.date, item.element) for guid, item in live_items.items()
                  if guid not in have and guid in ids]  # a live lesson without an MP3 keeps its live item

        # objects: what the new feed references, what it stops referencing, what stays for the grace period
        feed_keys = {ep.key for ep in state.episodes} | {ep.chapters_key for ep in state.episodes
                                                         if ep.chapters_key} | {state.cover_key}
        for _, element in items:
            enc = element.find("enclosure")
            chap = element.find(f"{{{feedmod.PODCAST_NS}}}chapters")
            for node, attr in ((enc, "url"), (chap, "url")):
                key = feedmod.key_of_url(node.get(attr) if node is not None else None, state.base)
                if key:
                    feed_keys.add(key)
        old_keys = state.live.keys() if state.live else set()
        retired = {k: at for k, at in (state.live.retired if state.live else {}).items()
                   if k not in feed_keys and now - at < GRACE}
        for key in old_keys - feed_keys:
            retired.setdefault(key, now)
        xml = feedmod.build_xml(config, state.base, items, state.cover_key, retired)

        # (4) upload what is missing; the first publish puts an empty feed live first, so an interruption
        # leaves a feed behind instead of audio without one ("feed lost")
        uploads = [(ep.key, ep.audio, ep.size) for ep in state.episodes]
        cover = (state.cover_key, state.cover_path, state.cover_path.stat().st_size)
        chapter_files = []
        for ep in state.episodes:
            if ep.chapters:
                src = scratch / "chapters" / Path(ep.chapters_key).name
                src.parent.mkdir(exist_ok=True)
                src.write_bytes(ep.chapters)
                chapter_files.append((ep.chapters_key, src, len(ep.chapters)))
        missing = [(k, src) for k, src, size in uploads + chapter_files + [cover] if state.listing.get(k) != size]
        if state.live is None and missing:
            if state.listing.get(cover[0]) != cover[2]:
                remote.put(state.cover_path, state.cover_key)  # the empty feed already names the cover
                missing.remove((cover[0], cover[1]))
            empty = scratch / "empty" / FEED_FILE
            empty.parent.mkdir()
            empty.write_bytes(feedmod.build_xml(config, state.base, [], state.cover_key, {}))
            remote.put(empty, FEED_FILE, (NO_CACHE,), always=True)
        chapter_keys = {k for k, _, _ in chapter_files}
        for key, src in missing:
            remote.put(src, key, (CHAPTERS_HEADER,) if key in chapter_keys else ())

        # (5) the feed
        out = scratch / "feed" / FEED_FILE
        out.parent.mkdir()
        out.write_bytes(xml)
        remote.put(out, FEED_FILE, (NO_CACHE,), always=True)
        index = scratch / "page" / page.INDEX_FILE  # the landing page, rendered from the feed just written
        index.parent.mkdir()
        index.write_bytes(page.render(xml))
        remote.put(index, page.INDEX_FILE, (NO_CACHE, "Content-Type: text/html; charset=utf-8"), always=True)

        # the hub tells subscribed apps to fetch the feed now; a local folder (tests) has no public feed to fetch
        feed_url = f"{state.base}/{FEED_FILE}"
        hub = notify_hub(feed_url) if target.endpoint else "skipped"

        # (6) delete what neither the feed nor a young retired entry references
        keep = feed_keys | set(retired) | {FEED_FILE, page.INDEX_FILE}
        doomed = sorted(k for k in state.listing if k not in keep)
        for key in doomed:
            remote.delete(key)

    return {"remote": spec, "published": True, "feed_url": feed_url, "hub": hub,
            "episodes": len(items), "new_episodes": len(new_dates),
            "updated_episodes": sum(1 for c in changes["changed"] if "audio" in c["fields"]),
            "removed_episodes": len(changes["removed"]), "retired": sorted(retired), "pruned": doomed}
