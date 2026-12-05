# Audio lessons: markdown notes -> spoken script -> local TTS -> MP3.
# `just` lists the recipes.

default:
    @just --list --unsorted

# Install everything on a fresh clone: Python deps, the `podcast` command, the agent skill
setup: deps install install-skill
    @echo "ready: try 'podcast status'"

# Install Python dependencies into .venv
deps:
    uv sync

# Check the tools publishing needs (rclone uploads to Cloudflare R2)
check-tools:
    @command -v rclone >/dev/null || { echo "rclone missing: brew install rclone"; exit 1; }
    @command -v ffmpeg >/dev/null || { echo "ffmpeg missing: brew install ffmpeg"; exit 1; }
    @echo "rclone and ffmpeg found"

# Install `podcast` on your PATH (editable: code changes apply immediately)
install:
    uv tool install --editable --force --python 3.12 .

# Link the podcast-lesson skill into ~/.claude/skills
install-skill:
    uv run podcast install-skill

# Show the state of every lesson (or of the given files/folders)
status *paths:
    uv run podcast status {{paths}}

# Validate lesson frontmatter, scripts and voices
check *paths:
    uv run podcast check {{paths}}

# Write missing spoken scripts with Claude (--force to rewrite)
script *args:
    uv run podcast script {{args}}

# Render every lesson that isn't done (or the given files/folders)
render *paths:
    uv run podcast render {{paths}}

# Build site/ (feed.xml, MP3s, cover) without uploading
feed:
    uv run podcast feed

# Build the feed and upload it to the rclone remote in podcast.yaml
publish:
    uv run podcast publish

# Save a reference voice from a clip: just voice-add <name> <clip.wav>
voice-add name clip:
    uv run podcast voice add {{name}} {{clip}}

# Render the sample text with every candidate TTS model into out/<model>/
compare:
    ./scripts/run_all.sh

# Play every sample of one model from the comparison: just listen qwen3-voicedesign
listen model:
    for f in out/{{model}}/*.wav; do echo "$f"; afplay "$f"; done

# Build the Go TUI into bin/podcast-tui
tui-build:
    cd tui && go build -o ../bin/podcast-tui .

# Run the Go TUI
tui: tui-build
    ./bin/podcast-tui

# Remove rendered audio caches (keeps finished episodes)
clean:
    rm -rf build
