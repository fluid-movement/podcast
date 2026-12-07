package main

import (
	"encoding/json"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

// Shaped like `podcast jobs --json` output: at most one render, the running one or the last.
const sampleJobs = `[
 {"id":"20260101-100000","pid":4242,"lessons":["01-a","02-b"],"lesson":"01-a","done":23,"total":47,
  "section":"Intro","started":"2026-01-01T10:00:00+00:00","updated":"2026-01-01T10:01:00+00:00",
  "state":"running","lessons_done":0,"error":null,"eta_seconds":360,"log":"/x/render.log","log_tail":["l1","l2"]}
]`

func sampleModel(t *testing.T) (model, []Job) {
	var jobs []Job
	if err := json.Unmarshal([]byte(sampleJobs), &jobs); err != nil {
		t.Fatal(err)
	}
	m := newModel(&Runner{Argv: []string{"true"}})
	m.width, m.height = 100, 30
	m.lessons = []Lesson{{Notes: "lessons/s/01-a.md", Title: "A", Series: "S", State: "needs-audio"},
		{Notes: "lessons/s/02-b.md", Title: "B", Series: "S", State: "needs-audio"}}
	mm, _ := m.Update(jobsMsg{jobs: jobs})
	return mm.(model), jobs
}

func TestBadgesAndConfirm(t *testing.T) {
	m, jobs := sampleModel(t)
	v := m.listView()
	if !strings.Contains(v, "rendering 23/47 ~6m") || !strings.Contains(v, "waiting") {
		t.Fatalf("no badges:\n%s", v)
	}
	if strings.Contains(v, "J jobs") || strings.Contains(v, "queued") {
		t.Fatalf("the jobs view is gone:\n%s", v)
	}
	// a render from another process asks for confirmation before cancelling
	mm, cmd := m.requestCancel(jobs[0])
	m = mm.(model)
	if !m.confirm || cmd != nil {
		t.Fatal("expected confirmation")
	}
	// a render started by this session cancels directly
	m.own, m.confirm = jobs[0].ID, false
	if _, cmd := m.requestCancel(jobs[0]); cmd == nil || m.confirm {
		t.Fatal("own render should cancel without confirmation")
	}
}

func TestRenderPanel(t *testing.T) {
	m, _ := sampleModel(t)
	m.mode = modeJob
	v := m.View()
	for _, want := range []string{"01-a: 23/47", "[Intro]", "l2", "x cancel"} {
		if !strings.Contains(v, want) {
			t.Fatalf("panel lacks %q:\n%s", want, v)
		}
	}
}

func TestParseJobsAndRunner(t *testing.T) {
	dir := t.TempDir()
	os.WriteFile(filepath.Join(dir, "podcast.yaml"), nil, 0o644)
	script := filepath.Join(dir, "fake.sh")
	body := "#!/bin/sh\ncase \"$1\" in\njobs) cat <<'EOF'\n" + sampleJobs + "\nEOF\n;;\ncancel) echo cancelled ;;\nesac\n"
	if err := os.WriteFile(script, []byte(body), 0o755); err != nil {
		t.Fatal(err)
	}
	t.Setenv("PODCAST_CMD", script)
	r, err := NewRunner(dir)
	if err != nil {
		t.Fatal(err)
	}
	jobs, err := r.Jobs()
	if err != nil || len(jobs) != 1 || !jobs[0].Running() || jobs[0].PID != 4242 {
		t.Fatalf("jobs: %+v %v", jobs, err)
	}
	b := lessonBadges(jobs)
	if b["01-a"] != "rendering 23/47 ~6m" || b["02-b"] != "waiting" || b["03-c"] != "" {
		t.Fatalf("badges: %v", b)
	}
	if err := r.Cancel(); err != nil {
		t.Fatal(err)
	}
	jobs[0].State = "done"
	if len(lessonBadges(jobs)) != 0 {
		t.Fatal("a finished render has no badges")
	}
}
