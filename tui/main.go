// podcast-tui: a terminal interface for the podcast pipeline. It never reads lesson
// files itself; everything goes through the `podcast` CLI's machine interface.
package main

import (
	"fmt"
	"os"
	"os/exec"
	"sort"
	"strings"
	"time"

	"github.com/charmbracelet/bubbles/progress"
	"github.com/charmbracelet/bubbles/textinput"
	"github.com/charmbracelet/bubbles/viewport"
	tea "github.com/charmbracelet/bubbletea"
	"github.com/charmbracelet/lipgloss"
)

type mode int

const (
	modeList mode = iota
	modeDetail
	modeVoices
	modeJob
)

var (
	titleSt  = lipgloss.NewStyle().Bold(true).Foreground(lipgloss.Color("212"))
	seriesSt = lipgloss.NewStyle().Bold(true).Foreground(lipgloss.Color("75"))
	selSt    = lipgloss.NewStyle().Bold(true).Foreground(lipgloss.Color("230")).Background(lipgloss.Color("57"))
	dimSt    = lipgloss.NewStyle().Foreground(lipgloss.Color("244"))
	errSt    = lipgloss.NewStyle().Foreground(lipgloss.Color("203"))
	okSt     = lipgloss.NewStyle().Foreground(lipgloss.Color("78"))
	warnSt   = lipgloss.NewStyle().Foreground(lipgloss.Color("214"))
)

// Messages from background commands.
type (
	statusMsg struct {
		lessons []Lesson
		err     error
	}
	configMsg struct {
		cfg *Config
		err error
	}
	voicesMsg struct {
		voices []Voice
		err    error
	}
	setMsg     struct{ err error }
	previewMsg struct {
		voice string
		err   error
	}
	streamMsg struct {
		s    *Stream
		line StreamLine
	}
)

type model struct {
	run    *Runner
	mode   mode
	width  int
	height int
	flash  string // one-line status message
	flashE bool

	lessons []Lesson
	cursor  int // index into lessons

	cfg      *Config
	keys     []string
	dCursor  int
	editing  bool
	project  bool // the edit targets podcast.yaml
	input    textinput.Model
	detailOf string

	voices  []Voice
	vCursor int

	job      *Stream
	jobTitle string
	isRender bool
	running  bool
	prog     Progress
	bar      progress.Model
	logs     []string
	vp       viewport.Model
	jobErr   string
}

func newModel(run *Runner) model {
	in := textinput.New()
	in.CharLimit = 500
	in.Prompt = "> "
	return model{
		run: run, input: in,
		bar: progress.New(progress.WithDefaultGradient(), progress.WithWidth(40)),
		vp:  viewport.New(80, 10),
	}
}

func (m model) Init() tea.Cmd { return m.loadStatus() }

// --- commands (each shells out to the podcast CLI) ---

func (m model) loadStatus() tea.Cmd {
	return func() tea.Msg { l, err := m.run.Status(); return statusMsg{l, err} }
}

func (m model) loadConfig(file string) tea.Cmd {
	return func() tea.Msg { c, err := m.run.Config(file); return configMsg{c, err} }
}

func (m model) loadVoices() tea.Cmd {
	return func() tea.Msg { v, err := m.run.Voices(); return voicesMsg{v, err} }
}

func (m model) doSet(file, assignment string, project bool) tea.Cmd {
	return func() tea.Msg { return setMsg{m.run.Set(file, assignment, project)} }
}

func (m model) doPreview(voice string) tea.Cmd {
	return func() tea.Msg {
		path, err := m.run.Preview(voice, "")
		if err == nil {
			err = exec.Command("afplay", path).Run()
		}
		return previewMsg{voice, err}
	}
}

func waitLine(s *Stream) tea.Cmd {
	return func() tea.Msg {
		l, ok := <-s.Lines
		if !ok {
			l = StreamLine{Done: true}
		}
		return streamMsg{s, l}
	}
}

func (m *model) startJob(title string, render bool, args ...string) tea.Cmd {
	m.mode = modeJob
	m.jobTitle, m.isRender, m.running = title, render, true
	m.prog, m.logs, m.jobErr = Progress{}, nil, ""
	m.vp.SetContent("")
	m.job = m.run.Start(args...)
	return waitLine(m.job)
}

func (m *model) say(s string, isErr bool) { m.flash, m.flashE = s, isErr }

// --- update ---

func (m model) Update(msg tea.Msg) (tea.Model, tea.Cmd) {
	switch msg := msg.(type) {
	case tea.WindowSizeMsg:
		m.width, m.height = msg.Width, msg.Height
		m.vp.Width, m.vp.Height = max(msg.Width-2, 20), max(msg.Height-9, 3)
		m.bar.Width = max(min(msg.Width-30, 60), 10)
	case statusMsg:
		if msg.err != nil {
			m.say("status failed: "+msg.err.Error(), true)
		} else {
			m.lessons = msg.lessons
			m.cursor = min(m.cursor, max(len(m.lessons)-1, 0))
		}
	case configMsg:
		if msg.err != nil {
			m.say("config failed: "+msg.err.Error(), true)
			break
		}
		m.cfg = msg.cfg
		m.keys = m.keys[:0]
		for k := range msg.cfg.Settings {
			m.keys = append(m.keys, k)
		}
		sort.Strings(m.keys)
		m.dCursor = min(m.dCursor, max(len(m.keys)-1, 0))
	case voicesMsg:
		if msg.err != nil {
			m.say("voice list failed: "+msg.err.Error(), true)
		} else {
			m.voices = msg.voices
		}
	case setMsg:
		if msg.err != nil {
			m.say("set failed: "+msg.err.Error(), true)
		} else {
			m.say("saved", false)
		}
		// refresh either way: the CLI may have applied the change before check failed
		return m, tea.Batch(m.loadConfig(m.detailOf), m.loadStatus())
	case previewMsg:
		if msg.err != nil {
			m.say("preview failed: "+msg.err.Error(), true)
		} else {
			m.say("played "+msg.voice, false)
		}
	case streamMsg:
		if msg.s != m.job {
			break
		}
		return m.onStream(msg.line)
	case tea.KeyMsg:
		return m.onKey(msg)
	}
	return m, nil
}

func (m model) onStream(l StreamLine) (tea.Model, tea.Cmd) {
	if l.Done {
		m.running = false
		if l.Err != nil {
			m.jobErr = l.Err.Error()
		}
		m.addLog(dimSt.Render("-- finished --"))
		return m, m.loadStatus()
	}
	if m.isRender && !l.Stderr {
		if e, ok := ParseEvent(l.Text); ok {
			m.prog.Apply(e, time.Now())
			switch e.Event {
			case "lesson_start":
				m.addLog(fmt.Sprintf("== %s: %d chunks", e.Lesson, e.TotalChunks))
			case "retry":
				m.addLog(warnSt.Render(fmt.Sprintf("retry chunk %d (attempt %d, WER %.2f)", e.Index, e.Attempt, e.WER)))
			case "lesson_done":
				m.addLog(okSt.Render(fmt.Sprintf("done: %s (%.1f min)", e.Audio, e.Minutes)))
			case "error":
				m.addLog(errSt.Render("error: " + e.Message))
			}
			return m, waitLine(m.job)
		}
	}
	m.addLog(l.Text)
	return m, waitLine(m.job)
}

func (m *model) addLog(s string) {
	m.logs = append(m.logs, s)
	if len(m.logs) > 2000 {
		m.logs = m.logs[len(m.logs)-2000:]
	}
	stick := m.vp.AtBottom()
	m.vp.SetContent(strings.Join(m.logs, "\n"))
	if stick {
		m.vp.GotoBottom()
	}
}

func (m model) selected() (Lesson, bool) {
	if m.cursor < 0 || m.cursor >= len(m.lessons) {
		return Lesson{}, false
	}
	return m.lessons[m.cursor], true
}

func (m model) onKey(k tea.KeyMsg) (tea.Model, tea.Cmd) {
	s := k.String()
	if s == "ctrl+c" {
		if m.job != nil && m.running {
			m.job.Cancel()
			return m, nil
		}
		return m, tea.Quit
	}
	if m.editing {
		switch s {
		case "enter":
			m.editing = false
			assignment := m.keys[m.dCursor] + "=" + m.input.Value()
			return m, m.doSet(m.detailOf, assignment, m.project)
		case "esc":
			m.editing = false
			return m, nil
		}
		var cmd tea.Cmd
		m.input, cmd = m.input.Update(k)
		return m, cmd
	}
	m.flash = ""
	switch m.mode {
	case modeList:
		return m.listKey(s)
	case modeDetail:
		return m.detailKey(s)
	case modeVoices:
		return m.voicesKey(s)
	default:
		return m.jobKey(s, k)
	}
}

func (m model) listKey(s string) (tea.Model, tea.Cmd) {
	l, ok := m.selected()
	switch s {
	case "q":
		return m, tea.Quit
	case "up", "k":
		m.cursor = max(m.cursor-1, 0)
	case "down", "j":
		m.cursor = min(m.cursor+1, max(len(m.lessons)-1, 0))
	case "u":
		return m, m.loadStatus()
	case "v":
		m.mode = modeVoices
		return m, m.loadVoices()
	case "enter":
		if ok {
			m.mode, m.detailOf, m.cfg, m.dCursor = modeDetail, l.Notes, nil, 0
			return m, m.loadConfig(l.Notes)
		}
	case "r":
		if ok {
			return m, m.startJob("render "+l.Notes, true, "render", l.Notes, "--progress-json")
		}
	case "R":
		return m, m.startJob("render all pending lessons", true, "render", "--progress-json")
	case "g", "G":
		if ok {
			args := []string{"script", l.Notes}
			if s == "G" {
				args = append(args, "--force")
			}
			return m, m.startJob(strings.Join(args, " "), false, args...)
		}
	}
	return m, nil
}

func (m model) detailKey(s string) (tea.Model, tea.Cmd) {
	switch s {
	case "esc", "q":
		m.mode = modeList
	case "up", "k":
		m.dCursor = max(m.dCursor-1, 0)
	case "down", "j":
		m.dCursor = min(m.dCursor+1, max(len(m.keys)-1, 0))
	case "enter", "e", "P":
		if m.cfg != nil && len(m.keys) > 0 {
			m.editing, m.project = true, s == "P"
			m.input.SetValue(valueString(m.cfg.Settings[m.keys[m.dCursor]].Value))
			m.input.CursorEnd()
			return m, m.input.Focus()
		}
	case "r":
		return m, m.startJob("render "+m.detailOf, true, "render", m.detailOf, "--progress-json")
	case "g", "G":
		args := []string{"script", m.detailOf}
		if s == "G" {
			args = append(args, "--force")
		}
		return m, m.startJob(strings.Join(args, " "), false, args...)
	}
	return m, nil
}

func (m model) voicesKey(s string) (tea.Model, tea.Cmd) {
	switch s {
	case "esc", "q":
		m.mode = modeList
	case "up", "k":
		m.vCursor = max(m.vCursor-1, 0)
	case "down", "j":
		m.vCursor = min(m.vCursor+1, max(len(m.voices)-1, 0))
	case "enter", "p":
		if len(m.voices) > 0 {
			v := m.voices[m.vCursor].Name
			m.say("rendering preview of "+v+" ...", false)
			return m, m.doPreview(v)
		}
	}
	return m, nil
}

func (m model) jobKey(s string, k tea.KeyMsg) (tea.Model, tea.Cmd) {
	switch s {
	case "x":
		if m.running {
			m.job.Cancel()
			m.say("cancelling ...", false)
		}
	case "esc", "q":
		if !m.running {
			m.mode = modeList
		} else {
			m.say("still running: x cancels", false)
		}
	default:
		var cmd tea.Cmd
		m.vp, cmd = m.vp.Update(k)
		return m, cmd
	}
	return m, nil
}

// --- view ---

func valueString(v any) string {
	if v == nil {
		return ""
	}
	if f, ok := v.(float64); ok && f == float64(int64(f)) {
		return fmt.Sprint(int64(f))
	}
	return fmt.Sprint(v)
}

var stateStyle = map[string]lipgloss.Style{
	"done":            okSt,
	"needs-audio":     warnSt,
	"audio-outdated":  warnSt,
	"needs-script":    errSt,
	"script-outdated": warnSt,
}

func (m model) View() string {
	var b strings.Builder
	switch m.mode {
	case modeList:
		b.WriteString(m.listView())
	case modeDetail:
		b.WriteString(m.detailView())
	case modeVoices:
		b.WriteString(m.voicesView())
	default:
		b.WriteString(m.jobView())
	}
	if m.flash != "" {
		st := dimSt
		if m.flashE {
			st = errSt
		}
		b.WriteString("\n" + st.Render(m.flash))
	}
	return b.String()
}

func (m model) listView() string {
	var b strings.Builder
	b.WriteString(titleSt.Render("Lessons") + "\n")
	if len(m.lessons) == 0 {
		b.WriteString(dimSt.Render("no lessons") + "\n")
	}
	// status already orders lessons by series; show a header when the series changes
	prev, first := "\x00", true
	for i, l := range m.lessons {
		if l.Series != prev {
			if !first {
				b.WriteString("\n")
			}
			b.WriteString(seriesSt.Render(orDash(l.Series)) + "\n")
			prev, first = l.Series, false
		}
		st, ok := stateStyle[l.State]
		if !ok {
			st = dimSt
		}
		line := fmt.Sprintf("  %-15s %s", l.State, orDash(l.Title))
		if n := len(l.Problems); n > 0 {
			line += errSt.Render(fmt.Sprintf("  [%d problem(s)]", n))
		}
		if i == m.cursor {
			b.WriteString(selSt.Render("> " + fmt.Sprintf("%-15s %s", l.State, orDash(l.Title))))
			if n := len(l.Problems); n > 0 {
				b.WriteString(errSt.Render(fmt.Sprintf("  [%d problem(s)]", n)))
			}
			b.WriteString("\n")
		} else {
			b.WriteString(st.Render(line[:2+15]) + line[2+15:] + "\n")
		}
	}
	if l, ok := m.selected(); ok && len(l.Problems) > 0 {
		b.WriteString("\n" + errSt.Render("Problems:") + "\n")
		for _, p := range l.Problems {
			b.WriteString("  " + errSt.Render(p) + "\n")
		}
	}
	b.WriteString("\n" + dimSt.Render("j/k move  enter details  r render  R render all pending  g script  G script --force  v voices  u refresh  q quit"))
	return b.String()
}

func orDash(s string) string {
	if s == "" {
		return "-"
	}
	return s
}

func (m model) detailView() string {
	var b strings.Builder
	b.WriteString(titleSt.Render(m.detailOf) + "\n")
	if m.cfg == nil {
		return b.String() + dimSt.Render("loading ...")
	}
	b.WriteString(fmt.Sprintf("%s  state: %s\n\n", m.cfg.Title, m.cfg.State))
	for i, k := range m.keys {
		s := m.cfg.Settings[k]
		val := strings.ReplaceAll(valueString(s.Value), "\n", " ")
		if len(val) > 60 {
			val = val[:57] + "..."
		}
		line := fmt.Sprintf("%-24s %-60s %s", k, val, s.Source)
		if i == m.dCursor {
			b.WriteString(selSt.Render(line) + "\n")
		} else if s.Source == "lesson" {
			b.WriteString(okSt.Render(line) + "\n")
		} else {
			b.WriteString(line + "\n")
		}
	}
	if m.editing {
		target := "lesson frontmatter"
		if m.project {
			target = "project default (podcast.yaml)"
		}
		b.WriteString("\n" + fmt.Sprintf("%s -> %s (YAML value)\n", m.keys[m.dCursor], target) + m.input.View() + "\n")
		b.WriteString(dimSt.Render("enter save  esc cancel"))
	} else {
		b.WriteString("\n" + dimSt.Render("j/k move  e/enter edit in lesson  P edit project default  r render  g script  G script --force  esc back"))
	}
	return b.String()
}

func (m model) voicesView() string {
	var b strings.Builder
	b.WriteString(titleSt.Render("Voices") + "\n")
	if len(m.voices) == 0 {
		b.WriteString(dimSt.Render("no voices") + "\n")
	}
	for i, v := range m.voices {
		t := strings.ReplaceAll(v.Transcript, "\n", " ")
		if len(t) > 50 {
			t = t[:47] + "..."
		}
		line := fmt.Sprintf("%-20s %6.1fs  %s", v.Name, v.Seconds, t)
		if i == m.vCursor {
			line = selSt.Render(line)
		}
		b.WriteString(line + "\n")
	}
	b.WriteString("\n" + dimSt.Render("j/k move  enter/p preview (renders a sample, then plays it)  esc back"))
	return b.String()
}

func (m model) jobView() string {
	var b strings.Builder
	b.WriteString(titleSt.Render(m.jobTitle) + "\n\n")
	if m.isRender {
		lbl := m.prog.Label()
		if m.prog.Lesson != "" {
			lbl = m.prog.Lesson + ": " + lbl
		}
		b.WriteString(m.bar.ViewAs(m.prog.Fraction()) + "  " + lbl + "\n\n")
	} else if m.running {
		b.WriteString(dimSt.Render("running ...") + "\n\n")
	}
	b.WriteString(m.vp.View() + "\n")
	switch {
	case m.running:
		b.WriteString(dimSt.Render("x cancel  up/down scroll"))
	case m.jobErr != "":
		b.WriteString(errSt.Render("failed: "+m.jobErr) + "  " + dimSt.Render("esc back"))
	default:
		b.WriteString(okSt.Render("finished") + "  " + dimSt.Render("esc back"))
	}
	return b.String()
}

func main() {
	wd, err := os.Getwd()
	if err == nil {
		var run *Runner
		if run, err = NewRunner(wd); err == nil {
			_, err = tea.NewProgram(newModel(run), tea.WithAltScreen()).Run()
		}
	}
	if err != nil {
		fmt.Fprintln(os.Stderr, "podcast-tui:", err)
		os.Exit(1)
	}
}
