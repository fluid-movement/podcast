package main

import (
	"strings"
	"testing"
	"time"
)

func TestUnpublished(t *testing.T) {
	r := fakeRunner(t)
	u, err := r.Unpublished()
	if err != nil || u.Count() != 2 || len(u.New) != 1 || len(u.Changed) != 1 || len(u.Removed) != 0 {
		t.Fatalf("unpublished: %+v %v", u, err)
	}
}

func TestPublishTimeout(t *testing.T) {
	t.Setenv("FAKE_PUBLISH_SLEEP", "30")
	r := fakeRunner(t)
	r.PublishTimeout = 300 * time.Millisecond
	start := time.Now()
	_, err := r.Publish(false)
	if err == nil || !strings.Contains(err.Error(), "timed out") || time.Since(start) > 10*time.Second {
		t.Fatalf("expected a timeout error, got %v after %v", err, time.Since(start))
	}
}

func TestPublishMultilineJSONError(t *testing.T) {
	t.Setenv("FAKE_PUBLISH_MULTI", "1")
	r := fakeRunner(t)
	_, err := r.Publish(false)
	if err == nil || !strings.HasPrefix(err.Error(), "rclone failed\nline two") {
		t.Fatalf("expected the unwrapped error text, got %v", err)
	}
}
