package main

import (
	"encoding/json"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"testing"
)

// realRunner points the Runner at the real Python CLI (tests/fake_podcast.py: TTS, Whisper and
// the encoder faked) in a throwaway project, so a renamed JSON field in the CLI fails here.
func realRunner(t *testing.T) *Runner {
	t.Helper()
	if _, err := exec.LookPath("uv"); err != nil {
		t.Skip("uv not installed")
	}
	if _, err := exec.LookPath("rclone"); err != nil {
		t.Skip("rclone not installed")
	}
	repo, err := filepath.Abs("..")
	if err != nil {
		t.Fatal(err)
	}
	dir := t.TempDir()
	write := func(rel, content string) {
		p := filepath.Join(dir, rel)
		if err := os.MkdirAll(filepath.Dir(p), 0o755); err != nil {
			t.Fatal(err)
		}
		if err := os.WriteFile(p, []byte(content), 0o644); err != nil {
			t.Fatal(err)
		}
	}
	bucket := filepath.Join(dir, "bucket") // a local folder is the bucket prefix: the dry run lists it with rclone
	if err := os.MkdirAll(bucket, 0o755); err != nil {
		t.Fatal(err)
	}
	write("podcast.yaml", "voice: v1\nlanguage: English\ntts:\n  model: fake-model\n")
	// PODCAST_PUBLISH_DIR (internal) makes the local folder the bucket prefix instead of R2
	write(".env", "R2_PUBLIC_URL=https://pub.example.dev\nPODCAST_PUBLISH_DIR="+bucket+"\n")
	write("voices/v1.wav", "wav")
	write("voices/v1.txt", "Reference.\n")
	write("lessons/s/01-a.md", "---\nid: s-01-a\ntitle: A\nseries: S\n---\n\nSome notes.\n")
	wrapper := filepath.Join(dir, "podcast-real.sh")
	write("podcast-real.sh", "#!/bin/sh\nexec uv run --project '"+repo+"' python '"+
		filepath.Join(repo, "tests", "fake_podcast.py")+"' \"$@\"\n")
	if err := os.Chmod(wrapper, 0o755); err != nil {
		t.Fatal(err)
	}
	t.Setenv("PODCAST_CMD", wrapper)
	r, err := NewRunner(dir)
	if err != nil {
		t.Fatal(err)
	}
	return r
}

func TestRealCLI(t *testing.T) {
	r := realRunner(t)

	ls, err := r.Status()
	if err != nil || len(ls) != 1 || ls[0].Title != "A" || ls[0].Series != "S" ||
		ls[0].State != "needs-script" || ls[0].Notes != "lessons/s/01-a.md" {
		t.Fatalf("status: %+v %v", ls, err)
	}

	if _, err := r.Jobs(); err != nil {
		t.Fatalf("jobs: %v", err)
	}

	u, err := r.Unpublished()
	if err != nil || u.Published || u.Count() != 0 {
		t.Fatalf("publish --dry-run: %+v %v", u, err)
	}

	raw, err := r.output("publish", "--dry-run", "--json")
	var keys map[string]json.RawMessage
	if err != nil || json.Unmarshal(raw, &keys) != nil {
		t.Fatalf("publish --dry-run raw: %s %v", raw, err)
	}
	for _, k := range []string{"published", "new", "changed", "removed", "feed"} {
		if _, ok := keys[k]; !ok {
			t.Fatalf("publish --dry-run lacks %q: %s", k, raw)
		}
	}

	out, err := r.output("check", "--json")
	var checked map[string][]string
	if err != nil || json.Unmarshal(out, &checked) != nil {
		t.Fatalf("check: %s %v", out, err)
	}
	if problems, ok := checked["lessons/s/01-a.md"]; !ok || len(problems) != 0 {
		t.Fatalf("check result: %v", checked)
	}
}

func TestRealCLIErrorIsUnwrapped(t *testing.T) {
	r := realRunner(t)
	if err := os.WriteFile(filepath.Join(r.Root, "podcast.yaml"), []byte("- not\n- a mapping\n"), 0o644); err != nil {
		t.Fatal(err)
	}
	_, err := r.Status()
	if err == nil || !strings.Contains(err.Error(), "must be a YAML mapping") || strings.Contains(err.Error(), "{") {
		t.Fatalf("expected the CLI's unwrapped message, got %v", err)
	}
}
