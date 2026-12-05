Code to extend:
- `src/podcasts/cli.py` (typer app): add `feed` and `publish` commands next to `status`/`render`. Give both a `--json` result for the TUI, like `jobs --json` and `check --json`.
- `src/podcasts/project.py`: lessons and config. `Lesson.out_path` gives `episodes/<series-slug>/<slug>.mp3`; `Lesson.series`, `.title`, `.slug`, `meta["episode"]`. Settings are validated in `check_settings` (`NUMERIC_SETTINGS`) and `check_lesson` (`LESSON_KEYS`). Put the feed build in a new module (e.g. `src/podcasts/feed.py`), not in cli.py.
- Only lessons whose MP3 exists and is up to date (see `lesson_status`) go into the feed.
- Episode description: add an optional `description` frontmatter key to `LESSON_KEYS`; when absent, use the script's section headings ("In this episode: A, B, C"), which are also the MP3 chapters.
- Duration: read it from the MP3 (ffprobe is already used for audio, see `src/podcasts/audio.py`; or mutagen if simpler). The cover can be made with ffmpeg (drawtext) or Pillow; add a dependency only if it clearly simplifies things.
- New config in `podcast.yaml`, e.g. a `publish:` block: `remote` (rclone destination like `r2:lessons`), `base_url` (public URL), `title`, `description`, `author`, `cover` (optional image path). Defaults where sensible; `podcast publish` fails with a clear message pointing at the README when `remote`/`base_url` are missing or rclone is not installed.
- RSS: build with the stdlib (xml.etree) and escape properly; include `xmlns:itunes`. Enclosure URLs are absolute from `base_url`.
- `site/` is gitignored already. Keep the pubDate state in a local file (e.g. `site/.published.json` excluded from upload, or under `build/`).
- rclone: use `rclone copy` / `sync` with `--checksum` or size-only checks so unchanged MP3s are skipped; upload MP3s and cover before feed.xml so the feed never points at a missing file. Tests run rclone (if present) against a local directory destination or stub the subprocess; no network.
- Go TUI: `tui/main.go` key handling and `tui/cli.go` (how the TUI calls the CLI). Add a publish key (check which letters are free, e.g. `p`), show the result/error in the status line, and list it in the footer hints.
- Docs: `README.md` setup section for R2 + rclone + Pocket Casts subscription; a `just publish` recipe in `justfile`.
- Checks: `uv run pytest` and `cd tui && go test ./... && go vet ./...`, plus `uv run podcast check`.

Decisions: [Phone delivery](/decisions/01M92SFFNRYVFTQR52ZEEBNAA8.md); format rules live only in the Python CLI (decision 01M90RKGMZ12N568GSZG3HS8DP); the TUI drives the pipeline via CLI JSON commands; lesson content is not versioned.
