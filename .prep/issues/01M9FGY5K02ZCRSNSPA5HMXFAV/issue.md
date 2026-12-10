---
title: 'podcast bench: measure batch sizes on this machine'
kind: code
parent: 01M9FGWPHXDWFF8YPMR7FNM9F5
depends_on:
  - 01M9FGY3BEHMTCGFGNXZ9SDB5H
  - 01M9FGY4GV1MF6V3T7SPZ67E9E
---

## Requirement
`podcast bench <lesson>` lets the user pick `tts.max_batch` from a measurement on their machine: it synthesizes the lesson's first 24 chunks (sorted by length) at batch sizes 1, 2, 4 and 8 into cache/tmp, never into the chunk cache, and prints per setting the seconds of audio per second, synthesis versus check time, peak memory, cap hits and the mean WER. It takes the render lock and refuses while a render runs.
## Open questions
