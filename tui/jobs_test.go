package main

import (
	"encoding/json"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

func TestModelBadgeAndConfirm(t *testing.T) {
	var jobs []Job
	if err := json.Unmarshal([]byte(sampleJobs), &jobs); err != nil {
		t.Fatal(err)
	}
	m := newModel(&Runner{Argv: []string{"true"}})
	m.width, m.height = 100, 30
	m.lessons = []Lesson{{Notes: "lessons/s/01-a.md", Title: "A", Series: "S", State: "needs-audio"}}
	mm, _ := m.Update(jobsMsg{jobs: jobs})
	m = mm.(model)
	if v := m.listView(); !strings.Contains(v, "rendering 23/47 ~6m") {
		t.Fatalf("no badge:\n%s", v)
	}
	// a job from another process asks for confirmation before cancelling
	mm, cmd := m.requestCancel(jobs[0])
	m = mm.(model)
	if m.confirm != jobs[0].ID || cmd != nil {
		t.Fatalf("expected confirmation, got %q", m.confirm)
	}
	// a job started by this session cancels directly
	m.ownJobs[jobs[0].ID] = true
	m.confirm = ""
	if _, cmd := m.requestCancel(jobs[0]); cmd == nil || m.confirm != "" {
		t.Fatal("own job should cancel without confirmation")
	}
}

// Shaped like `podcast jobs --json` output.
const sampleJobs = `[
 {"id":"20260101-100000-abcd","pid":4242,"lessons":["01-a","02-b"],"lesson":"01-a","done":23,"total":47,
  "section":"Intro","started":"2026-01-01T10:00:00+00:00","updated":"2026-01-01T10:01:00+00:00",
  "state":"running","lessons_done":0,"error":null,"eta_seconds":360,"log":"/x/a.log","log_tail":["l1","l2"]},
 {"id":"20260101-090000-ef01","pid":1,"lessons":["03-c"],"lesson":"03-c","done":5,"total":5,"section":"encoding",
  "started":"s","updated":"u","state":"done","lessons_done":1,"error":null,"eta_seconds":null,"log":"/x/b.log","log_tail":[]}
]`

func TestParseJobsAndBadges(t *testing.T) {
	dir := t.TempDir()
	os.WriteFile(filepath.Join(dir, "podcast.yaml"), nil, 0o644)
	script := filepath.Join(dir, "fake.sh")
	body := "#!/bin/sh\ncase \"$1\" in\njobs) cat <<'EOF'\n" + sampleJobs + "\nEOF\n;;\ncancel) echo \"$2: cancelled\" ;;\nesac\n"
	if err := os.WriteFile(script, []byte(body), 0o755); err != nil {
		t.Fatal(err)
	}
	t.Setenv("PODCAST_CMD", script)
	r, err := NewRunner(dir)
	if err != nil {
		t.Fatal(err)
	}
	jobs, err := r.Jobs()
	if err != nil || len(jobs) != 2 {
		t.Fatalf("jobs: %+v %v", jobs, err)
	}
	if !jobs[0].Running() || jobs[0].PID != 4242 || jobs[1].ETASeconds != nil {
		t.Fatalf("bad parse: %+v", jobs)
	}
	b := lessonBadges(jobs)
	if b["01-a"] != "rendering 23/47 ~6m" || b["02-b"] != "queued" || b["03-c"] != "" {
		t.Fatalf("badges: %v", b)
	}
	if j, ok := runningJobFor(jobs, "02-b"); !ok || j.ID != jobs[0].ID {
		t.Fatalf("runningJobFor: %v %v", j, ok)
	}
	if err := r.Cancel("x"); err != nil {
		t.Fatal(err)
	}
}

func TestBusyJob(t *testing.T) {
	id, ok := BusyJob("error: 01-a is already being rendered by job 20260101-100000-abcd")
	if !ok || id != "20260101-100000-abcd" {
		t.Fatalf("%q %v", id, ok)
	}
	if _, ok := BusyJob("something else"); ok {
		t.Fatal("false positive")
	}
}
