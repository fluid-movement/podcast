---
title: 'Publish rewrite: live feed as the only published state, 7-day prune grace'
kind: code
parent: 01M982A1X0HPS1XXQ6FJ1265SW
depends_on:
  - 01M982A22F1WVHSEDP530CAQKQ
  - 01M982A266H7YWNTN7SNKNSZQA
---

Publishing must keep what the podcast app sees stable under any failure, with the live feed.xml as the only published state.

Target (decisions "The live feed.xml is the only published state", "Publish prunes by prefix listing with a 7-day grace", "Publish guards"):
- Publish owns a dedicated prefix in the bucket (publish.remote). No bucket manifest (.published.json), no local feed copy, no site/ folder: objects are uploaded straight from episodes/ and the cover.
- Protocol: (0) machine-wide publish flock keyed by the resolved bucket+prefix; refuse if held. (1) refuse on check problems or duplicate ids. (2) `rclone lsjson` the prefix: non-zero exit refuses; no feed.xml and no episode objects = first publish; no feed.xml but episode objects present = refuse ("feed lost"); else fetch and parse feed.xml, unparsable refuses. (3) build items: a lesson with an MP3 gets its current MP3 (even if outdated, also when never published); a live lesson without an MP3 keeps its live item; dates from the live feed; new items get now + i seconds in series order; refuse if the newest live date is more than 1 day in the future; live items whose lesson is gone are listed and removed only with `--remove`. (4) upload missing objects `episodes/<id>-<sha10>.mp3` and the cover. (5) PUT feed.xml with Cache-Control: no-cache, adding newly superseded object keys to a namespaced `<retired key at>` element. (6) delete objects under the prefix referenced neither by the current feed nor by a retired entry younger than 7 days.
- Invariants: every enclosure in the live feed exists in the bucket; a GUID in the live feed keeps its pubDate; an object stays at least 7 days after it stopped being referenced; publish never removes a live episode without --remove; an interrupted publish leaves the previous or the new feed live, both complete, and the next publish repairs leftovers.
- `publish --dry-run --json` (online) reports new / changed (audio or feed fields incl. title, description, cover) / removed items against the live feed; offline it returns a clear error the TUI shows as "offline". `podcast feed` is removed. The TUI publish key asks for confirmation when removals are pending and passes --remove.
- The stateful Hypothesis suite is rewritten for this protocol, scoped to publish/feed: actions add, rename, delete lesson, re-render, delete episodes/, publish failing at each rclone step then retry, delete remote feed, publish with no lessons; invariants as above plus "no unpublished changes after a successful publish". Render correctness stays in example tests.

## Open questions
