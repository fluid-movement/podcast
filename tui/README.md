# podcast-tui

Terminal interface for the podcast pipeline. Build with `just tui-build`, run with `just tui`
(or `bin/podcast-tui` from anywhere below the folder holding `podcast.yaml`).

It never reads lesson, script or config files; it shells out to the `podcast` CLI
(`status/config/voice list/jobs --json`, `set`, `script`, `preview`, `render`, `cancel`).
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
| `a` | attach to the selected lesson's running render |
| `J` | jobs view |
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

Render view: `r` starts `podcast render` detached (own session, no pipes), so quitting the TUI or
leaving the view never stops it. The view is driven by `podcast jobs --json` (progress bar, section,
ETA, log tail), the same as attaching to any job. `x` cancels, `esc` returns to the list (the render
keeps running), `q` quits. `g`/`G` run `podcast script` in the background and report when it ends.

Jobs: the TUI polls `podcast jobs --json` about once a second, so renders survive quitting and reopening
it and include ones started in a shell or by an agent. Lessons being rendered show a badge such as
`[rendering 23/47 ~6m]` (`[queued]` for later lessons of the same job).

Jobs view (`J`): running and recent jobs. `j`/`k` move, `enter`/`a` attach (progress bar and log tail),
`x` cancel (`podcast cancel`; asks `y/n` first for jobs not started in this TUI session), `esc` back.
In an attached view `x` cancels the same way and `esc` returns. Before starting, `r` checks
`podcast jobs` and, if the lesson is already rendering, attaches to that job instead of starting.
