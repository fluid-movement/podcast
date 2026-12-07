package main

import (
	"errors"
	"os"
	"path/filepath"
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

func TestPublishAsksBeforeRemovingAndPassesRemove(t *testing.T) {
	args := filepath.Join(t.TempDir(), "args")
	t.Setenv("FAKE_PUBLISH_ARGS", args)
	t.Setenv("FAKE_DRY_REMOVED", "1")
	m := newModel(fakeRunner(t))
	m.width, m.height = 100, 20
	u, err := m.run.Unpublished()
	if err != nil || len(u.Removed) != 1 || u.Count() != 2 {
		t.Fatalf("unpublished: %+v %v", u, err)
	}
	mm, _ := m.Update(unpubMsg{u: u})
	mm, cmd := mm.(model).Update(keyP())
	m = mm.(model)
	if cmd != nil || m.publishing || !m.confirmPublish || !strings.Contains(m.flash, "REMOVE 1") || !strings.Contains(m.flash, "Gone C") {
		t.Fatalf("p with removals must ask first: publishing=%v flash=%q", m.publishing, m.flash)
	}
	// any key but y aborts
	mm, cmd = m.Update(keyE())
	if cmd != nil || mm.(model).publishing || mm.(model).confirmPublish {
		t.Fatal("a key other than y must abort the publish")
	}
	mm, _ = m.Update(keyE())
	mm, _ = mm.(model).Update(unpubMsg{u: u})
	mm, _ = mm.(model).Update(keyP())
	mm, cmd = mm.(model).Update(tea.KeyMsg{Type: tea.KeyRunes, Runes: []rune("y")})
	m = mm.(model)
	if cmd == nil || !m.publishing || !m.removing {
		t.Fatal("y must start the publish with removal")
	}
	cmd()
	if got, _ := os.ReadFile(args); strings.TrimSpace(string(got)) != "publish --json --remove" {
		t.Fatalf("the TUI must pass --remove after confirmation: %q", got)
	}
}

func TestPublishWithoutRemovalsStartsAtOnceWithoutRemove(t *testing.T) {
	args := filepath.Join(t.TempDir(), "args")
	t.Setenv("FAKE_PUBLISH_ARGS", args)
	m := newModel(fakeRunner(t))
	m.width, m.height = 100, 20
	u, _ := m.run.Unpublished()
	mm, _ := m.Update(unpubMsg{u: u})
	mm, cmd := mm.(model).Update(keyP())
	if cmd == nil || !mm.(model).publishing || mm.(model).confirmPublish || mm.(model).removing {
		t.Fatal("p without pending removals starts a plain publish")
	}
	cmd()
	if got, _ := os.ReadFile(args); strings.TrimSpace(string(got)) != "publish --json" {
		t.Fatalf("no --remove expected: %q", got)
	}
}

func TestOfflineShownInHeader(t *testing.T) {
	t.Setenv("FAKE_DRY_OFFLINE", "1")
	m := newModel(fakeRunner(t))
	m.width, m.height = 100, 20
	_, err := m.run.Unpublished()
	if err == nil || !strings.HasPrefix(err.Error(), "offline") {
		t.Fatalf("expected the CLI's offline error, got %v", err)
	}
	mm, _ := m.Update(unpubMsg{err: err})
	v := mm.(model).View()
	if !strings.Contains(v, "offline") || strings.Contains(v, "cannot reach") {
		t.Fatalf("header should say offline:\n%s", v)
	}
}

func TestChannelChangesCountAsUnpublished(t *testing.T) {
	m := newModel(fakeRunner(t))
	m.width, m.height = 120, 20
	mm, _ := m.Update(unpubMsg{u: &Unpublished{Feed: []string{"cover", "title"}}})
	if v := mm.(model).View(); !strings.Contains(v, "1 unpublished (0 new, 0 changed, 0 removed, feed: cover/title)") {
		t.Fatalf("header missing the channel change:\n%s", v)
	}
}
