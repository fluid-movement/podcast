# Agent notes

## Checks

Full checks (run once per commit, from the repo root):

```
uv run pytest -q && (cd tui && go test ./... && go vet ./...)
```

- Budget: `uv run pytest` must stay at or under 60 s.
- While working, run only the tests for the code you touch, e.g. `uv run pytest tests/test_x.py -q -k name`.

## Safety

- Tests and agents never run real TTS renders, call `claude -p`, touch a real bucket or the network.
- Generated data (lessons/, episodes/, cache/, build/) is ephemeral during build-out, but agents still do not modify it; tests use fixtures.
