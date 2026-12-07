package main

import (
	"errors"
	"strings"
	"testing"

	tea "github.com/charmbracelet/bubbletea"
)

func keyP() tea.KeyMsg { return tea.KeyMsg{Type: tea.KeyRunes, Runes: []rune("p")} }
func keyE() tea.KeyMsg { return tea.KeyMsg{Type: tea.KeyRunes, Runes: []rune("e")} }

func TestPublishKeyIgnoredWhileRunning(t *testing.T) {
	m := newModel(fakeRunner(t))
	m.width, m.height = 80, 20
	mm, cmd := m.Update(keyP())
	m = mm.(model)
	if cmd == nil || !m.publishing || !strings.Contains(m.flash, "publishing") {
		t.Fatalf("first p should start a publish: %+v", m.flash)
	}
	mm, cmd = m.Update(keyP())
	m = mm.(model)
	if cmd != nil || !strings.Contains(m.flash, "already running") {
		t.Fatalf("second p must start nothing, flash=%q", m.flash)
	}
	if !strings.Contains(m.View(), "publishing ...") {
		t.Fatal("footer should show publishing ...")
	}
}

func TestPublishMultilineErrorKeepsLayout(t *testing.T) {
	m := newModel(fakeRunner(t))
	m.width, m.height = 80, 20
	m.publishing = true
	mm, _ := m.Update(publishMsg{err: errors.New("config bad\nrclone: stderr line\nmore")})
	m = mm.(model)
	if m.publishing || strings.Contains(m.flash, "\n") || !strings.HasPrefix(m.flash, "publish failed: config bad") || !m.flashE {
		t.Fatalf("flash=%q publishing=%v", m.flash, m.publishing)
	}
	mm, _ = m.Update(keyE())
	m = mm.(model)
	if m.mode != modeText || !strings.Contains(m.View(), "stderr line") {
		t.Fatalf("details not viewable: mode=%v", m.mode)
	}
}

func TestPublishZeroEpisodesWarns(t *testing.T) {
	m := newModel(fakeRunner(t))
	mm, cmd := m.Update(publishMsg{res: &PublishResult{Episodes: 0, Remote: "r"}})
	m = mm.(model)
	if !m.flashW || !strings.Contains(m.flash, "warning") || cmd == nil {
		t.Fatalf("0 episodes should warn and refresh: %q", m.flash)
	}
}

func TestUnpublishedShownInHeader(t *testing.T) {
	m := newModel(fakeRunner(t))
	m.width, m.height = 100, 20
	mm, _ := m.Update(unpubMsg{u: &Unpublished{New: []FeedEpisode{{GUID: "a"}}, Removed: []FeedEpisode{{GUID: "b"}}}})
	v := mm.(model).View()
	if !strings.Contains(v, "2 unpublished (1 new, 0 changed, 1 removed)") || !strings.Contains(v, "p publish") {
		t.Fatalf("header missing counts:\n%s", v)
	}
}
