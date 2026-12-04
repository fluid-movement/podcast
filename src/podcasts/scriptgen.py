"""Notes -> spoken script, written by Claude Code in headless mode (`claude -p`)."""

from __future__ import annotations

import shutil
import subprocess

import yaml

from .project import Lesson, parse_script


def build_brief(lesson: Lesson) -> str:
    s = lesson.config.get("script", {})
    lines = [
        f"Lesson title: {lesson.title}",
        f"Series: {lesson.series}",
        f"Audience: {s.get('audience', 'software engineer')}",
        f"Target length: {s.get('length', '15min')}",
    ]
    if lesson.meta.get("episode"):
        lines.append(f"Episode number in series: {lesson.meta['episode']}")
    if lesson.meta.get("prompt"):
        lines += ["", "Specific instructions for this lesson:", str(lesson.meta["prompt"]).strip()]
    lines += ["", "Lesson notes:", "<notes>", lesson.body.strip(), "</notes>", "",
              "Write the spoken script now, following the output format exactly."]
    return "\n".join(lines)


def generate_script(lesson: Lesson, log=print) -> str:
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

    front = {"title": lesson.title, "series": lesson.series, "notes_hash": lesson.notes_hash,
             "generated_by": "claude" + (f" ({model})" if model else "")}
    text = "---\n" + yaml.safe_dump(front, sort_keys=False) + "---\n\n" + body + "\n"
    lesson.script_path.write_text(text)
    return text


def _strip_fences(s: str) -> str:
    if s.startswith("```"):
        s = s.split("\n", 1)[1] if "\n" in s else ""
        if s.rstrip().endswith("```"):
            s = s.rstrip()[:-3]
    return s.strip()
