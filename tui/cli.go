package main

import (
	"bufio"
	"context"
	"encoding/json"
	"fmt"
	"io"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"syscall"
	"time"
)

// Lesson is one entry of `podcast status --json`.
type Lesson struct {
	ID       string   `json:"id"` // frontmatter id: how jobs and the render log name a lesson
	Notes    string   `json:"notes"`
	Script   *string  `json:"script"`
	Audio    *string  `json:"audio"`
	Title    string   `json:"title"`
	Series   string   `json:"series"`
	State    string   `json:"state"`
	Problems []string `json:"problems"`
}

// Setting is one effective setting from `podcast config --json`.
type Setting struct {
	Value  any    `json:"value"`
	Source string `json:"source"`
}

// Config is the output of `podcast config <file> --json`.
type Config struct {
	Lesson   string             `json:"lesson"`
	Title    string             `json:"title"`
	State    string             `json:"state"`
	Settings map[string]Setting `json:"settings"`
}

// Voice is one entry of `podcast voice list --json`.
type Voice struct {
	Name       string  `json:"name"`
	Seconds    float64 `json:"seconds"`
	Transcript string  `json:"transcript"`
}

// Runner invokes the podcast CLI from the project root.
type Runner struct {
	Argv []string // command prefix, e.g. ["podcast"] or ["uv","run","podcast"]
	Root string
	// PublishTimeout bounds `podcast publish` so a stuck rclone cannot hang the TUI (0: default).
	PublishTimeout time.Duration
	// UnpublishedTimeout bounds the offline dry-run so a slow call degrades to "unknown" (0: default).
	UnpublishedTimeout time.Duration
}

// DefaultPublishTimeout is generous: uploading many large MP3s takes a while.
const DefaultPublishTimeout = 30 * time.Minute

// DefaultUnpublishedTimeout: the dry-run is offline and quick, so a minute is already generous.
const DefaultUnpublishedTimeout = time.Minute

// findRoot returns the nearest parent folder (including start) holding podcast.yaml.
func findRoot(start string) (string, error) {
	dir := start
	for {
		if _, err := os.Stat(filepath.Join(dir, "podcast.yaml")); err == nil {
			return dir, nil
		}
		parent := filepath.Dir(dir)
		if parent == dir {
			return "", fmt.Errorf("no podcast.yaml found in %s or its parents", start)
		}
		dir = parent
	}
}

// NewRunner picks the podcast command: $PODCAST_CMD, else `podcast` on PATH, else `uv run podcast`.
func NewRunner(start string) (*Runner, error) {
	root, err := findRoot(start)
	if err != nil {
		return nil, err
	}
	var argv []string
	if env := os.Getenv("PODCAST_CMD"); env != "" {
		argv = strings.Fields(env)
	} else if _, err := exec.LookPath("podcast"); err == nil {
		argv = []string{"podcast"}
	} else {
		argv = []string{"uv", "run", "podcast"}
	}
	return &Runner{Argv: argv, Root: root}, nil
}

func (r *Runner) command(ctx context.Context, args ...string) *exec.Cmd {
	full := append(append([]string{}, r.Argv[1:]...), args...)
	cmd := exec.CommandContext(ctx, r.Argv[0], full...)
	cmd.Dir = r.Root
	cmd.SysProcAttr = &syscall.SysProcAttr{Setpgid: true}
	cmd.Cancel = func() error { return syscall.Kill(-cmd.Process.Pid, syscall.SIGTERM) }
	return cmd
}

// output runs a command and returns stdout; on failure the error carries stderr.
func (r *Runner) output(args ...string) ([]byte, error) {
	return r.outputCtx(context.Background(), args...)
}

func (r *Runner) outputCtx(ctx context.Context, args ...string) ([]byte, error) {
	cmd := r.command(ctx, args...)
	var stderr strings.Builder
	cmd.Stderr = &stderr
	out, err := cmd.Output()
	if err != nil {
		if ctx.Err() == context.DeadlineExceeded {
			return out, fmt.Errorf("timed out (the command was stopped)")
		}
		msg := strings.TrimSpace(stderr.String())
		if msg == "" {
			msg = strings.TrimSpace(string(out))
		}
		// with --json the CLI reports errors as {"error": "..."} on stdout
		var e struct {
			Error string `json:"error"`
		}
		if json.Unmarshal([]byte(msg), &e) == nil && e.Error != "" {
			msg = strings.TrimSpace(e.Error)
		}
		return out, fmt.Errorf("%s: %w", msg, err)
	}
	return out, nil
}

func (r *Runner) Status() ([]Lesson, error) {
	out, err := r.output("status", "--json")
	if err != nil {
		return nil, err
	}
	var l []Lesson
	return l, json.Unmarshal(out, &l)
}

func (r *Runner) Config(file string) (*Config, error) {
	out, err := r.output("config", file, "--json")
	if err != nil {
		return nil, err
	}
	var c Config
	return &c, json.Unmarshal(out, &c)
}

func (r *Runner) Voices() ([]Voice, error) {
	out, err := r.output("voice", "list", "--json")
	if err != nil {
		return nil, err
	}
	var v []Voice
	return v, json.Unmarshal(out, &v)
}

// PublishResult is the output of `podcast publish --json`.
type PublishResult struct {
	Episodes int    `json:"episodes"`
	Remote   string `json:"remote"`
	FeedURL  string `json:"feed_url"`
}

// Publish runs `podcast publish --json` (with --remove when asked): the CLI builds the feed and uploads it;
// the error holds its message.
func (r *Runner) Publish(remove bool) (*PublishResult, error) {
	timeout := r.PublishTimeout
	if timeout <= 0 {
		timeout = DefaultPublishTimeout
	}
	ctx, cancel := context.WithTimeout(context.Background(), timeout)
	defer cancel()
	args := []string{"publish", "--json"}
	if remove {
		args = append(args, "--remove")
	}
	out, err := r.outputCtx(ctx, args...)
	if err != nil {
		if ctx.Err() == context.DeadlineExceeded {
			return nil, fmt.Errorf("publish timed out after %s", timeout)
		}
		return nil, err
	}
	var p PublishResult
	return &p, json.Unmarshal(out, &p)
}

// Unpublished is the output of `podcast publish --dry-run --json`: the changes against the live feed.
type Unpublished struct {
	Published bool          `json:"published"`
	New       []FeedEpisode `json:"new"`
	Changed   []FeedEpisode `json:"changed"`
	Removed   []FeedEpisode `json:"removed"`
	Feed      []string      `json:"feed"` // changed channel fields, e.g. "cover"
}

// FeedEpisode identifies an episode in the unpublished-changes lists.
type FeedEpisode struct {
	GUID  string `json:"guid"`
	Title string `json:"title"`
}

// Count is the number of unpublished changes; channel changes count once.
func (u *Unpublished) Count() int {
	n := len(u.New) + len(u.Changed) + len(u.Removed)
	if len(u.Feed) > 0 {
		n++
	}
	return n
}

// Unpublished asks the CLI which feed changes are not published yet (it needs the bucket: offline is an
// error whose text starts with "offline"); the TUI never computes this.
func (r *Runner) Unpublished() (*Unpublished, error) {
	timeout := r.UnpublishedTimeout
	if timeout <= 0 {
		timeout = DefaultUnpublishedTimeout
	}
	ctx, cancel := context.WithTimeout(context.Background(), timeout)
	defer cancel()
	out, err := r.outputCtx(ctx, "publish", "--dry-run", "--json")
	if err != nil {
		return nil, err
	}
	var u Unpublished
	return &u, json.Unmarshal(out, &u)
}

// Set runs `podcast set` (project=true edits podcast.yaml). The error text holds check problems.
func (r *Runner) Set(file, assignment string, project bool) error {
	args := []string{"set"}
	if project {
		args = append(args, "--project")
	}
	args = append(args, file, assignment)
	_, err := r.output(args...)
	return err
}

// Preview renders a sample and returns the WAV path printed on the last stdout line.
func (r *Runner) Preview(voice, text string) (string, error) {
	args := []string{"preview", voice}
	if text != "" {
		args = append(args, "--text", text)
	}
	out, err := r.output(args...)
	if err != nil {
		return "", err
	}
	lines := strings.Split(strings.TrimSpace(string(out)), "\n")
	path := strings.TrimSpace(lines[len(lines)-1])
	if path == "" {
		return "", fmt.Errorf("preview printed no WAV path")
	}
	if !filepath.IsAbs(path) {
		path = filepath.Join(r.Root, path)
	}
	return path, nil
}

// Detached is a command running in its own session with no pipes to the TUI,
// so it survives the TUI quitting. Wait reaps it and returns its exit error.
type Detached struct {
	Pid  int
	Wait func() error
}

// StartDetached runs a command with stdio on /dev/null in a new session.
func (r *Runner) StartDetached(args ...string) (*Detached, error) {
	full := append(append([]string{}, r.Argv[1:]...), args...)
	cmd := exec.Command(r.Argv[0], full...)
	cmd.Dir = r.Root
	cmd.SysProcAttr = &syscall.SysProcAttr{Setsid: true}
	if err := cmd.Start(); err != nil {
		return nil, err
	}
	return &Detached{Pid: cmd.Process.Pid, Wait: cmd.Wait}, nil
}

// Stream is a running long command; lines arrive on Lines until it is closed.
type Stream struct {
	Lines  chan StreamLine
	Cancel context.CancelFunc
	Pid    int // process id of the command (0 if it failed to start)
}

// StreamLine is one output line, or the final message (Done) with the exit error.
type StreamLine struct {
	Text   string
	Stderr bool
	Done   bool
	Err    error
}

// Start runs a command, streaming stdout and stderr lines.
func (r *Runner) Start(args ...string) *Stream {
	ctx, cancel := context.WithCancel(context.Background())
	s := &Stream{Lines: make(chan StreamLine, 64), Cancel: cancel}
	cmd := r.command(ctx, args...)
	stdout, _ := cmd.StdoutPipe()
	stderr, _ := cmd.StderrPipe()
	startErr := cmd.Start()
	if startErr == nil {
		s.Pid = cmd.Process.Pid
	}
	go func() {
		defer close(s.Lines)
		if startErr != nil {
			s.Lines <- StreamLine{Done: true, Err: startErr}
			return
		}
		done := make(chan struct{}, 2)
		pump := func(rd io.Reader, isErr bool) {
			sc := bufio.NewScanner(rd)
			sc.Buffer(make([]byte, 1<<16), 1<<20)
			for sc.Scan() {
				s.Lines <- StreamLine{Text: sc.Text(), Stderr: isErr}
			}
			done <- struct{}{}
		}
		go pump(stdout, false)
		go pump(stderr, true)
		<-done
		<-done
		err := cmd.Wait()
		if ctx.Err() != nil {
			err = fmt.Errorf("cancelled")
		}
		s.Lines <- StreamLine{Done: true, Err: err}
	}()
	return s
}
