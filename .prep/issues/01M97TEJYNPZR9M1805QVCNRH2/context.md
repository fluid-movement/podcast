Code:
- `src/podcasts/project.py`: `Lesson.notes_hash` (~line 115, hashes whole notes file), `_slug`, `Lesson.out_path`/`build_dir` (~120), `lesson_status` (~306, compares script frontmatter `notes_hash`), `render_hash` (~339), `check_lesson`/`LESSON_KEYS`, `find_lessons`.
- `src/podcasts/scriptgen.py`: which lesson fields go into the script prompt (title, series, episode, prompt, format/length/audience/language via config, body); line ~61 writes `notes_hash` into the script frontmatter.
- `src/podcasts/render.py` ~145: writes `rendered.hash` after the render; compute the hash once at render start and write that value.
- `src/podcasts/cli.py`: `check` command and render (~234 logs a note when the script is outdated).
- Feed GUID is `<series-slug>/<lesson-slug>` (`src/podcasts/feed.py` collect_episodes) and must not change for existing ASCII-named lessons.
- Collisions: detect across all lessons (same out_path/build_dir/GUID), report in `podcast check` (and refuse in render/feed with a clear message).
Knowledge: [Format rules live only in the Python CLI](/decisions/01M90RKGMZ12N568GSZG3HS8DP.md), [Renders outlive whoever started them](/decisions/01M9197ZKBZ7YTDWRP2KK314A0.md).
Tests: `uv run pytest` (tests/test_feed.py has a fake-project fixture; tests/fake_podcast.py fakes renders). Go TUI: `cd tui && go test ./... && go vet ./...`. Never run real TTS renders or touch a real bucket; fake MP3s with ffmpeg (`ffmpeg -f lavfi -i sine=d=2 -q:a 9 out.mp3`) and use a local folder as rclone destination. Bug-probe scripts reproducing the findings: /private/tmp/claude-501/s/656044392921/scratchpad/probe/ (helper.py, p1.py, p2.py) — reuse ideas, do not depend on them.
