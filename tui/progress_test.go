package main

import (
	"testing"
	"time"
)

func TestParseEvent(t *testing.T) {
	e, ok := ParseEvent(`{"event":"chunk","lesson":"a","index":2,"committed":1,"total":4,"cached":false,"seconds_audio":3.5}`)
	if !ok || e.Event != "chunk" || e.Index != 2 || e.Committed != 1 || e.Total != 4 || e.SecondsAudio != 3.5 {
		t.Fatalf("bad parse: %+v %v", e, ok)
	}
	if _, ok := ParseEvent("chunk 1/4 [Intro]"); ok {
		t.Fatal("log line parsed as event")
	}
	if _, ok := ParseEvent(`{"foo":1}`); ok {
		t.Fatal("object without event accepted")
	}
}

func TestProgressMath(t *testing.T) {
	t0 := time.Unix(1000, 0)
	var p Progress
	p.Apply(Event{Event: "lesson_start", Lesson: "a", TotalChunks: 4}, t0)
	if p.Fraction() != 0 {
		t.Fatal("fraction should start at 0")
	}
	if _, ok := p.ETA(); ok {
		t.Fatal("no ETA before work")
	}
	p.Apply(Event{Event: "chunk", Index: 1, Committed: 1, Total: 4, Cached: true}, t0.Add(time.Second))
	p.Apply(Event{Event: "chunk", Index: 2, Committed: 2, Total: 4}, t0.Add(11*time.Second)) // 10s of work
	p.Apply(Event{Event: "chunk", Index: 3, Committed: 3, Total: 4}, t0.Add(31*time.Second)) // 20s of work
	if p.Fraction() != 0.75 {
		t.Fatalf("fraction %v", p.Fraction())
	}
	eta, ok := p.ETA()
	if !ok || eta != 15*time.Second { // average 15s, one chunk left
		t.Fatalf("eta %v %v", eta, ok)
	}
	p.Apply(Event{Event: "encoding"}, t0.Add(32*time.Second))
	if p.Fraction() != 1 || p.Label() != "encoding MP3" {
		t.Fatalf("encoding state wrong: %v %q", p.Fraction(), p.Label())
	}
	p.Apply(Event{Event: "error", Message: "boom"}, t0)
	if p.Label() != "error" {
		t.Fatal("error label")
	}
}

// Done follows the committed count: a chunk finishing at a lower position never moves it back.
func TestProgressDoneIsCommittedCount(t *testing.T) {
	t0 := time.Unix(1000, 0)
	var p Progress
	p.Apply(Event{Event: "lesson_start", Lesson: "a", TotalChunks: 4}, t0)
	p.Apply(Event{Event: "chunk", Index: 3, Committed: 1, Total: 4}, t0.Add(time.Second))
	p.Apply(Event{Event: "chunk", Index: 1, Committed: 2, Total: 4}, t0.Add(2*time.Second))
	if p.Done != 2 {
		t.Fatalf("done %d", p.Done)
	}
}
