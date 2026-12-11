#!/usr/bin/env python3
"""Zero-dependency generic mandate checker for Dark Factory Hackathon.

Validates that every seat mandate file:
1. Contains the four exact required sections (non-empty, with bullets in 'Says no when'):
   - ## Owns
   - ## Picks up work
   - ## Passes work on
   - ## Says no when
2. Contains NO task-specific details that risk disqualification:
   - endpoint paths (e.g. /v1/orders/{id}, /api/users)
   - HTTP status codes (e.g. HTTP 500, 404 error, status 422)
   - backticked field/identifier names (e.g. `order_total`, `user_id`)
   - superlatives (e.g. best, fastest, cleanest, most, optimal)
   - hardcoded credentials / API keys

Usage:
  python3 scripts/check_mandate.py mandates/*.md
"""

from __future__ import annotations

import pathlib
import re
import sys

REQUIRED_HEADINGS = (
    "## Owns",
    "## Picks up work",
    "## Passes work on",
    "## Says no when",
)

ENDPOINT_RE = re.compile(
    r"(?<!https:)(?<!http:)(?<![A-Za-z0-9._-])/(?:v\d+|api|health|metrics|auth|users|orders|items|tasks|jobs|webhooks|graphql|[a-z][a-z0-9_-]*/[a-z0-9_{}-]+)"
)
PATH_PARAM_RE = re.compile(r"\{[a-zA-Z_][a-zA-Z0-9_]*\}")
HTTP_STATUS_RE = re.compile(
    r"\b(?:HTTP\s*[1-5]\d{2}|[45]\d{2}\s+error|status(?:\s+code)?\s+[1-5]\d{2})\b",
    re.IGNORECASE,
)
BACKTICK_CODE_RE = re.compile(r"`[^`\n]+`")
SUPERLATIVE_RE = re.compile(
    r"\b(?:best|worst|fastest|slowest|cleanest|highest|lowest|most|least|greatest|smallest|largest|strongest|weakest|simplest|perfect|ultimate|optimal|finest)\b",
    re.IGNORECASE,
)
SECRET_RE = re.compile(
    r"(?:sk-[A-Za-z0-9]{16,}|AIza[0-9A-Za-z_-]{20,}|ghp_[A-Za-z0-9]{20,}|Bearer\s+[A-Za-z0-9._-]{16,})"
)


def check_file(path: pathlib.Path) -> list[str]:
    findings: list[str] = []
    if not path.is_file():
        return [f"{path}:0: missing_file: file does not exist"]

    text = path.read_text(encoding="utf-8")
    lines = text.splitlines()

    # Check exact required headings and non-empty bodies
    heading_positions: dict[str, int] = {}
    for idx, line in enumerate(lines, start=1):
        stripped = line.strip()
        if stripped in REQUIRED_HEADINGS:
            heading_positions[stripped] = idx

    for heading in REQUIRED_HEADINGS:
        if heading not in heading_positions:
            findings.append(f"{path}:1: missing_section: required heading '{heading}' not found")

    # Verify each present section has actual content (and '## Says no when' has >= 1 bullet)
    sorted_heads = sorted(heading_positions.items(), key=lambda kv: kv[1])
    for i, (heading, start_line) in enumerate(sorted_heads):
        end_line = sorted_heads[i + 1][1] - 1 if i + 1 < len(sorted_heads) else len(lines)
        body = [l.strip() for l in lines[start_line:end_line] if l.strip()]
        if not body:
            findings.append(f"{path}:{start_line}: empty_section: '{heading}' has no content")
        elif heading == "## Says no when" and not any(l.startswith("- ") for l in body):
            findings.append(
                f"{path}:{start_line}: missing_bullets: '## Says no when' must list explicit '- ' stop conditions"
            )

    # Scan every line for task-specific leaks
    for lineno, line in enumerate(lines, start=1):
        for m in ENDPOINT_RE.finditer(line):
            findings.append(f"{path}:{lineno}: endpoint_path: {m.group(0)!r}")
        for m in PATH_PARAM_RE.finditer(line):
            findings.append(f"{path}:{lineno}: path_parameter: {m.group(0)!r}")
        for m in HTTP_STATUS_RE.finditer(line):
            findings.append(f"{path}:{lineno}: http_status_code: {m.group(0)!r}")
        for m in BACKTICK_CODE_RE.finditer(line):
            findings.append(f"{path}:{lineno}: backticked_identifier: {m.group(0)!r}")
        for m in SUPERLATIVE_RE.finditer(line):
            findings.append(f"{path}:{lineno}: superlative: {m.group(0)!r}")
        for m in SECRET_RE.finditer(line):
            findings.append(f"{path}:{lineno}: secret_leak: redacted match")

    return findings


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print("Usage: python3 scripts/check_mandate.py <mandate.md> [...]", file=sys.stderr)
        return 2

    all_findings: list[str] = []
    files = [pathlib.Path(p) for p in argv[1:]]
    for f in files:
        all_findings.extend(check_file(f))

    for item in all_findings:
        print(item)
    print(f"checked {len(files)} files, {len(all_findings)} findings")
    return 1 if all_findings else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
