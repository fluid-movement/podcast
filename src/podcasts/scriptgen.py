"""Notes -> spoken script, written by Claude Code in headless mode (`claude -p`)."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import yaml

from .project import DEFAULT_AUDIENCE, DEFAULT_LENGTH, Lesson, parse_script, script_state, sha


def build_brief(lesson: Lesson) -> str:
    s = lesson.config.get("script", {})
    lines = [
        f"Audience: {s.get('audience', DEFAULT_AUDIENCE)}",
        f"Target length: {s.get('length', DEFAULT_LENGTH)}",
    ]
    if lesson.meta.get("prompt"):
        lines += ["", "Specific instructions for this lesson:", str(lesson.meta["prompt"]).strip()]
    lines += ["", "Lesson notes:", "<notes>", lesson.body.strip(), "</notes>", "",
              "Write the spoken script now, following the output format exactly."]
    return "\n".join(lines)


class HandEdited(RuntimeError):
    pass


def generate_script(lesson: Lesson, log=print, force: bool = False) -> str:
    """Write the lesson's script. A script whose body differs from its body_sha was edited by hand:
    refuse unless `force`, and then keep the old file as <name>.script.md.prev."""
    path = lesson.script_path
    if path.exists() and not force and script_state(lesson)[1]:
        raise HandEdited(f"{path.name} was edited by hand; --force rewrites it and keeps the old file as "
                         f"{path.name}.prev")
    lesson.key  # no id: refuse before spending a generation
    claude = shutil.which("claude")
    if not claude:
        raise RuntimeError("`claude` CLI not found on PATH; it writes the scripts")
    prompt_file = lesson.root / "prompts" / "script_writer.md"
    cmd = [claude, "-p", "--tools", "", "--no-session-persistence",
           "--system-prompt-file", str(prompt_file), "--output-format", "text"]
    model = lesson.config.get("script", {}).get("model")
    if model:
        cmd += ["--model", str(model)]
    brief = build_brief(lesson)
    max_chars = lesson.config["tts"].get("max_chunk_chars", 450)

    for attempt in (1, 2):
        log(f"writing script with claude (attempt {attempt})…")
        res = subprocess.run(cmd, input=brief, capture_output=True, text=True, cwd=lesson.root)
        if res.returncode != 0:
            raise RuntimeError(f"claude failed: {res.stderr.strip() or res.stdout.strip()}")
        body = _strip_fences(res.stdout.strip())
        _, problems = parse_script(body, max_chars)
        if not problems:
            break
        if attempt == 2:
            continue  # falls through to the for-else error below
        log("script had format problems, asking for a fix: " + "; ".join(problems[:5]))
        brief = (build_brief(lesson) + "\n\nYour previous attempt broke these format rules:\n- "
                 + "\n- ".join(problems) + "\n\nPrevious attempt:\n<attempt>\n" + body + "\n</attempt>\n"
                 "Output the corrected full script only.")
    else:
        raise RuntimeError("script still breaks the format after a retry: " + "; ".join(problems))

    front = {"id": lesson.id, "inputs": lesson.script_inputs, "body_sha": sha(body.strip()),
             "writer": lesson.script_writer}
    text = "---\n" + yaml.safe_dump(front, sort_keys=False) + "---\n\n" + body + "\n"
    if path.exists():
        _write_atomic(path.with_name(path.name + ".prev"), path.read_text())
    _write_atomic(path, text)
    return text


def _write_atomic(path: Path, text: str) -> None:
    """Temp file, then rename: a crash mid-write leaves no partial file under the real name."""
    tmp = path.with_name(path.name + ".tmp")  # not *.script.md: nothing plans from it
    tmp.write_text(text)
    tmp.replace(path)


def _strip_fences(s: str) -> str:
    if s.startswith("```"):
        s = s.split("\n", 1)[1] if "\n" in s else ""
        if s.rstrip().endswith("```"):
            s = s.rstrip()[:-3]
    return s.strip()
