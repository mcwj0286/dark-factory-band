#!/usr/bin/env python3
"""Deterministic BAND Desktop room exporter with pagination & secret redaction.

Exports the complete chronological message history of a BAND room into both:
  - <out-dir>/<prefix>-room.json       (full structured JSON + metadata + summary)
  - <out-dir>/<prefix>-transcript.md   (clean judge-readable Markdown transcript)

Works transparently both inside the BAND Desktop container (native `band` CLI)
and from the host machine (auto-falls back to `docker exec <container> band`).

Zero external dependencies (Python 3 stdlib only).
"""

from __future__ import annotations

import argparse
import collections
import datetime as dt
import json
import pathlib
import re
import shutil
import subprocess
import sys
from typing import Any

# Secret patterns to redact recursively across exported payloads.
# Carefully scoped to avoid clobbering legitimate UUIDs or short field names.
SECRET_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("openai_or_sk_key", re.compile(r"\bsk-[A-Za-z0-9_-]{16,}\b")),
    ("google_api_key", re.compile(r"\bAIza[0-9A-Za-z_-]{20,}\b")),
    ("github_classic_pat", re.compile(r"\bghp_[A-Za-z0-9]{20,}\b")),
    ("github_fine_pat", re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}\b")),
    ("bearer_token", re.compile(r"\bBearer\s+[A-Za-z0-9._-]{16,}\b")),
    (
        "kv_secret",
        re.compile(
            r"""(?i)\b(api[_-]?key|secret|access[_-]?token|refresh[_-]?token|password)\s*([:=])\s*(["']?)([A-Za-z0-9._+/=-]{16,})(\3)"""
        ),
    ),
]

UUID_RE = re.compile(
    r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$"
)


def redact_text(text: str) -> tuple[str, int]:
    """Redact known secret patterns from text; return (redacted_text, hit_count)."""
    if not text:
        return text, 0

    hits = 0
    out = text

    for name, pattern in SECRET_PATTERNS:
        if name == "kv_secret":
            def _kv_sub(match: re.Match[str]) -> str:
                nonlocal hits
                val = match.group(4)
                # Preserve normal UUIDs (e.g. Band room/agent IDs)
                if UUID_RE.match(val):
                    return match.group(0)
                hits += 1
                return f"{match.group(1)}{match.group(2)}{match.group(3)}[REDACTED:{name}]{match.group(5)}"

            out = pattern.sub(_kv_sub, out)
        else:
            def _simple_sub(match: re.Match[str], _name: str = name) -> str:
                nonlocal hits
                hits += 1
                if _name == "bearer_token":
                    return "Bearer [REDACTED:bearer_token]"
                return f"[REDACTED:{_name}]"

            out = pattern.sub(_simple_sub, out)

    return out, hits


def redact_obj(obj: Any) -> tuple[Any, int]:
    """Recursively redact strings inside JSON-compatible Python objects."""
    if isinstance(obj, str):
        return redact_text(obj)
    if isinstance(obj, list):
        total = 0
        new_list = []
        for item in obj:
            red, c = redact_obj(item)
            total += c
            new_list.append(red)
        return new_list, total
    if isinstance(obj, dict):
        total = 0
        new_dict = {}
        for k, v in obj.items():
            red, c = redact_obj(v)
            total += c
            new_dict[k] = red
        return new_dict, total
    return obj, 0


def resolve_band_cmd(docker_container: str) -> tuple[str, str]:
    """Return ('local', band_path) or ('docker', container_name)."""
    local_band = shutil.which("band")
    if local_band:
        try:
            res = subprocess.run(
                [local_band, "--version"],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                timeout=5,
                check=False,
            )
            if res.returncode == 0:
                return ("local", local_band)
        except (OSError, subprocess.SubprocessError):
            pass

    docker_bin = shutil.which("docker")
    if not docker_bin:
        raise RuntimeError(
            "Neither a runnable local `band` CLI nor `docker` was found in PATH."
        )
    res = subprocess.run(
        [
            docker_bin,
            "exec",
            docker_container,
            "python3",
            "-c",
            "import subprocess, sys; sys.exit(subprocess.call(sys.argv[1:]))",
            "band",
            "--version",
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        timeout=10,
        check=False,
    )
    if res.returncode != 0:
        raise RuntimeError(
            f"Failed to invoke `band` inside container '{docker_container}': {res.stderr.strip()}"
        )
    return ("docker", docker_container)


def run_band(band_target: tuple[str, str], args: list[str], timeout: int = 30) -> str:
    mode, target = band_target
    if mode == "local":
        cmd = [target, *args]
    else:
        # Run `band` as a child of `python3` inside the container PID namespace so
        # `jamd` sees a valid in-container parent PID and arguments need no shell escaping.
        cmd = [
            "docker",
            "exec",
            target,
            "python3",
            "-c",
            "import subprocess, sys; sys.exit(subprocess.call(sys.argv[1:]))",
            "band",
            *args,
        ]
    res = subprocess.run(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        timeout=timeout,
        check=False,
    )
    if res.returncode != 0:
        raise RuntimeError(
            f"Command failed ({res.returncode}): {' '.join(cmd)}\n{res.stderr.strip()}"
        )
    return res.stdout


def parse_iso_ts(ts: str | None) -> dt.datetime | None:
    if not ts:
        return None
    try:
        return dt.datetime.fromisoformat(ts.replace("Z", "+00:00"))
    except ValueError:
        return None


def fetch_all_messages(
    base_cmd: tuple[str, str], chat_id: str, max_pages: int = 200
) -> tuple[list[dict[str, Any]], int]:
    """Fetch all paginated messages for chat_id, deduplicated & chronologically sorted."""
    seen_cursors: set[str] = set()
    by_id: dict[str, dict[str, Any]] = {}
    pages_fetched = 0
    cursor: str | None = None

    while pages_fetched < max_pages:
        cmd_args = ["room", "messages", chat_id, "--json"]
        if cursor:
            cmd_args.extend(["--cursor", cursor])
        raw = run_band(base_cmd, cmd_args, timeout=45)
        data = json.loads(raw)
        pages_fetched += 1

        messages = data.get("messages") or []
        for msg in messages:
            mid = msg.get("id")
            if mid:
                by_id[mid] = msg

        has_more = bool(data.get("has_more"))
        next_cursor = data.get("next_cursor")
        if not has_more or not next_cursor or next_cursor in seen_cursors:
            break
        seen_cursors.add(next_cursor)
        cursor = next_cursor

    ordered = sorted(
        by_id.values(),
        key=lambda m: (str(m.get("inserted_at") or ""), str(m.get("id") or "")),
    )
    return ordered, pages_fetched


def fetch_participants(base_cmd: tuple[str, str], chat_id: str) -> list[str]:
    try:
        out = run_band(base_cmd, ["room", "participants", chat_id], timeout=20)
        return [line.strip() for line in out.splitlines() if line.strip()]
    except RuntimeError:
        return []


def compute_summary(
    messages: list[dict[str, Any]], pages_fetched: int, secrets_redacted: int
) -> dict[str, Any]:
    counts_by_type: dict[str, int] = collections.Counter()
    counts_by_sender: dict[str, int] = collections.Counter()
    human_text_indices: list[int] = []

    for idx, m in enumerate(messages):
        mtype = str(m.get("message_type") or "unknown")
        sender = str(m.get("sender_name") or m.get("sender_id") or "unknown")
        sender_type = str(m.get("sender_type") or "")
        counts_by_type[mtype] += 1
        counts_by_sender[sender] += 1
        if sender_type.lower() == "user" and mtype == "text":
            human_text_indices.append(idx)

    started_at = messages[0].get("inserted_at") if messages else None
    ended_at = messages[-1].get("inserted_at") if messages else None
    t0 = parse_iso_ts(started_at)
    t1 = parse_iso_ts(ended_at)
    duration_seconds = round((t1 - t0).total_seconds(), 2) if (t0 and t1) else 0.0

    # First human text message is the job brief; any subsequent User text counts as steering.
    human_total = len(human_text_indices)
    human_after_job = max(0, human_total - 1) if human_total > 0 else 0

    return {
        "total_messages": len(messages),
        "pages_fetched": pages_fetched,
        "counts_by_type": dict(counts_by_type),
        "counts_by_sender": dict(counts_by_sender),
        "started_at": started_at,
        "ended_at": ended_at,
        "duration_seconds": duration_seconds,
        "human_text_messages_total": human_total,
        "human_messages_after_job_post": human_after_job,
        "secrets_redacted": secrets_redacted,
    }


def render_markdown(
    chat_id: str,
    participants: list[str],
    summary: dict[str, Any],
    messages: list[dict[str, Any]],
    include_tools: bool = False,
) -> str:
    lines: list[str] = [
        f"# BAND Room Export — `{chat_id}`",
        "",
        "## Run Summary",
        "",
        f"- **Chat ID:** `{chat_id}`",
        f"- **Started (UTC):** `{summary['started_at']}`",
        f"- **Ended (UTC):** `{summary['ended_at']}`",
        f"- **Duration:** `{summary['duration_seconds']}s`",
        f"- **Total Messages:** `{summary['total_messages']}` (`{summary['pages_fetched']}` pages)",
        f"- **Human Text Messages Total:** `{summary['human_text_messages_total']}`",
        f"- **Human Messages After Job Post (Zero-Steering Check):** `{summary['human_messages_after_job_post']}`",
        f"- **Secrets Redacted:** `{summary['secrets_redacted']}`",
        "",
    ]

    if participants:
        lines.append("## Participants")
        lines.append("")
        for p in participants:
            lines.append(f"- {p}")
        lines.append("")

    lines.append("## Message Counts by Sender")
    lines.append("")
    for sender, count in sorted(
        summary["counts_by_sender"].items(), key=lambda kv: (-kv[1], kv[0])
    ):
        lines.append(f"- **{sender}:** `{count}`")
    lines.append("")

    lines.append("## Chronological Transcript")
    lines.append("")

    allowed_types = {"text", "system"}
    if include_tools:
        allowed_types.update({"tool_call", "tool_result", "error"})

    shown = 0
    for m in messages:
        mtype = str(m.get("message_type") or "")
        if mtype not in allowed_types:
            continue
        ts = m.get("inserted_at") or ""
        sender = m.get("sender_name") or "Unknown"
        stype = m.get("sender_type") or ""
        content = str(m.get("content") or "").strip()
        if mtype in {"tool_call", "tool_result"} and len(content) > 600:
            content = content[:600] + "\n... [truncated in Markdown; see JSON export]"
        lines.append(f"### [{ts}] {sender} ({stype} · `{mtype}`)")
        lines.append("")
        lines.append(content if content else "_(empty)_")
        lines.append("")
        shown += 1

    if shown == 0:
        lines.append("_(No matching messages to display.)_")
        lines.append("")

    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Export a full BAND Desktop room transcript with secret redaction."
    )
    parser.add_argument("--chat-id", required=True, help="BAND room UUID to export")
    parser.add_argument(
        "--out-dir",
        default="room-export",
        help="Destination directory (default: room-export)",
    )
    parser.add_argument(
        "--prefix",
        default=None,
        help="Output filename prefix (default: band-room-<first8>)",
    )
    parser.add_argument(
        "--docker-container",
        default="band-desktop-gui",
        help="Fallback Docker container running BAND (default: band-desktop-gui)",
    )
    parser.add_argument(
        "--max-pages",
        type=int,
        default=200,
        help="Maximum pagination pages to fetch (default: 200)",
    )
    parser.add_argument(
        "--include-tools",
        action="store_true",
        help="Include tool_call/tool_result/error events in Markdown transcript",
    )
    parser.add_argument(
        "--fail-on-secret",
        action="store_true",
        help="Exit with code 2 if any secret pattern was detected and redacted",
    )
    args = parser.parse_args(argv)

    base_cmd = resolve_band_cmd(args.docker_container)
    messages, pages_fetched = fetch_all_messages(
        base_cmd, args.chat_id, max_pages=args.max_pages
    )
    participants = fetch_participants(base_cmd, args.chat_id)

    redacted_messages, msg_hits = redact_obj(messages)
    redacted_participants, part_hits = redact_obj(participants)
    total_secret_hits = msg_hits + part_hits

    summary = compute_summary(redacted_messages, pages_fetched, total_secret_hits)

    payload = {
        "exported_at_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
        "chat_id": args.chat_id,
        "participants": redacted_participants,
        "summary": summary,
        "messages": redacted_messages,
    }

    out_dir = pathlib.Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    prefix = args.prefix or f"band-room-{args.chat_id[:8]}"
    json_path = out_dir / f"{prefix}-room.json"
    md_path = out_dir / f"{prefix}-transcript.md"

    json_path.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    md_text = render_markdown(
        args.chat_id,
        redacted_participants,
        summary,
        redacted_messages,
        include_tools=args.include_tools,
    )
    md_path.write_text(md_text, encoding="utf-8")

    print(
        json.dumps(
            {
                "json_path": str(json_path),
                "md_path": str(md_path),
                "summary": summary,
            },
            indent=2,
        )
    )

    if args.fail_on_secret and total_secret_hits > 0:
        print(
            f"[FAIL] Detected and redacted {total_secret_hits} secret(s); failing due to --fail-on-secret.",
            file=sys.stderr,
        )
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
