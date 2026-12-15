#!/usr/bin/env python3
"""Fail-closed 3-layer mandate pack switcher & BAND SHA-256 allowlist locker.

Syncs a verified generic 5-seat mandate pack across:
  1. <repo>/mandates/factory-*.md
  2. ~/.local/share/band/seat-skills/<slot>/factory-<role>-mandate/SKILL.md
  3. ~/.gemini/config/agents/df-factory-<role>/agent.md
  4. Live BAND per-seat skill source registration + `band agent skills only <sha256>`

Usage:
  python3 scripts/sync_seat_mandates.py --pack combo-a-acos
  python3 scripts/sync_seat_mandates.py --pack combo-b-scientific
  python3 scripts/sync_seat_mandates.py --pack combo-c-hybrid
"""
from __future__ import annotations

import argparse
import json
import pathlib
import shutil
import subprocess
import sys

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
KIT_ROOT = pathlib.Path("/home/johnmok/.local/share/band/buildathon-ws/starfield-buildathon-2026")
SEAT_SKILLS_ROOT = pathlib.Path("/home/johnmok/.local/share/band/seat-skills")
AGY_AGENTS_ROOT = pathlib.Path("/home/johnmok/.gemini/config/agents")
BAND_CONTAINER = "band-desktop-gui"

SEATS = [
    {
        "stem": "factory-planner",
        "display": "Factory Planner",
        "handle": "johnmok0286/factory-planner",
        "slot": "planner",
        "skill": "factory-planner-mandate",
        "agy_agent": "df-factory-planner",
        "tools": ["read_file", "run_command"],
    },
    {
        "stem": "factory-plan-reviewer",
        "display": "Factory Plan Reviewer",
        "handle": "johnmok0286/factory-plan-reviewer",
        "slot": "plan-reviewer",
        "skill": "factory-plan-reviewer-mandate",
        "agy_agent": "df-factory-plan-reviewer",
        "tools": ["read_file", "write_file", "edit_file", "run_command"],
    },
    {
        "stem": "factory-builder",
        "display": "Factory Builder",
        "handle": "johnmok0286/factory-builder",
        "slot": "builder",
        "skill": "factory-builder-mandate",
        "agy_agent": "df-factory-builder",
        "tools": ["read_file", "write_file", "edit_file", "run_command"],
    },
    {
        "stem": "factory-builder-2",
        "display": "Factory Builder 2",
        "handle": "johnmok0286/factory-builder-2",
        "slot": "builder-2",
        "skill": "factory-builder-2-mandate",
        "agy_agent": "df-factory-builder-2",
        "tools": ["read_file", "write_file", "edit_file", "run_command"],
    },
    {
        "stem": "factory-checker",
        "display": "Factory Checker",
        "handle": "johnmok0286/factory-checker",
        "slot": "checker",
        "skill": "factory-checker-mandate",
        "agy_agent": "df-factory-checker",
        "tools": ["read_file", "write_file", "edit_file", "run_command"],
    },
]


def run_band(*args: str, stdin_text: str | None = None, check: bool = True) -> subprocess.CompletedProcess[str]:
    cmd = ["docker", "exec"]
    if stdin_text is not None:
        cmd.append("-i")
    cmd += [
        BAND_CONTAINER,
        "python3", "-c",
        "import subprocess, sys; sys.exit(subprocess.call(sys.argv[1:]))",
        "band", *args,
    ]
    proc = subprocess.run(cmd, input=stdin_text, capture_output=True, text=True, check=False)
    if check and proc.returncode != 0:
        raise RuntimeError(f"band {' '.join(args)} failed (rc={proc.returncode}): {proc.stderr.strip() or proc.stdout.strip()}")
    return proc


def lint_pack(pack_dir: pathlib.Path) -> None:
    files = [pack_dir / f"{s['stem']}.md" for s in SEATS]
    for f in files:
        if not f.is_file():
            raise SystemExit(f"[FAIL] Missing mandate file: {f}")

    # 1. Local generic linter
    p1 = subprocess.run(
        [sys.executable, str(REPO_ROOT / "scripts" / "check_mandate.py"), *[str(f) for f in files]],
        capture_output=True, text=True, check=False,
    )
    print("[LINT 1/2] check_mandate.py:", p1.stdout.strip())
    if p1.returncode != 0:
        print(p1.stderr, file=sys.stderr)
        raise SystemExit(1)

    # 2. Official harness._mandates on exposure + toy inside container .venv
    check_code = f"""
import pathlib, shutil, tempfile, sys
from harness import check
pack = pathlib.Path({str(pack_dir)!r})
bad = 0
with tempfile.TemporaryDirectory() as td:
    shutil.copytree(pack, pathlib.Path(td) / "mandates")
    for track in ("exposure", "toy"):
        probs = check._mandates(pathlib.Path(td), track)
        print(f"  official track={{track}}: {{len(probs)}} problem(s)")
        for pr in probs:
            print("   !", pr)
            bad += 1
sys.exit(1 if bad else 0)
"""
    p2 = subprocess.run(
        [
            "docker", "exec", "-i", BAND_CONTAINER,
            "env", f"PYTHONPATH={KIT_ROOT}",
            str(KIT_ROOT / ".venv/bin/python"), "-",
        ],
        input=check_code, capture_output=True, text=True, check=False,
    )
    print("[LINT 2/2] official harness._mandates:\n" + p2.stdout.rstrip())
    if p2.returncode != 0:
        print(p2.stderr, file=sys.stderr)
        raise SystemExit(1)


def sync_files(pack_dir: pathlib.Path) -> None:
    mandates_dir = REPO_ROOT / "mandates"
    mandates_dir.mkdir(parents=True, exist_ok=True)
    for seat in SEATS:
        src = pack_dir / f"{seat['stem']}.md"
        body = src.read_text(encoding="utf-8").strip() + "\n"

        # 1. Repo active mandates/
        shutil.copyfile(src, mandates_dir / f"{seat['stem']}.md")

        # 2. Per-seat BAND folder skill
        skill_dir = SEAT_SKILLS_ROOT / seat["slot"] / seat["skill"]
        skill_dir.mkdir(parents=True, exist_ok=True)
        skill_md = (
            "---\n"
            f"name: {seat['skill']}\n"
            f"description: MANDATORY STANDING MANDATE for {seat['display']}. "
            f"ALWAYS call band_skill_read(\"{seat['skill']}\") as your VERY FIRST action "
            "in every room before planning, reviewing, coding, verifying, or messaging, "
            "and strictly obey every rule inside.\n"
            "---\n\n"
            + body
        )
        (skill_dir / "SKILL.md").write_text(skill_md, encoding="utf-8")

        # 3. Antigravity ACP agent definition
        agy_dir = AGY_AGENTS_ROOT / seat["agy_agent"]
        agy_dir.mkdir(parents=True, exist_ok=True)
        tools_yaml = "\n".join(f"  - {t}" for t in seat["tools"])
        agent_md = (
            "---\n"
            f"name: {seat['agy_agent']}\n"
            f"description: Generic Dark Factory role mandate for {seat['display']}\n"
            "tools:\n"
            f"{tools_yaml}\n"
            "mainAgent: true\n"
            "subagent: false\n"
            "commandExecutionPolicy: eager\n"
            "---\n\n"
            + body
        )
        (agy_dir / "agent.md").write_text(agent_md, encoding="utf-8")


def lock_band_skills() -> dict[str, str]:
    locked: dict[str, str] = {}
    for seat in SEATS:
        handle = seat["handle"]
        slot_dir = str(SEAT_SKILLS_ROOT / seat["slot"])

        # Clear stale owner instructions pointing to old renamed files if any
        run_band("agent", "instructions", "clear", "--as", handle, check=False)

        # Ensure dedicated folder skill source is registered for this seat
        src_list = run_band("agent", "skills", "source", "list", "--as", handle, check=False)
        if "No skill sources" in src_list.stdout or src_list.returncode != 0:
            payload = json.dumps({"location": slot_dir})
            add_p = run_band(
                "agent", "skills", "source", "add", "--as", handle, "folder",
                stdin_text=payload, check=False,
            )
            if add_p.returncode != 0 and "already" not in (add_p.stderr + add_p.stdout).lower():
                raise RuntimeError(
                    f"Failed adding skill source {slot_dir} for {handle}: {add_p.stderr or add_p.stdout}"
                )

        # Discover exact SHA-256 of this seat's dedicated skill
        lst = run_band("agent", "skills", "list", "--as", handle)
        sha = ""
        for line in lst.stdout.splitlines():
            parts = line.strip().split("\t")
            if len(parts) >= 2 and parts[1].strip() == seat["skill"]:
                sha = parts[0].strip()
                break
        if not sha:
            raise RuntimeError(f"Could not find skill {seat['skill']} in `band agent skills list --as {handle}`")

        # Lock allowlist to ONLY this single mandate skill
        run_band("agent", "skills", "only", "--as", handle, sha)
        show = run_band("agent", "skills", "show", "--as", handle)
        if sha not in show.stdout:
            raise RuntimeError(f"Skill lock verify failed for {handle}: expected {sha}, got {show.stdout}")
        locked[handle] = sha
        print(f"  LOCKED @{handle} -> {seat['skill']} ({sha})")
    return locked


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pack", required=True, choices=["combo-a-acos", "combo-b-scientific", "combo-c-hybrid"])
    ap.add_argument("--no-band-lock", action="store_true", help="Sync files only without calling docker/band CLI")
    args = ap.parse_args()

    pack_dir = REPO_ROOT / "mandate-packs" / args.pack
    print(f"=== Syncing mandate pack: {args.pack} ===")
    lint_pack(pack_dir)
    sync_files(pack_dir)
    print("[SYNC] Updated mandates/, seat-skills/, and .gemini/config/agents/ for all 5 seats.")

    if not args.no_band_lock:
        locked = lock_band_skills()
        state = {
            "active_pack": args.pack,
            "locked_skills": locked,
        }
        state_path = SEAT_SKILLS_ROOT / "active-pack.json"
        state_path.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
        print(f"[OK] Wrote live parity manifest: {state_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
