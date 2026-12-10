package main

import (
	"encoding/json"
	"fmt"
	"time"
)

// Event is one `render --progress-json` line.
type Event struct {
	Event        string  `json:"event"`
	Lesson       string  `json:"lesson"`
	Total        int     `json:"total"`
	TotalChunks  int     `json:"total_chunks"`
	Index        int     `json:"index"`
	Committed    int     `json:"committed"` // chunks of the lesson in the cache; progress, unlike Index
	Cached       bool    `json:"cached"`
	SecondsAudio float64 `json:"seconds_audio"`
	Attempt      int     `json:"attempt"`
	WER          float64 `json:"wer"`
	Audio        string  `json:"audio"`
	Minutes      float64 `json:"minutes"`
	Message      string  `json:"message"`
}

// ParseEvent decodes a progress line; ok is false for non-JSON lines.
func ParseEvent(line string) (Event, bool) {
	var e Event
	if err := json.Unmarshal([]byte(line), &e); err != nil || e.Event == "" {
		return e, false
	}
	return e, true
}

// Progress tracks the lesson currently rendering.
type Progress struct {
	Lesson   string
	Total    int
	Done     int
	Encoding bool
	Finished bool
	Err      string
	Retries  int

	computed  int       // chunks actually synthesized (not cached)
	firstWork time.Time // when the first synthesized chunk began (the previous event)
	lastEnd   time.Time
}

// Apply updates the state with an event received at now.
func (p *Progress) Apply(e Event, now time.Time) {
	switch e.Event {
	case "lesson_start":
		*p = Progress{Lesson: e.Lesson, Total: e.TotalChunks, lastEnd: now}
	case "chunk":
		if e.Total > 0 {
			p.Total = e.Total
		}
		if e.Committed > p.Done {
			p.Done = e.Committed
		}
		if !e.Cached {
			if p.computed == 0 {
				p.firstWork = p.lastEnd
			}
			p.computed++
		}
		p.lastEnd = now
	case "retry":
		p.Retries++
	case "encoding":
		p.Encoding = true
	case "lesson_done":
		p.Finished = true
	case "error":
		p.Err = e.Message
	}
}

// Fraction is chunks done / total; encoding counts as complete.
func (p *Progress) Fraction() float64 {
	if p.Finished || p.Encoding {
		return 1
	}
	if p.Total == 0 {
		return 0
	}
	return float64(p.Done) / float64(p.Total)
}

// ETA estimates the time left from the average seconds per synthesized chunk.
// ok is false until one chunk has been synthesized.
func (p *Progress) ETA() (time.Duration, bool) {
	if p.computed == 0 || p.Finished || p.Encoding {
		return 0, false
	}
	avg := p.lastEnd.Sub(p.firstWork) / time.Duration(p.computed)
	return avg * time.Duration(p.Total-p.Done), true
}

// Label is a short human description.
func (p *Progress) Label() string {
	switch {
	case p.Err != "":
		return "error"
	case p.Finished:
		return "done"
	case p.Encoding:
		return "encoding MP3"
	case p.Total == 0:
		return "starting"
	}
	s := fmt.Sprintf("chunk %d/%d", p.Done, p.Total)
	if eta, ok := p.ETA(); ok {
		s += fmt.Sprintf(", ~%s left", eta.Round(time.Second))
	}
	return s
}
