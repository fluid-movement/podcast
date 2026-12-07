package main

import (
	"errors"
	"strings"
	"testing"
	"time"

	tea "github.com/charmbracelet/bubbletea"
	"github.com/charmbracelet/lipgloss"
)

func TestUnpublishedTimeoutIsAnError(t *testing.T) {
	t.Setenv("FAKE_PUBLISH_SLEEP", "30")
	r := fakeRunner(t)
	r.UnpublishedTimeout = 300 * time.Millisecond
	if _, err := r.Unpublished(); err == nil || !strings.Contains(err.Error(), "timed out") {
		t.Fatalf("expected a timeout error, got %v", err)
	}
	m := newModel(r)
	mm, _ := m.Update(unpubMsg{err: errors.New("timed out")})
	if !strings.Contains(mm.(model).View(), "unpublished changes unknown") {
		t.Fatal("header should say the unpublished changes are unknown")
	}
}

func TestLongFlashIsClippedAndKeepsHint(t *testing.T) {
	m := newModel(fakeRunner(t))
	m.width, m.height = 60, 20
	m.sayLong("publish failed: ", strings.Repeat("x", 150)+"\nsecond line", true)
	line := m.flashLine()
	if w := lipgloss.Width(line); w > 60 || !strings.HasSuffix(line, "(e: details)") {
		t.Fatalf("flash width %d: %q", w, line)
	}
	if strings.Count(m.View(), "\n") != strings.Count(m.listView(), "\n")+1 {
		t.Fatalf("status must take exactly one line:\n%s", m.View())
	}
	// a single-line error and a plain flash are clipped too
	m.sayLong("publish failed: ", strings.Repeat("z", 150), true)
	if lipgloss.Width(m.flashLine()) > 60 || strings.Contains(m.flashLine(), "e: details") && !m.flashMore {
		t.Fatalf("single-line error not clipped: %q", m.flashLine())
	}
	m.say(strings.Repeat("y", 150), false)
	if lipgloss.Width(m.flashLine()) > 60 {
		t.Fatal("plain flash not clipped")
	}
}

func TestErrorDetailsSurviveFlashClearing(t *testing.T) {
	m := newModel(fakeRunner(t))
	m.width, m.height = 80, 20
	mm, _ := m.Update(publishMsg{err: errors.New("bad\nmore detail")})
	mm, _ = mm.(model).Update(tea.KeyMsg{Type: tea.KeyRunes, Runes: []rune("j")})
	m = mm.(model)
	if m.flash != "" || !strings.Contains(m.View(), "e error details") {
		t.Fatalf("hint missing after flash cleared:\n%s", m.View())
	}
	mm, _ = m.Update(keyE())
	if mm.(model).mode != modeText {
		t.Fatal("e should still open the details")
	}
	mm, _ = m.Update(keyP())
	if mm.(model).detail != "" {
		t.Fatal("a new publish clears the old error")
	}
}
