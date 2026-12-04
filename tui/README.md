# podcast-tui

Terminal interface for the podcast pipeline. Build with `just tui-build`, run with `just tui`
(or `bin/podcast-tui` from anywhere below the folder holding `podcast.yaml`).

It never reads lesson, script or config files; it shells out to the `podcast` CLI
(`status/config/voice list --json`, `set`, `script`, `preview`, `render --progress-json`).
The command is `$PODCAST_CMD` if set, else `podcast` on PATH, else `uv run podcast`.

## Keys

Lesson list (grouped by series, state and problem count shown)

| key | action |
| --- | --- |
| `j`/`k`, arrows | move |
| `enter` | lesson detail |
| `r` | render selected lesson |
| `R` | render every lesson that is not done |
| `g` / `G` | write script / rewrite it (`--force`) |
| `v` | voices |
| `u` | refresh |
| `q` | quit |

Lesson detail (effective settings and where each comes from: `lesson` or `default`)

| key | action |
| --- | --- |
| `j`/`k` | move |
| `e`, `enter` | edit the value in the lesson frontmatter (`podcast set`) |
| `P` | edit the project default (`podcast set --project`) |
| `r`, `g`, `G` | render / script / script --force |
| `esc` | back |

In the edit prompt: `enter` saves (YAML value), `esc` cancels.

Voices: `j`/`k` move, `enter`/`p` render a sample and play it with `afplay`, `esc` back.

Render / script view: progress bar from `--progress-json` events, scrollable log
(`up`/`down`, `pgup`/`pgdn`), `x` or `ctrl+c` cancels, `esc` returns when finished.
