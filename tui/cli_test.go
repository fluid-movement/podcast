package main

import (
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"
)

// fake podcast: prints progress JSON on stdout and a log line on stderr.
const fakePodcast = `#!/bin/sh
case "$1" in
status) echo '[{"notes":"lessons/s/01-a.md","script":null,"audio":null,"title":"A","series":"S","state":"needs-script","problems":["x"]}]' ;;
publish)
  if [ -n "$FAKE_PUBLISH_SLEEP" ]; then sleep $FAKE_PUBLISH_SLEEP; fi
  if [ -n "$FAKE_PUBLISH_ARGS" ]; then echo "$@" > "$FAKE_PUBLISH_ARGS"; fi
  if [ "$2" = "--dry-run" ]; then
    if [ -n "$FAKE_DRY_OFFLINE" ]; then echo '{"error": "offline: cannot reach r2:lessons"}'; exit 1; fi
    if [ -n "$FAKE_DRY_REMOVED" ]; then echo '{"published":true,"new":[],"changed":[],"removed":[{"guid":"c","title":"Gone C"}],"feed":["cover"]}'; exit 0; fi
    echo '{"published":true,"new":[{"guid":"a","title":"A"}],"changed":[{"guid":"b","title":"B","fields":["audio"]}],"removed":[],"feed":[]}'; exit 0
  fi
  if [ -n "$FAKE_PUBLISH_FAIL" ]; then echo "error: rclone is not installed" >&2; exit 1; fi
  if [ -n "$FAKE_PUBLISH_MULTI" ]; then echo '{"error": "rclone failed\\nline two\\nline three"}'; exit 1; fi
  echo '{"episodes":3,"remote":"r2:lessons","feed_url":"https://x/feed.xml","published":true}' ;;
render)
  echo '{"event":"lesson_start","lesson":"01-a","total_chunks":2}'
  echo 'chunk 1/2' >&2
  sleep 0.1
  echo '{"event":"chunk","lesson":"01-a","index":1,"total":2,"cached":false,"seconds_audio":1.0}'
  sleep ${FAKE_SLEEP:-0.1}
  echo '{"event":"chunk","lesson":"01-a","index":2,"total":2,"cached":false,"seconds_audio":1.0}'
  echo '{"event":"lesson_done","lesson":"01-a","audio":"a.mp3","minutes":0.1}' ;;
esac
`

func fakeRunner(t *testing.T) *Runner {
	dir := t.TempDir()
	if err := os.WriteFile(filepath.Join(dir, "podcast.yaml"), nil, 0o644); err != nil {
		t.Fatal(err)
	}
	script := filepath.Join(dir, "fake.sh")
	if err := os.WriteFile(script, []byte(fakePodcast), 0o755); err != nil {
		t.Fatal(err)
	}
	t.Setenv("PODCAST_CMD", script)
	r, err := NewRunner(dir)
	if err != nil {
		t.Fatal(err)
	}
	return r
}

func TestStatusAndStream(t *testing.T) {
	r := fakeRunner(t)
	ls, err := r.Status()
	if err != nil || len(ls) != 1 || ls[0].State != "needs-script" || len(ls[0].Problems) != 1 {
		t.Fatalf("status: %+v %v", ls, err)
	}
	s := r.Start("render", "x.md", "--progress-json")
	var events, logs int
	var last StreamLine
	for l := range s.Lines {
		last = l
		if l.Done {
			break
		}
		if _, ok := ParseEvent(l.Text); ok && !l.Stderr {
			events++
		} else if l.Stderr {
			logs++
		}
	}
	if events != 4 || logs != 1 || last.Err != nil {
		t.Fatalf("events=%d logs=%d err=%v", events, logs, last.Err)
	}
}

func TestPublish(t *testing.T) {
	r := fakeRunner(t)
	args := filepath.Join(t.TempDir(), "args")
	t.Setenv("FAKE_PUBLISH_ARGS", args)
	res, err := r.Publish(false)
	if err != nil || res.Episodes != 3 || res.Remote != "r2:lessons" || res.FeedURL != "https://x/feed.xml" {
		t.Fatalf("publish: %+v %v", res, err)
	}
	if got, _ := os.ReadFile(args); strings.TrimSpace(string(got)) != "publish --json" {
		t.Fatalf("publish without removals must not pass --remove: %q", got)
	}
	if _, err := r.Publish(true); err != nil {
		t.Fatal(err)
	}
	if got, _ := os.ReadFile(args); strings.TrimSpace(string(got)) != "publish --json --remove" {
		t.Fatalf("publish with confirmed removals passes --remove: %q", got)
	}
	t.Setenv("FAKE_PUBLISH_FAIL", "1")
	if _, err := r.Publish(false); err == nil || !strings.Contains(err.Error(), "rclone is not installed") {
		t.Fatalf("expected the CLI's error message, got %v", err)
	}
}

func TestCancel(t *testing.T) {
	t.Setenv("FAKE_SLEEP", "30")
	r := fakeRunner(t)
	s := r.Start("render", "x.md", "--progress-json")
	time.AfterFunc(500*time.Millisecond, s.Cancel)
	start := time.Now()
	var last StreamLine
	for l := range s.Lines {
		last = l
	}
	if last.Err == nil || !strings.Contains(last.Err.Error(), "cancel") || time.Since(start) > 10*time.Second {
		t.Fatalf("not cancelled promptly: %v after %v", last.Err, time.Since(start))
	}
}
