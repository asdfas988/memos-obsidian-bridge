from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable

from .db import MemoryStore
from .obsidian import ingest_obsidian, parse_frontmatter
from .text import make_summary, tokenize
from .utils import content_hash, parse_tags, stable_id

MEMORY_DIRS = [
    "inbox",
    "traces",
    "policies",
    "skills",
    "world-models",
    "feedback",
    "archive",
    "templates",
]

STOP_TAGS = {
    "agent-memory",
    "obsidian",
    "index",
    "template",
    "manual",
    "trace",
    "policy",
    "skill",
    "world-model",
    "feedback",
    "codex",
    "claude",
    "task",
}


@dataclass(frozen=True)
class TraceWriteResult:
    path: Path
    memory_id: str


@dataclass(frozen=True)
class EvolveResult:
    traces_seen: int
    policies_written: int
    skills_written: int
    files: list[Path]

    def as_dict(self) -> dict[str, Any]:
        return {
            "traces_seen": self.traces_seen,
            "policies_written": self.policies_written,
            "skills_written": self.skills_written,
            "files": [str(path) for path in self.files],
        }


def ensure_agent_memory_layout(vault: Path) -> None:
    vault.mkdir(parents=True, exist_ok=True)
    for directory in MEMORY_DIRS:
        vault.joinpath(directory).mkdir(parents=True, exist_ok=True)


def write_trace(
    store: MemoryStore,
    vault: Path,
    *,
    task: str,
    agent: str = "agent",
    outcome: str = "success",
    problem: str = "",
    action: str = "",
    result: str = "",
    verification: str = "",
    lessons: str = "",
    tags: Iterable[str] | None = None,
    source: str = "local",
    status: str = "active",
) -> TraceWriteResult:
    ensure_agent_memory_layout(vault)
    now = datetime.now()
    date = now.strftime("%Y-%m-%d")
    stamp = now.strftime("%Y-%m-%d-%H%M")
    title = task.strip() or "Untitled task"
    slug = slugify(title)
    path = unique_path(vault / "traces", f"{stamp}-{slug}.md")
    clean_tags = parse_tags(["agent-memory", "trace", agent, *(tags or [])])
    summary = make_summary(" ".join([problem, action, result, lessons]).strip() or title, 180)
    body = "\n\n".join(
        [
            f"# {title}",
            "## Problem\n\n" + (problem.strip() or task.strip()),
            "## Action\n\n" + (action.strip() or "(not recorded)"),
            "## Result\n\n" + (result.strip() or "(not recorded)"),
            "## Verification\n\n" + (verification.strip() or "(not recorded)"),
            "## Lessons\n\n" + (lessons.strip() or "(not recorded)"),
        ]
    )
    frontmatter = {
        "title": title,
        "type": "trace",
        "tags": clean_tags,
        "created": date,
        "updated": date,
        "status": status,
        "summary": summary,
        "source": source,
        "confidence": 0.75 if outcome == "success" else 0.55,
        "task": task,
        "agent": agent,
        "outcome": outcome,
        "verification": verification or "not recorded",
        "related": [],
    }
    path.write_text(render_markdown(frontmatter, body), encoding="utf-8")
    memory_id = store.upsert_memory(
        kind="trace",
        title=title,
        summary=summary,
        body=body,
        source=str(path),
        source_type="agent_memory",
        tags=clean_tags,
        memory_id=stable_id("trace", str(path.resolve())),
        importance=0.4 if outcome == "success" else 0.2,
        confidence=float(frontmatter["confidence"]),
        status="active",
    )
    return TraceWriteResult(path=path, memory_id=memory_id)


def evolve_agent_memory(
    store: MemoryStore,
    vault: Path,
    *,
    min_support: int = 2,
    skill_support: int = 3,
) -> EvolveResult:
    ensure_agent_memory_layout(vault)
    traces = load_trace_files(vault)
    groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for trace in traces:
        key = trace_group_key(trace)
        if key:
            groups[key].append(trace)

    files: list[Path] = []
    policies_written = 0
    skills_written = 0
    for key, items in sorted(groups.items(), key=lambda item: (-len(item[1]), item[0])):
        if len(items) < min_support:
            continue
        policy_path = write_policy_from_group(store, vault, key, items)
        policies_written += 1
        files.append(policy_path)
        if len(items) >= skill_support:
            skill_path = write_skill_from_policy(store, vault, key, items, policy_path)
            skills_written += 1
            files.append(skill_path)

    update_memory_indexes(vault)
    return EvolveResult(
        traces_seen=len(traces),
        policies_written=policies_written,
        skills_written=skills_written,
        files=files,
    )


def sync_agent_memory(store: MemoryStore, vault: Path) -> dict[str, Any]:
    stats = ingest_obsidian(store, vault, replace_vault=True)
    return stats.as_dict()


def load_trace_files(vault: Path) -> list[dict[str, Any]]:
    traces: list[dict[str, Any]] = []
    for folder in ["traces", "inbox"]:
        root = vault / folder
        if not root.exists():
            continue
        for path in root.rglob("*.md"):
            if path.name.upper() == "INDEX.md":
                continue
            text = path.read_text(encoding="utf-8", errors="replace")
            frontmatter, body = parse_frontmatter(text)
            if str(frontmatter.get("type") or "").strip() != "trace":
                continue
            traces.append({"path": path, "frontmatter": frontmatter, "body": body})
    return traces


def trace_group_key(trace: dict[str, Any]) -> str:
    fm = trace["frontmatter"]
    tags = [
        tag
        for tag in parse_tags(fm.get("tags"))
        if tag not in STOP_TAGS and not tag.startswith("folder:")
    ]
    if tags:
        return tags[0]
    text = " ".join([str(fm.get("title") or ""), str(fm.get("summary") or ""), trace["body"]])
    tokens = [
        token
        for token in tokenize(text, max_tokens=80)
        if len(token) >= 3 and token not in STOP_TAGS
    ]
    return tokens[0] if tokens else ""


def write_policy_from_group(
    store: MemoryStore,
    vault: Path,
    key: str,
    traces: list[dict[str, Any]],
) -> Path:
    today = datetime.now().strftime("%Y-%m-%d")
    slug = slugify(key)
    path = vault / "policies" / f"auto-{slug}.md"
    title = f"Auto Policy: {key}"
    evidence = [relative_to_vault(item["path"], vault) for item in traces]
    lessons = extract_lessons(traces)
    trigger = f"When a task is related to {key} or repeats patterns from the evidence traces."
    procedure = build_procedure(lessons)
    boundary = "Verify live files and current user intent before applying this policy."
    summary = f"Auto-induced policy from {len(traces)} traces related to {key}."
    body = "\n\n".join(
        [
            f"# {title}",
            "## Trigger\n\n" + trigger,
            "## Procedure\n\n" + procedure,
            "## Boundary\n\n" + boundary,
            "## Evidence\n\n" + "\n".join(f"- [[../{item}]]" for item in evidence),
            "## Update Log\n\n" + f"- {today}: auto-generated from {len(traces)} trace(s).",
        ]
    )
    frontmatter = {
        "title": title,
        "type": "policy",
        "tags": ["agent-memory", "policy", "auto", key],
        "created": existing_created(path, today),
        "updated": today,
        "status": "active",
        "summary": summary,
        "source": "auto-evolve",
        "confidence": min(0.95, 0.55 + 0.1 * len(traces)),
        "trigger": trigger,
        "procedure": "See body.",
        "boundary": boundary,
        "evidence": evidence,
        "support": len(traces),
        "gain": round(min(0.8, 0.1 + 0.08 * len(traces)), 3),
    }
    path.write_text(render_markdown(frontmatter, body), encoding="utf-8")
    store.upsert_memory(
        kind="policy",
        title=title,
        summary=summary,
        body=body,
        source=str(path),
        source_type="agent_memory",
        tags=["agent-memory", "policy", "auto", key],
        memory_id=stable_id("policy", str(path.resolve())),
        importance=float(frontmatter["gain"]),
        confidence=float(frontmatter["confidence"]),
    )
    return path


def write_skill_from_policy(
    store: MemoryStore,
    vault: Path,
    key: str,
    traces: list[dict[str, Any]],
    policy_path: Path,
) -> Path:
    today = datetime.now().strftime("%Y-%m-%d")
    slug = slugify(key)
    path = vault / "skills" / f"auto-{slug}.md"
    name = f"auto-{slug}"
    title = f"Auto Skill: {key}"
    trigger = f"Use when the task matches recurring {key} work."
    lessons = extract_lessons(traces)
    procedure = build_procedure(lessons)
    verification = "Check source files, run relevant tests or validations, and record the outcome as a trace."
    summary = f"Auto-crystallized skill from {len(traces)} traces and policy {policy_path.name}."
    evidence = [relative_to_vault(item["path"], vault) for item in traces[:8]]
    body = "\n\n".join(
        [
            f"# {title}",
            "## When To Use\n\n" + trigger,
            "## Procedure\n\n" + procedure,
            "## Verification\n\n" + verification,
            "## Failure Modes\n\n- Applying stale memory without checking current files.\n- Treating an auto-generated skill as higher authority than user instructions.",
            "## Evidence\n\n" + "\n".join(f"- [[../{item}]]" for item in evidence),
        ]
    )
    frontmatter = {
        "title": title,
        "type": "skill",
        "tags": ["agent-memory", "skill", "auto", key],
        "created": existing_created(path, today),
        "updated": today,
        "status": "candidate",
        "summary": summary,
        "source": relative_to_vault(policy_path, vault),
        "confidence": min(0.9, 0.5 + 0.08 * len(traces)),
        "trigger": trigger,
        "inputs": ["task", "workspace", "memory-context"],
        "evidence": evidence,
        "support": len(traces),
        "reliability": round(min(0.85, 0.45 + 0.08 * len(traces)), 3),
    }
    path.write_text(render_markdown(frontmatter, body), encoding="utf-8")
    store.add_skill(
        name=name,
        trigger=trigger,
        procedure=procedure,
        verification=verification,
        tags=["agent-memory", "skill", "auto", key],
        source_memory_ids=[],
        status="candidate",
        support=len(traces),
        gain=float(frontmatter["reliability"]),
    )
    return path


def extract_lessons(traces: list[dict[str, Any]]) -> list[str]:
    lessons: list[str] = []
    for trace in traces:
        body = trace["body"]
        match = re.search(r"## Lessons\s+(.*?)(?:\n## |\Z)", body, flags=re.S)
        candidate = match.group(1).strip() if match else str(trace["frontmatter"].get("summary") or "")
        if not candidate or candidate == "(not recorded)":
            candidate = str(trace["frontmatter"].get("summary") or trace["frontmatter"].get("title") or "")
        sentence = make_summary(candidate, 160)
        if sentence and sentence not in lessons:
            lessons.append(sentence)
    return lessons[:6]


def build_procedure(lessons: list[str]) -> str:
    if not lessons:
        return "1. Recall related memory.\n2. Verify current files and constraints.\n3. Execute carefully.\n4. Record the result."
    lines = ["1. Recall the relevant prior traces and constraints."]
    for i, lesson in enumerate(lessons[:4], start=2):
        lines.append(f"{i}. Apply lesson: {lesson}")
    lines.append(f"{len(lines) + 1}. Verify the result and write a follow-up trace.")
    return "\n".join(lines)


def update_memory_indexes(vault: Path) -> None:
    today = datetime.now().strftime("%Y-%m-%d")
    for folder in ["traces", "policies", "skills", "world-models", "feedback", "inbox", "archive"]:
        root = vault / folder
        if not root.exists():
            continue
        files = sorted(path for path in root.glob("*.md") if path.name.upper() != "INDEX.md")
        body = f"# {folder.title()} Index\n\n"
        if files:
            body += "\n".join(f"- [[{path.stem}]]" for path in files) + "\n"
        else:
            body += "No generated memories yet.\n"
        frontmatter = {
            "title": f"{folder.title()} Index",
            "type": "index",
            "tags": ["agent-memory", folder, "index"],
            "created": existing_created(root / "INDEX.md", today),
            "updated": today,
            "status": "active",
            "summary": f"Index for {folder}.",
            "source": "auto-index",
            "confidence": 1.0,
        }
        (root / "INDEX.md").write_text(render_markdown(frontmatter, body), encoding="utf-8")


def render_markdown(frontmatter: dict[str, Any], body: str) -> str:
    lines = ["---"]
    for key, value in frontmatter.items():
        lines.append(f"{key}: {yaml_scalar(value)}")
    lines.extend(["---", "", body.rstrip(), ""])
    return "\n".join(lines)


def yaml_scalar(value: Any) -> str:
    if isinstance(value, list):
        return "[" + ", ".join(quote_yaml(str(item)) for item in value) + "]"
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, bool):
        return "true" if value else "false"
    text = str(value)
    if text == "":
        return '""'
    if re.search(r"[:#\[\]{}]|^\s|\s$", text):
        return quote_yaml(text)
    return text


def quote_yaml(text: str) -> str:
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'


def slugify(text: str) -> str:
    ascii_slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    if ascii_slug:
        return ascii_slug[:64]
    digest = content_hash(text)[:10]
    return f"memory-{digest}"


def unique_path(folder: Path, filename: str) -> Path:
    path = folder / filename
    if not path.exists():
        return path
    stem = path.stem
    suffix = path.suffix
    for i in range(2, 1000):
        candidate = folder / f"{stem}-{i}{suffix}"
        if not candidate.exists():
            return candidate
    raise RuntimeError(f"Could not create unique file under {folder}")


def existing_created(path: Path, fallback: str) -> str:
    if not path.exists():
        return fallback
    frontmatter, _ = parse_frontmatter(path.read_text(encoding="utf-8", errors="replace"))
    return str(frontmatter.get("created") or fallback)


def relative_to_vault(path: Path, vault: Path) -> str:
    try:
        return path.relative_to(vault).as_posix()
    except ValueError:
        return str(path)
