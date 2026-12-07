// podcast-tui: a terminal interface for the podcast pipeline. It never reads lesson
// files itself; everything goes through the `podcast` CLI's machine interface.
package main

import (
	"fmt"
	"os"
	"os/exec"
	"path/filepath"
	"sort"
	"strings"
	"time"

	"github.com/charmbracelet/bubbles/progress"
	"github.com/charmbracelet/bubbles/textinput"
	tea "github.com/charmbracelet/bubbletea"
	"github.com/charmbracelet/lipgloss"
	"github.com/charmbracelet/x/ansi"
)

type mode int

const (
	modeList mode = iota
	modeDetail
	modeVoices
	modeJob
	modeJobs
	modeText // full text of the last long message (e.g. a publish error)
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
	jobsMsg struct {
		jobs []Job
		err  error
	}
	tickMsg   struct{}
	cancelMsg struct {
		id  string
		err error
	}
	startedMsg struct {
		d     *Detached
		title string
		slugs []string // lessons the job renders (nil: any)
		known map[string]bool
		err   error
	}
	busyMsg struct {
		id string
	}
	publishMsg struct {
		res *PublishResult
		err error
	}
	unpubMsg struct {
		u   *Unpublished
		err error
	}
	exitedMsg struct {
		pid  int
		err  error
		jobs []Job
		jerr error
	}
)

type model struct {
	run       *Runner
	mode      mode
	width     int
	height    int
	flash     string // one-line status message
	flashE    bool
	flashW    bool   // the flash is a warning
	flashMore bool   // the flash is the first line of detail: show the "(e: details)" hint
	detail    string // full text of the last publish error, viewable with e until the next publish

	publishing bool
	unpub      *Unpublished
	unpubErr   string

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

	bar progress.Model

	jobs       []Job
	jobsErr    string
	jCursor    int
	ownJobs    map[string]bool // jobs started by this TUI session
	attach     string          // job id shown in the render view
	pend       *startedMsg     // a render just started, its job not yet seen in `podcast jobs`
	attachBack mode
	confirm    string // job id awaiting a cancel confirmation
	busy       string // job id from an "already being rendered" refusal
}

func newModel(run *Runner) model {
	in := textinput.New()
	in.CharLimit = 500
	in.Prompt = "> "
	return model{
		run: run, input: in, ownJobs: map[string]bool{},
		bar: progress.New(progress.WithDefaultGradient(), progress.WithWidth(40)),
	}
}

func (m model) Init() tea.Cmd { return tea.Batch(m.loadStatus(), m.loadJobs(), m.loadUnpub()) }

func (m model) loadUnpub() tea.Cmd {
	return func() tea.Msg { u, err := m.run.Unpublished(); return unpubMsg{u, err} }
}

// --- commands (each shells out to the podcast CLI) ---

func (m model) loadStatus() tea.Cmd {
	return func() tea.Msg { l, err := m.run.Status(); return statusMsg{l, err} }
}

func (m model) loadJobs() tea.Cmd {
	return func() tea.Msg { j, err := m.run.Jobs(); return jobsMsg{j, err} }
}

func (m model) doCancel(id string) tea.Cmd {
	return func() tea.Msg { return cancelMsg{id, m.run.Cancel(id)} }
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

// startRender starts a detached render after checking no job is already rendering the lesson.
func (m model) startRender(title, slug string, args ...string) tea.Cmd {
	return func() tea.Msg {
		jobs, err := m.run.Jobs()
		if err == nil && slug != "" {
			if j, ok := runningJobFor(jobs, slug); ok {
				return busyMsg{id: j.ID}
			}
		}
		known := map[string]bool{}
		for _, j := range jobs {
			known[j.ID] = true
		}
		d, err := m.run.StartDetached(append([]string{"render"}, args...)...)
		msg := startedMsg{d: d, title: title, known: known, err: err}
		if slug != "" {
			msg.slugs = []string{slug}
		}
		return msg
	}
}

func waitExit(d *Detached, run *Runner) tea.Cmd {
	return func() tea.Msg {
		err := d.Wait()
		jobs, jerr := run.Jobs()
		return exitedMsg{d.Pid, err, jobs, jerr}
	}
}

// startScript runs `podcast script` detached; there is no job record, so only its end is reported.
func (m model) startScript(args ...string) tea.Cmd {
	return func() tea.Msg {
		d, err := m.run.StartDetached(args...)
		if err != nil {
			return exitedMsg{pid: -1, err: err}
		}
		err = d.Wait()
		return exitedMsg{pid: -1, err: err}
	}
}

// startPublish runs `podcast publish`; the upload can take a while, so it runs as a command.
func (m model) startPublish() tea.Cmd {
	return func() tea.Msg { r, err := m.run.Publish(); return publishMsg{r, err} }
}

func (m *model) say(s string, isErr bool) {
	m.flash, m.flashE, m.flashW, m.flashMore = s, isErr, false, false
}

// sayLong shows the first line of a multi-line message and keeps the whole text for the e key.
func (m *model) sayLong(prefix, full string, isErr bool) {
	full = strings.TrimSpace(full)
	first, _, multi := strings.Cut(full, "\n")
	m.say(prefix+strings.TrimSpace(first), isErr)
	m.detail = prefix + full
	m.flashMore = multi
}

// --- update ---

func (m model) Update(msg tea.Msg) (tea.Model, tea.Cmd) {
	switch msg := msg.(type) {
	case tea.WindowSizeMsg:
		m.width, m.height = msg.Width, msg.Height
		m.bar.Width = max(min(msg.Width-30, 60), 10)
	case statusMsg:
		if msg.err != nil {
			m.say("status failed: "+msg.err.Error(), true)
		} else {
			m.lessons = msg.lessons
			m.cursor = min(m.cursor, max(len(m.lessons)-1, 0))
		}
	case publishMsg:
		m.publishing = false
		if msg.err != nil {
			m.sayLong("publish failed: ", msg.err.Error(), true)
		} else if msg.res.Episodes == 0 {
			m.say(fmt.Sprintf("warning: published 0 episodes to %s (no rendered lessons?)  feed: %s", msg.res.Remote, msg.res.FeedURL), false)
			m.flashW = true
		} else {
			m.say(fmt.Sprintf("published %d episodes to %s  feed: %s", msg.res.Episodes, msg.res.Remote, msg.res.FeedURL), false)
		}
		return m, tea.Batch(m.loadStatus(), m.loadUnpub())
	case unpubMsg:
		if msg.err != nil {
			m.unpub = nil
			m.unpubErr = strings.TrimSpace(strings.SplitN(msg.err.Error(), "\n", 2)[0])
		} else {
			m.unpub, m.unpubErr = msg.u, ""
		}
	case jobsMsg:
		// poll again a second after this reply, so slow calls never pile up
		next := tea.Tick(time.Second, func(time.Time) tea.Msg { return tickMsg{} })
		if msg.err != nil {
			m.jobsErr = msg.err.Error()
			return m, next
		}
		m.jobsErr = ""
		finished := false
		for _, old := range m.jobs {
			if nj, ok := jobByID(msg.jobs, old.ID); old.Running() && (!ok || !nj.Running()) {
				finished = true
			}
		}
		m.jobs = msg.jobs
		m.matchPending()
		m.jCursor = min(m.jCursor, max(len(m.jobs)-1, 0))
		if finished {
			return m, tea.Batch(next, m.loadStatus(), m.loadUnpub())
		}
		return m, next
	case tickMsg:
		return m, m.loadJobs()
	case cancelMsg:
		if msg.err != nil {
			m.say("cancel failed: "+msg.err.Error(), true)
		} else {
			m.say("cancelled "+msg.id, false)
		}
		return m, m.loadJobs()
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
	case busyMsg:
		m.mode, m.attach, m.pend, m.attachBack = modeJob, msg.id, nil, modeList
		m.say("already rendering as job "+msg.id+": attached", false)
	case startedMsg:
		if msg.err != nil {
			m.say("start failed: "+msg.err.Error(), true)
			break
		}
		m.pend = &msg
		m.mode, m.attach, m.attachBack = modeJob, "", modeList
		return m, tea.Batch(waitExit(msg.d, m.run), m.loadJobs())
	case exitedMsg:
		if msg.pid < 0 { // script generation finished
			if msg.err != nil {
				m.say("script failed: "+msg.err.Error(), true)
			} else {
				m.say("script written", false)
			}
			return m, tea.Batch(m.loadStatus(), m.loadUnpub())
		}
		if msg.jerr == nil {
			m.jobs = msg.jobs
		}
		m.matchPending()
		if m.pend != nil && m.pend.d.Pid == msg.pid {
			// the process ended and left no job: nothing to render, or the CLI refused
			why := "the render exited without starting a job (up to date, or refused)"
			if msg.err != nil {
				why = "the render exited without starting a job: " + msg.err.Error()
			}
			m.pend = nil
			m.mode = modeList
			m.say(why, true)
		}
		return m, tea.Batch(m.loadStatus(), m.loadUnpub())
	case tea.KeyMsg:
		return m.onKey(msg)
	}
	return m, nil
}

// matchPending finds the job of a render this session just started: by pid, else (when
// the CLI re-executes through another process such as uv) the new running job for the lesson.
func (m *model) matchPending() {
	if m.pend == nil {
		return
	}
	for _, j := range m.jobs {
		byPID := j.PID == m.pend.d.Pid
		fresh := false
		if !m.pend.known[j.ID] && j.Running() && m.pend.slugs != nil {
			_, fresh = runningJobFor([]Job{j}, m.pend.slugs[0])
		}
		if byPID || fresh {
			m.ownJobs[j.ID] = true
			m.attach, m.pend = j.ID, nil
			return
		}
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
		return m, tea.Quit
	}
	if m.confirm != "" {
		id := m.confirm
		m.confirm = ""
		if s == "y" || s == "Y" {
			m.say("cancelling "+id+" ...", false)
			return m, m.doCancel(id)
		}
		m.say("cancel aborted", false)
		return m, nil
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
	case modeText:
		if s == "esc" || s == "q" || s == "e" {
			m.mode = modeList
		}
		return m, nil
	case modeJobs:
		return m.jobsKey(s)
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
		return m, tea.Batch(m.loadStatus(), m.loadUnpub())
	case "e":
		if m.detail != "" {
			m.mode = modeText
		}
	case "v":
		m.mode = modeVoices
		return m, m.loadVoices()
	case "J":
		m.mode = modeJobs
		return m, m.loadJobs()
	case "a":
		if ok {
			if j, running := runningJobFor(m.jobs, slugOf(l.Notes)); running {
				return m.attachTo(j.ID, modeList), nil
			}
			m.say("not rendering", false)
		}
	case "enter":
		if ok {
			m.mode, m.detailOf, m.cfg, m.dCursor = modeDetail, l.Notes, nil, 0
			return m, m.loadConfig(l.Notes)
		}
	case "r":
		if ok {
			return m, m.startRender("render "+l.Notes, slugOf(l.Notes), l.Notes)
		}
	case "R":
		return m, m.startRender("render all pending lessons", "")
	case "p":
		if m.publishing {
			m.say("a publish is already running", false)
			return m, nil
		}
		m.publishing = true
		m.detail = ""
		m.say("publishing ...", false)
		return m, m.startPublish()
	case "g", "G":
		if ok {
			args := []string{"script", l.Notes}
			if s == "G" {
				args = append(args, "--force")
			}
			m.say("running "+strings.Join(args, " ")+" in the background ...", false)
			return m, m.startScript(args...)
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
		return m, m.startRender("render "+m.detailOf, slugOf(m.detailOf), m.detailOf)
	case "g", "G":
		args := []string{"script", m.detailOf}
		if s == "G" {
			args = append(args, "--force")
		}
		m.say("running "+strings.Join(args, " ")+" in the background ...", false)
		return m, m.startScript(args...)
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

// slugOf is the lesson name the CLI uses in jobs: the notes file name without extension.
func slugOf(notes string) string {
	base := filepath.Base(notes)
	return strings.TrimSuffix(base, filepath.Ext(base))
}

func (m model) attachTo(id string, back mode) model {
	m.mode, m.attach, m.attachBack, m.pend = modeJob, id, back, nil
	return m
}

// requestCancel cancels a job right away when this session started it, else asks first.
func (m model) requestCancel(j Job) (tea.Model, tea.Cmd) {
	if !j.Running() {
		m.say("job is not running", false)
		return m, nil
	}
	if m.ownJobs[j.ID] {
		m.say("cancelling "+j.ID+" ...", false)
		return m, m.doCancel(j.ID)
	}
	m.confirm = j.ID
	m.say("job "+j.ID+" was not started from this TUI. Cancel it? (y/n)", false)
	return m, nil
}

func (m model) jobsKey(s string) (tea.Model, tea.Cmd) {
	switch s {
	case "esc", "q":
		m.mode = modeList
	case "up", "k":
		m.jCursor = max(m.jCursor-1, 0)
	case "down", "j":
		m.jCursor = min(m.jCursor+1, max(len(m.jobs)-1, 0))
	case "enter", "a":
		if m.jCursor < len(m.jobs) {
			return m.attachTo(m.jobs[m.jCursor].ID, modeJobs), nil
		}
	case "x":
		if m.jCursor < len(m.jobs) {
			return m.requestCancel(m.jobs[m.jCursor])
		}
	}
	return m, nil
}

func (m model) jobKey(s string, k tea.KeyMsg) (tea.Model, tea.Cmd) {
	switch s {
	case "q":
		return m, tea.Quit
	case "esc":
		m.mode, m.attach, m.pend = m.attachBack, "", nil
	case "x":
		if j, ok := jobByID(m.jobs, m.attach); ok {
			return m.requestCancel(j)
		}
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
	case modeJobs:
		b.WriteString(m.jobsView())
	case modeText:
		b.WriteString(m.textView())
	default:
		b.WriteString(m.jobView())
	}
	if m.flash != "" {
		st := dimSt
		if m.flashE {
			st = errSt
		} else if m.flashW {
			st = warnSt
		}
		b.WriteString("\n" + st.Render(m.flashLine()))
	}
	return b.String()
}

// flashLine is the status line on one row: the message is ellipsized to the window width
// and the "(e: details)" hint, when it applies, always stays visible.
func (m model) flashLine() string {
	msg, hint := strings.ReplaceAll(m.flash, "\n", " "), ""
	if m.flashMore {
		hint = "  (e: details)"
	}
	if m.width > 0 {
		msg = clip(msg, max(m.width-lipgloss.Width(hint), 1))
	}
	return msg + hint
}

// footer renders key hints, wrapped to the terminal width instead of being cut off.
func (m model) footer(hints string) string {
	if m.width > 0 {
		return dimSt.Width(m.width).Render(hints)
	}
	return dimSt.Render(hints)
}

// screen assembles header, a scrolling body and footer so the whole view fits the window.
// cursorLine is the body line that must stay visible.
func (m model) screen(header string, body []string, cursorLine int, footer string) string {
	avail := len(body)
	if m.height > 0 {
		used := lipgloss.Height(header) + lipgloss.Height(footer) + 1 // +1 blank line before footer
		if m.flash != "" {
			used++
		}
		avail = m.height - used
		if avail < 1 {
			avail = 1
		}
	}
	start := 0
	if len(body) > avail {
		start = cursorLine - avail/2
		if start < 0 {
			start = 0
		}
		if start > len(body)-avail {
			start = len(body) - avail
		}
		body = body[start : start+avail]
	}
	return header + "\n" + strings.Join(body, "\n") + "\n\n" + footer
}

// clip shortens s to at most w display columns (no-op when the width is unknown).
func clip(s string, w int) string {
	if w <= 0 {
		return s
	}
	// ANSI-aware: styled text (colours, the progress bar) must not be cut inside an escape sequence.
	return ansi.Truncate(s, w, "…")
}

func (m model) listView() string {
	var body []string
	cursorLine := 0
	if len(m.lessons) == 0 {
		body = append(body, dimSt.Render("no lessons"))
	}
	badges := lessonBadges(m.jobs)
	// status already orders lessons by series; show a header when the series changes
	prev, first := "\x00", true
	for i, l := range m.lessons {
		if l.Series != prev {
			if !first {
				body = append(body, "")
			}
			body = append(body, seriesSt.Render(orDash(l.Series)))
			prev, first = l.Series, false
		}
		st, ok := stateStyle[l.State]
		if !ok {
			st = dimSt
		}
		probs := ""
		if n := len(l.Problems); n > 0 {
			probs = fmt.Sprintf("  [%d problem(s)]", n)
		}
		badge := ""
		if bd, ok := badges[slugOf(l.Notes)]; ok {
			badge = "  [" + bd + "]"
		}
		text := clip(fmt.Sprintf("%-15s %s", l.State, orDash(l.Title)), m.width-2-len(probs)-len(badge))
		if i == m.cursor {
			cursorLine = len(body)
			body = append(body, selSt.Render("> "+text)+warnSt.Render(badge)+errSt.Render(probs))
		} else {
			state := text
			rest := ""
			if len(text) > 15 {
				state, rest = text[:15], text[15:]
			}
			body = append(body, "  "+st.Render(state)+rest+warnSt.Render(badge)+errSt.Render(probs))
		}
	}
	if l, ok := m.selected(); ok && len(l.Problems) > 0 {
		body = append(body, "", errSt.Render("Problems:"))
		for _, p := range l.Problems {
			body = append(body, "  "+errSt.Render(clip(p, m.width-2)))
		}
	}
	header := titleSt.Render("Lessons")
	if m.unpub != nil {
		header += "  " + m.unpubSummary()
	} else if m.unpubErr != "" {
		header += "  " + errSt.Render(clip("unpublished changes unknown: "+m.unpubErr, m.width-10))
	}
	more := ""
	if m.detail != "" {
		more = "e error details  "
	}
	pub := "p publish feed"
	if m.publishing {
		pub = "publishing ..."
	}
	return m.screen(header, body, cursorLine,
		m.footer("j/k move  enter details  r render  R render all pending  a attach  J jobs  g script  G script --force  "+pub+"  "+more+"v voices  u refresh  q quit"))
}

// unpubSummary is the header note on feed changes not yet published.
func (m model) unpubSummary() string {
	u := m.unpub
	if u.Count() == 0 {
		return dimSt.Render("feed up to date")
	}
	return warnSt.Render(fmt.Sprintf("%d unpublished (%d new, %d changed, %d removed)  p publish",
		u.Count(), len(u.New), len(u.Changed), len(u.Removed)))
}

// textView shows the full text of the last long message, wrapped to the window.
func (m model) textView() string {
	w := m.width
	if w <= 0 {
		w = 80
	}
	body := strings.Split(lipgloss.NewStyle().Width(w).Render(m.detail), "\n")
	return m.screen(titleSt.Render("Details"), body, 0, m.footer("esc back"))
}

func orDash(s string) string {
	if s == "" {
		return "-"
	}
	return s
}

func (m model) detailView() string {
	header := titleSt.Render(clip(m.detailOf, m.width))
	if m.cfg == nil {
		return header + "\n" + dimSt.Render("loading ...")
	}
	header += "\n" + clip(fmt.Sprintf("%s  state: %s", m.cfg.Title, m.cfg.State), m.width) + "\n" +
		dimSt.Render(fmt.Sprintf("%-24s %-8s %s", "setting", "source", "value"))
	var body []string
	for i, k := range m.keys {
		s := m.cfg.Settings[k]
		val := strings.ReplaceAll(valueString(s.Value), "\n", " ")
		line := clip(fmt.Sprintf("%-24s %-8s %s", k, s.Source, val), m.width)
		switch {
		case i == m.dCursor:
			body = append(body, selSt.Render(line))
		case s.Source == "lesson":
			body = append(body, okSt.Render(line))
		default:
			body = append(body, line)
		}
	}
	var footer string
	if m.editing {
		target := "lesson frontmatter"
		if m.project {
			target = "project default (podcast.yaml)"
		}
		footer = clip(fmt.Sprintf("%s -> %s (YAML value)", m.keys[m.dCursor], target), m.width) + "\n" +
			m.input.View() + "\n" + m.footer("enter save  esc cancel")
	} else {
		footer = m.footer("j/k move  e/enter edit in lesson  P edit project default  r render  g script  G script --force  esc back")
	}
	return m.screen(header, body, m.dCursor, footer)
}

func (m model) voicesView() string {
	var body []string
	if len(m.voices) == 0 {
		body = append(body, dimSt.Render("no voices"))
	}
	for i, v := range m.voices {
		t := strings.ReplaceAll(v.Transcript, "\n", " ")
		line := clip(fmt.Sprintf("%-20s %6.1fs  %s", v.Name, v.Seconds, t), m.width)
		if i == m.vCursor {
			line = selSt.Render(line)
		}
		body = append(body, line)
	}
	return m.screen(titleSt.Render("Voices"), body, m.vCursor,
		m.footer("j/k move  enter/p preview (renders a sample, then plays it)  esc back"))
}

func (m model) jobsView() string {
	var body []string
	if m.jobsErr != "" {
		body = append(body, errSt.Render(clip("jobs failed: "+m.jobsErr, m.width)))
	}
	if len(m.jobs) == 0 {
		body = append(body, dimSt.Render("no jobs"))
	}
	cursorLine := 0
	for i, j := range m.jobs {
		line := clip(jobLine(j), m.width-2)
		switch {
		case i == m.jCursor:
			cursorLine = len(body)
			body = append(body, selSt.Render("> "+line))
		case j.Running():
			body = append(body, "  "+warnSt.Render(line))
		case j.State == "done":
			body = append(body, "  "+okSt.Render(line))
		case j.State == "cancelled":
			body = append(body, "  "+dimSt.Render(line))
		default:
			body = append(body, "  "+errSt.Render(line))
		}
	}
	return m.screen(titleSt.Render("Render jobs"), body, cursorLine,
		m.footer("j/k move  enter/a attach  x cancel  esc back"))
}

// attachView shows a job known only from `podcast jobs`: live progress and its log tail.
func (m model) attachView() string {
	j, ok := jobByID(m.jobs, m.attach)
	if !ok {
		return titleSt.Render("job "+m.attach) + "\n\n" + dimSt.Render("job not found (pruned?)  esc back")
	}
	frac := 0.0
	if j.Total > 0 {
		frac = float64(j.Done) / float64(j.Total)
	}
	if j.State == "done" {
		frac = 1
	}
	lbl := fmt.Sprintf("%s: %d/%d", orDash(j.Lesson), j.Done, j.Total)
	if j.Section != "" {
		lbl += " [" + j.Section + "]"
	}
	if j.Running() && j.ETASeconds != nil {
		lbl += ", " + fmtETA(*j.ETASeconds) + " left"
	}
	header := titleSt.Render(clip("job "+j.ID, m.width)) + "\n" +
		m.bar.ViewAs(frac) + "\n" + clip(lbl, m.width) + "\n"
	var body []string
	for _, l := range j.LogTail {
		body = append(body, clip(l, m.width))
	}
	foot := "x cancel  esc back (render keeps running)  q quit"
	switch {
	case j.Running():
	case j.Error != "":
		foot = errSt.Render(clip(j.State+": "+j.Error, m.width)) + "  esc back  q quit"
	default:
		foot = okSt.Render(j.State) + "  esc back  q quit"
	}
	return m.screen(header, body, len(body), m.footer(foot))
}

func (m model) jobView() string {
	if m.attach == "" && m.pend != nil {
		return titleSt.Render(clip(m.pend.title, m.width)) + "\n\n" + dimSt.Render("starting ...  esc back (the render keeps running)")
	}
	return m.attachView()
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
