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
 {"id":"20260101-100000","pid":4242,"lessons":["s-01-a","s-02-b"],"lesson":"s-01-a","done":23,"total":47,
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
	m.lessons = []Lesson{{ID: "s-01-a", Notes: "lessons/s/01-a.md", Title: "A", Series: "S", State: "needs-audio"},
		{ID: "s-02-b", Notes: "lessons/s/02-b.md", Title: "B", Series: "S", State: "needs-audio"}}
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
	for _, want := range []string{"s-01-a: 23/47", "[Intro]", "l2", "x cancel"} {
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
	if b["s-01-a"] != "rendering 23/47 ~6m" || b["s-02-b"] != "waiting" || b["s-03-c"] != "" {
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

// Two lessons with the same file name in different series are told apart by their id.
func TestBadgesTellSameFileNamesApart(t *testing.T) {
	m := newModel(&Runner{Argv: []string{"true"}})
	m.width, m.height = 100, 30
	m.lessons = []Lesson{{ID: "s-01-a", Notes: "lessons/s/01-a.md", Title: "FirstSeries", Series: "S", State: "needs-audio"},
		{ID: "t-01-a", Notes: "lessons/t/01-a.md", Title: "SecondSeries", Series: "T", State: "needs-audio"}}
	jobs := []Job{{State: "running", Lessons: []string{"s-01-a", "t-01-a"}, Lesson: "t-01-a", Done: 2, Total: 9}}
	b := lessonBadges(jobs)
	if b["t-01-a"] != "rendering 2/9" || b["s-01-a"] != "waiting" {
		t.Fatalf("badges: %v", b)
	}
	mm, _ := m.Update(jobsMsg{jobs: jobs})
	lines := strings.Split(mm.(model).listView(), "\n")
	for _, l := range lines {
		if strings.Contains(l, "FirstSeries") && !strings.Contains(l, "[waiting]") {
			t.Fatalf("first lesson should wait: %q", l)
		}
		if strings.Contains(l, "SecondSeries") && !strings.Contains(l, "[rendering 2/9]") {
			t.Fatalf("second lesson should render: %q", l)
		}
	}
}

// A render started while another runs is not refused: it starts, shows as waiting, and is followed once it runs.
func TestRenderStartsWhileAnotherRunsAndWaits(t *testing.T) {
	dir := t.TempDir()
	os.WriteFile(filepath.Join(dir, "podcast.yaml"), nil, 0o644)
	script := filepath.Join(dir, "fake.sh")
	body := "#!/bin/sh\ncase \"$1\" in\njobs) cat <<'EOF'\n" + sampleJobs + "\nEOF\n;;\nrender) echo started > " +
		filepath.Join(dir, "started") + " ;;\nesac\n"
	if err := os.WriteFile(script, []byte(body), 0o755); err != nil {
		t.Fatal(err)
	}
	t.Setenv("PODCAST_CMD", script)
	r, err := NewRunner(dir)
	if err != nil {
		t.Fatal(err)
	}
	m, _ := sampleModel(t)
	m.run = r
	msg := m.startRender("Render B", "lessons/s/02-b.md")()
	sm, ok := msg.(startedMsg)
	if !ok || sm.err != nil || sm.known != "20260101-100000" {
		t.Fatalf("a running render must not stop a new one from starting: %#v", msg)
	}
	sm.d.Wait()
	if _, err := os.Stat(filepath.Join(dir, "started")); err != nil {
		t.Fatal("the render was not started")
	}
	mm, _ := m.Update(sm)
	m = mm.(model)
	if m.mode != modeJob || m.pend == nil {
		t.Fatal("the TUI should show the new render")
	}
	// the CLI reports the new render as waiting behind the running one
	waiting := []Job{{ID: "20260101-100000", State: "running", Lessons: []string{"s-01-a"}, Lesson: "s-01-a", Done: 1, Total: 5},
		{ID: "queued-1-2", PID: 7, State: "waiting", Lessons: []string{"s-02-b"}}}
	mm, _ = m.Update(jobsMsg{jobs: waiting})
	m = mm.(model)
	if b := lessonBadges(waiting); b["s-02-b"] != "waiting" || b["s-01-a"] != "rendering 1/5" {
		t.Fatalf("badges: %v", b)
	}
	if v := m.View(); !strings.Contains(v, "waiting: s-02-b") || m.own != "" {
		t.Fatalf("panel should list the waiting lesson:\n%s", v)
	}
	// when it begins, it is followed
	running := []Job{{ID: "20260101-110000", State: "running", Lessons: []string{"s-02-b"}, Lesson: "s-02-b"}}
	mm, _ = m.Update(jobsMsg{jobs: running})
	if m = mm.(model); m.own != "20260101-110000" || m.pend != nil {
		t.Fatalf("not following the new render: own=%q", m.own)
	}
}
