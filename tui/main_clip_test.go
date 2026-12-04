package main

import (
	"strings"
	"testing"
	"unicode/utf8"

	"github.com/charmbracelet/x/ansi"
)

func TestClipKeepsEscapeSequencesIntact(t *testing.T) {
	styled := "\x1b[38;2;255;0;0m████████████\x1b[0m░░░░  lesson: 3/47"
	got := clip(styled, 10)
	if !utf8.ValidString(got) {
		t.Fatalf("invalid UTF-8: %q", got)
	}
	if w := ansi.StringWidth(got); w > 10 {
		t.Fatalf("width %d > 10: %q", w, got)
	}
	if strings.Count(got, "\x1b[") > 0 && !strings.Contains(got, "m") {
		t.Fatalf("cut inside an escape sequence: %q", got)
	}
}

func TestClipPlain(t *testing.T) {
	if got := clip("hello world", 5); ansi.StringWidth(got) != 5 || !strings.HasSuffix(got, "…") {
		t.Fatalf("got %q", got)
	}
	if got := clip("short", 10); got != "short" {
		t.Fatalf("got %q", got)
	}
}
