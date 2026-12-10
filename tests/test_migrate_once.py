"""scripts/migrate_once.py on a fixture of the old layout. Never touches the user's real data."""

from __future__ import annotations

import importlib.util
import json
import shutil
import sys
from pathlib import Path

import pytest
import yaml
from typer.testing import CliRunner

from podcasts.cli import app
from podcasts.plan import audio_path, chunk_cache_dir, plan
from podcasts.project import Lesson, apply_pronunciations, parse_script

runner = CliRunner()
REPO = Path(__file__).parents[1]
spec = importlib.util.spec_from_file_location("migrate_once", REPO / "scripts" / "migrate_once.py")
mig = importlib.util.module_from_spec(spec)
sys.modules["migrate_once"] = mig
spec.loader.exec_module(mig)

BODY = "\n## Intro\n\nHello there.\n\n[pause 2s]\n\nSecond paragraph of speech.\n\n## More\n\nThird bit.\n"


def sha16(*parts):  # the legacy sha: independent copy for authoring the old layout
    import hashlib
    h = hashlib.sha256()
    for p in parts:
        h.update(p if isinstance(p, bytes) else p.encode())
        h.update(b"\0")
    return h.hexdigest()[:16]


def make_legacy(root: Path, series: str, sdir: str, slug: str, *, hash_kind: str, edit_script: bool = False):
    """One lesson in the old layout: notes, script with notes_hash, chunks, MP3 and its stamp."""
    cfg = yaml.safe_load((root / "podcast.yaml").read_text())
    notes = root / "lessons" / sdir / f"{slug}.md"
    notes.parent.mkdir(parents=True, exist_ok=True)
    notes.write_text(f'---\ntitle: "T {slug}"\nseries: {series}\nepisode: 1\n---\n\nNotes {slug}.\n')
    if hash_kind == "whole":
        nh = sha16(notes.read_text())
    else:
        keys = {k: None for k in mig.LEGACY_SCRIPT_KEYS}
        keys.update(title=f"T {slug}", series=series, episode=1)
        nh = sha16(yaml.safe_dump(keys, sort_keys=True), f"\nNotes {slug}.\n")
    script = notes.with_name(slug + ".script.md")
    script.write_text(f"---\nnotes_hash: {nh}\n---\n{BODY}")
    voice = (root / "voices" / "v1.wav").read_bytes()
    ref_text = (root / "voices" / "v1.txt").read_text().strip()
    tts = cfg["tts"]
    slugged = series.lower()
    build = root / "build" / slugged / slug
    (build / "chunks").mkdir(parents=True)
    sections, _ = parse_script(script.read_text(), 450)
    for sec in sections:
        for seg in sec.segments:
            if seg.kind == "speech":
                text = apply_pronunciations(seg.text, {})
                key = sha16(tts["model"], voice, ref_text, text, str(tts["temperature"]), str(tts["seed"]))
                (build / "chunks" / f"{key}.wav").write_bytes(b"wav " + text.encode())
                (build / "chunks" / f"{key}.json").write_text(json.dumps({"text": text, "wer": 0.0}))
    stamp = sha16(script.read_text(), voice, yaml.safe_dump(tts, sort_keys=True),
                  yaml.safe_dump(cfg["audio"], sort_keys=True), yaml.safe_dump({}, sort_keys=True),
                  f"T {slug}", series)
    mp3 = root / "episodes" / slugged / f"{slug}.mp3"
    mp3.parent.mkdir(parents=True, exist_ok=True)
    mp3.write_bytes(b"mp3 " + slug.encode())
    (build / "rendered.hash").write_text(stamp)
    if edit_script:  # edited by hand after the render: the stamp no longer matches
        script.write_text(script.read_text().replace("Hello there.", "Hello again."))


@pytest.fixture
def old(tmp_path):
    (tmp_path / "voices").mkdir()
    (tmp_path / "voices" / "v1.wav").write_bytes(b"wav-one")
    (tmp_path / "voices" / "v1.txt").write_text("Reference text.\n")
    cfg = yaml.safe_load((REPO / "podcast.yaml").read_text())
    cfg["voice"] = "v1"
    (tmp_path / "podcast.yaml").write_text(yaml.safe_dump(cfg))
    (tmp_path / "pronunciations.yaml").write_text("{}\n")
    make_legacy(tmp_path, "Elasticsearch", "es", "01-a", hash_kind="whole")
    make_legacy(tmp_path, "Elasticsearch", "es", "02-b", hash_kind="keys", edit_script=True)
    make_legacy(tmp_path, "Kafka", "kafka", "01-c", hash_kind="whole")
    return tmp_path


def snapshot(root: Path) -> dict[str, bytes]:
    return {str(p.relative_to(root)): p.read_bytes() for p in sorted(root.rglob("*")) if p.is_file()}


def legacy_files(root: Path) -> dict[str, bytes]:
    return {k: v for k, v in snapshot(root).items() if k.startswith(("build/", "episodes/"))}


def status(root: Path, monkeypatch) -> dict[str, dict]:
    monkeypatch.chdir(root)
    res = runner.invoke(app, ["status", "--json"])
    assert res.exit_code == 0, res.output
    return {r["id"]: r for r in json.loads(res.stdout)}


def test_dry_run_writes_nothing_and_prints_verdicts(old, capsys):
    before = snapshot(old)
    assert mig.main(["--root", str(old)]) == 0
    out = capsys.readouterr().out
    assert snapshot(old) == before
    for needle in ("elasticsearch-01-a", "kafka-01-c", "write into notes", "write {id, inputs, body_sha}",
                   "old stamp matched", "old stamp differs or cannot be rechecked", "to copy", "dry run"):
        assert needle in out


def test_apply_gives_the_expected_verdicts(old, monkeypatch):
    legacy = legacy_files(old)
    assert mig.main(["--root", str(old), "--apply"]) == 0
    rows = status(old, monkeypatch)
    assert rows["elasticsearch-01-a"]["state"] == "done"
    assert rows["kafka-01-c"]["state"] == "done"
    assert rows["elasticsearch-02-b"]["state"] == "audio-outdated"
    assert rows["elasticsearch-01-a"]["chunks_to_synthesize"] is None  # done: nothing to synthesize
    assert rows["elasticsearch-02-b"]["chunks_to_synthesize"] == 1  # only the hand-edited sentence
    for slug, sdir in (("01-a", "es"), ("02-b", "es"), ("01-c", "kafka")):
        les = Lesson.load(old / "lessons" / sdir / f"{slug}.md")
        meta = mig.split_frontmatter(les.sibling_script.read_text())[0]
        assert set(meta) == {"id", "inputs", "body_sha"} and meta["id"] == les.id
        assert meta["inputs"] == les.script_inputs
        mp3 = audio_path(les, plan(les))
        assert mp3.exists() == (slug != "02-b")
        if mp3.exists():
            assert mp3.read_bytes() == legacy[f"episodes/{les.series.lower()}/{slug}.mp3"]
        keys = {s.key for s in plan(les).chunks}
        if slug == "02-b":
            keys = {s.key for s in plan(les).chunks if s.text != "Hello again."}
        assert keys and all((chunk_cache_dir(old) / f"{k}.wav").exists() and (chunk_cache_dir(old) / f"{k}.json").exists()
                            for k in keys)
    stale = old / "episodes" / "elasticsearch-02-b.000000000000.mp3"
    assert stale.read_bytes() == legacy["episodes/elasticsearch/02-b.mp3"]
    assert len(list(chunk_cache_dir(old).glob("*.wav"))) == 3  # three distinct texts, shared by all lessons


def test_second_apply_changes_nothing(old):
    assert mig.main(["--root", str(old), "--apply"]) == 0
    after = snapshot(old)
    assert mig.main(["--root", str(old), "--apply"]) == 0
    assert snapshot(old) == after


def test_interrupted_apply_reaches_the_same_final_state(old, tmp_path_factory):
    full = tmp_path_factory.mktemp("full")
    shutil.copytree(old, full, dirs_exist_ok=True)
    assert mig.main(["--root", str(full), "--apply"]) == 0
    verdicts, _ = mig.compute(old)
    mig.write_ids(verdicts)  # interrupted right after the ids
    assert any("id: " in p.read_text() for p in (old / "lessons").rglob("*.md"))
    assert mig.main(["--root", str(old), "--apply"]) == 0
    assert snapshot(old) == snapshot(full)


def test_interrupted_after_chunks_and_mp3s_reaches_the_same_final_state(old, tmp_path_factory):
    full = tmp_path_factory.mktemp("full2")
    shutil.copytree(old, full, dirs_exist_ok=True)
    assert mig.main(["--root", str(full), "--apply"]) == 0
    verdicts, _ = mig.compute(old)
    mig.write_ids(verdicts)
    mig.copy_chunks(verdicts)
    mig.copy_mp3s(verdicts)  # interrupted before the scripts
    assert mig.main(["--root", str(old), "--apply"]) == 0
    assert snapshot(old) == snapshot(full)


def test_nothing_is_moved_or_deleted(old):
    legacy = legacy_files(old)
    notes_before = {k: v for k, v in snapshot(old).items() if k.startswith("lessons/")}
    assert mig.main(["--root", str(old), "--apply"]) == 0
    now = snapshot(old)
    assert all(now[k] == v for k, v in legacy.items())
    assert set(notes_before) <= set(now)
    for k, v in notes_before.items():  # notes only gain the id line
        if not k.endswith(".script.md"):
            assert now[k].replace(b"id: " + now[k].split(b"\n")[1][4:] + b"\n", b"", 1) == v


def test_duplicate_ids_block_apply(old):
    notes = old / "lessons" / "es" / "02-b.md"
    notes.write_text(notes.read_text().replace("title:", "id: elasticsearch-01-a\ntitle:", 1))
    before = snapshot(old)
    assert mig.main(["--root", str(old), "--apply"]) == 1
    assert snapshot(old) == before


def test_failure_while_copying_mp3s_leaves_scripts_unwritten_and_rerun_recovers(old, tmp_path_factory, monkeypatch):
    full = tmp_path_factory.mktemp("full3")
    shutil.copytree(old, full, dirs_exist_ok=True)
    assert mig.main(["--root", str(full), "--apply"]) == 0

    def boom(verdicts):
        raise OSError("disk full")

    with monkeypatch.context() as m:
        m.setattr(mig, "copy_mp3s", boom)
        with pytest.raises(OSError):
            mig.main(["--root", str(old), "--apply"])
    assert all("notes_hash" in p.read_text() for p in (old / "lessons").rglob("*.script.md"))
    assert mig.main(["--root", str(old), "--apply"]) == 0
    assert snapshot(old) == snapshot(full)


def test_apply_reports_the_verdicts_computed_before_any_write(old, capsys):
    assert mig.main(["--root", str(old), "--apply"]) == 0
    out = capsys.readouterr().out
    assert out.count("write into notes") == 3 and "already in notes" not in out
    assert out.count("write {id, inputs, body_sha}") == 3


def test_apply_interrupted_between_script_writes_reaches_the_same_final_state(old, tmp_path_factory, monkeypatch):
    full = tmp_path_factory.mktemp("full4")
    shutil.copytree(old, full, dirs_exist_ok=True)
    assert mig.main(["--root", str(full), "--apply"]) == 0
    real = mig.write_scripts
    calls = []

    def one_script_then_die(verdicts):
        for v in verdicts:
            if v.script == "write":
                calls.append(v.lesson.slug)
                if len(calls) == 2:
                    raise OSError("killed")
                v.lesson.sibling_script.write_text(v.new_script)

    with monkeypatch.context() as m:
        m.setattr(mig, "write_scripts", one_script_then_die)
        with pytest.raises(OSError):
            mig.main(["--root", str(old), "--apply"])
    scripts = sorted(old.glob("lessons/*/*.script.md"))
    assert sum("notes_hash" in p.read_text() for p in scripts) == 2  # one migrated, two still legacy
    assert mig.main(["--root", str(old), "--apply"]) == 0
    assert snapshot(old) == snapshot(full)
    assert real is mig.write_scripts


def test_id_already_added_to_a_legacy_script_does_not_unmatch_its_mp3(old):
    script = old / "lessons" / "kafka" / "01-c.script.md"
    script.write_text(script.read_text().replace("---\n", "---\nid: kafka-01-c\n", 1))
    assert mig.main(["--root", str(old), "--apply"]) == 0
    les = Lesson.load(old / "lessons" / "kafka" / "01-c.md")
    assert audio_path(les, plan(les)).exists()
