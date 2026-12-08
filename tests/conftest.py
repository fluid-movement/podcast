import pytest


@pytest.fixture(autouse=True)
def render_lock(tmp_path_factory, monkeypatch):
    """Tests never touch the real machine-wide lock; renders run in the test process unless a test says otherwise."""
    monkeypatch.setenv("PODCAST_RENDER_LOCK", str(tmp_path_factory.mktemp("lock") / "render.lock"))
    monkeypatch.setenv("PODCAST_RENDER_INLINE", "1")


@pytest.fixture(autouse=True)
def publish_lock_dir(tmp_path_factory, monkeypatch):
    """Publish locks live in a temp folder, never in the real ~/.cache/podcast."""
    monkeypatch.setenv("PODCAST_PUBLISH_LOCK_DIR", str(tmp_path_factory.mktemp("publock")))


@pytest.fixture(autouse=True)
def no_hub_ping(monkeypatch):
    """Publish never notifies the real WebSub hub from a test; a test that expects a notification stubs it."""
    from podcasts import publish

    def refuse(feed_url):
        raise AssertionError(f"test tried to notify the WebSub hub for {feed_url}")
    monkeypatch.setattr(publish, "notify_hub", refuse)
