package main

import (
	"encoding/json"
	"fmt"
	"regexp"
	"strings"
)

// Job is one entry of `podcast jobs --json`.
type Job struct {
	ID         string   `json:"id"`
	PID        int      `json:"pid"`
	State      string   `json:"state"` // running, done, failed, cancelled
	Lessons    []string `json:"lessons"`
	Lesson     string   `json:"lesson"`
	Done       int      `json:"done"`
	Total      int      `json:"total"`
	Section    string   `json:"section"`
	Started    string   `json:"started"`
	Updated    string   `json:"updated"`
	Error      string   `json:"error"`
	ETASeconds *float64 `json:"eta_seconds"`
	LogTail    []string `json:"log_tail"`
}

func (j Job) Running() bool { return j.State == "running" }

// Jobs runs `podcast jobs --json` (newest first).
func (r *Runner) Jobs() ([]Job, error) {
	out, err := r.output("jobs", "--json")
	if err != nil {
		return nil, err
	}
	var j []Job
	return j, json.Unmarshal(out, &j)
}

// Cancel runs `podcast cancel <id>`.
func (r *Runner) Cancel(id string) error {
	_, err := r.output("cancel", id)
	return err
}

var busyRe = regexp.MustCompile(`already being rendered by job (\S+)`)

// BusyJob extracts the job id from the CLI's "already being rendered" refusal.
func BusyJob(line string) (string, bool) {
	m := busyRe.FindStringSubmatch(line)
	if m == nil {
		return "", false
	}
	return m[1], true
}

// fmtETA renders seconds as "~45s" or "~6m".
func fmtETA(sec float64) string {
	if sec < 90 {
		return fmt.Sprintf("~%ds", int(sec+0.5))
	}
	return fmt.Sprintf("~%dm", int(sec/60+0.5))
}

// Badge describes a running job's progress, e.g. "rendering 23/47 ~6m".
func (j Job) Badge() string {
	s := "rendering"
	if j.Total > 0 {
		s = fmt.Sprintf("rendering %d/%d", j.Done, j.Total)
	}
	if j.ETASeconds != nil {
		s += " " + fmtETA(*j.ETASeconds)
	}
	return s
}

// lessonBadges maps a lesson slug (notes file name without extension) to its live badge.
// The lesson a job is on shows its progress; the others in the job show "queued".
func lessonBadges(jobs []Job) map[string]string {
	out := map[string]string{}
	for _, j := range jobs {
		if !j.Running() {
			continue
		}
		for _, l := range j.Lessons {
			if l == j.Lesson {
				out[l] = j.Badge()
			} else if _, ok := out[l]; !ok {
				out[l] = "queued"
			}
		}
	}
	return out
}

// runningJobFor returns the running job rendering (or queueing) the slug.
func runningJobFor(jobs []Job, slug string) (Job, bool) {
	for _, j := range jobs {
		if !j.Running() {
			continue
		}
		for _, l := range j.Lessons {
			if l == slug {
				return j, true
			}
		}
	}
	return Job{}, false
}

func jobByID(jobs []Job, id string) (Job, bool) {
	for _, j := range jobs {
		if j.ID == id {
			return j, true
		}
	}
	return Job{}, false
}

// jobLine is one row of the jobs view.
func jobLine(j Job) string {
	what := j.Lesson
	if what == "" {
		what = strings.Join(j.Lessons, ",")
	}
	s := fmt.Sprintf("%-9s %s  %s", j.State, j.ID, what)
	if j.Total > 0 {
		s += fmt.Sprintf("  %d/%d", j.Done, j.Total)
	}
	if j.Running() && j.ETASeconds != nil {
		s += " " + fmtETA(*j.ETASeconds)
	}
	return s
}
