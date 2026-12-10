package main

import (
	"encoding/json"
	"fmt"
)

// Job is the render `podcast jobs --json` reports: the running one, else the last one.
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

// Cancel runs `podcast cancel`: it stops the one render of this machine, whoever started it.
func (r *Runner) Cancel() error {
	_, err := r.output("cancel")
	return err
}

// runningJob is the render holding the machine's render lock, if any (`podcast jobs` lists at most one).
func runningJob(jobs []Job) (Job, bool) {
	for _, j := range jobs {
		if j.Running() {
			return j, true
		}
	}
	return Job{}, false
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

// lessonBadges maps a lesson id (frontmatter id, as in `podcast jobs`) to its live badge.
// The lesson being rendered shows its progress; the others in the same render show "waiting".
func lessonBadges(jobs []Job) map[string]string {
	out := map[string]string{}
	if j, ok := runningJob(jobs); ok {
		for _, l := range j.Lessons {
			if l == j.Lesson {
				out[l] = j.Badge()
			} else {
				out[l] = "waiting"
			}
		}
	}
	return out
}
