# Colify Dark Factory

> **Event:** Dark Factory Hackathon (Starfield Labs x BAND, Dec 14–21, 2026)  
> **Builder:** John Mok (`Ching Wang Mok`) · Colify  
> **License:** MIT

## Architecture

This factory coordinates **three independent coding-agent seats** inside a single shared **BAND Desktop** room using `@mention` routing and zero human steering after job submission.

```
[Human posts job brief in BAND Room]
                │
                ▼
     ┌────────────────────┐
     │   @planner seat    │  Decomposes job into ordered, bounded stages
     │ (Spec & Contracts) │  with explicit interface & acceptance checks.
     └─────────┬──────────┘
               │ @builder (Stage Brief)
               ▼
     ┌────────────────────┐
     │   @builder seat    │  Implements one stage at a time, writes tests
     │  (Code & Docker)   │  & offline-safe Dockerfile, runs local checks.
     └─────────┬──────────┘
               │ @checker (Files + Commands + Observed Output)
               ▼
     ┌────────────────────┐
     │   @checker seat    │  Independent Blind Skeptic: reruns all tests,
     │ (Skeptic & Docker) │  probes edge cases, runs clean `--network none`
     └────┬──────────┬────┘  container check. Never trusts summaries.
          │          │
   FAIL   │          │ PASS
 (@builder│          │ (@planner next stage /
  or      │          │  final sign-off)
 @planner)│          ▼
          └────► [Loop until all stages + offline container pass]
```

## Seats & Generic Mandates

Every seat runs from a task-agnostic mandate file under [`mandates/`](./mandates/) verified by [`scripts/check_mandate.py`](./scripts/check_mandate.py):

| Seat | Mandate File | Role & Non-Overlap Boundary | Recommended Runtime / Model |
|---|---|---|---|
| **Planner** | [`mandates/planner.md`](./mandates/planner.md) | Stage decomposition, contracts, acceptance criteria, progress tracking. Never writes app code. | `Claude Code` or `Antigravity` (High reasoning) |
| **Builder** | [`mandates/builder.md`](./mandates/builder.md) | Single-stage implementation, automated tests, offline-safe container config. Never self-certifies. | `Antigravity` / `Codex` / Open-weight API (`Qwen` / `DeepSeek` / `GLM`) |
| **Checker** | [`mandates/checker.md`](./mandates/checker.md) | Adversarial re-verification, edge-case probing, clean `--network none` Docker gate. Sole pass authority. | Cross-family runtime (`Claude Code` / `Codex` / Open-weight API) |

> **Why cross-family verification matters:** Pairing an independent `@checker` runtime against `@builder` eliminates correlated blind spots and mirrors an engineering peer-review loop inside the BAND room transcript.

## Built-in Disqualifier Guards

1. **Generic Mandate Linter (`scripts/check_mandate.py`):** Automatically fails CI/pre-push if any mandate file misses a required heading (`## Owns`, `## Picks up work`, `## Passes work on`, `## Says no when`) or contains endpoint paths, HTTP status codes, backticked field names, superlatives, or secrets.
2. **Offline Clean-Container Gate (`scripts/verify_offline_container.sh`):** Builds the service from scratch (`--no-cache`) and executes it inside a container with **`--network none`** to prove zero runtime outbound network dependencies.
3. **Room Recording & Export (`scripts/record_room.sh` + `room-export/`):** Captures the live BAND Desktop room session for the required `<=5 min` video and archives the exported room transcript in `room-export/` for judge review without a BAND account.

## Reproducibility (Judge Quickstart)

```bash
# 1. Verify all seat mandates remain 100% generic (must exit 0, 0 findings)
python3 scripts/check_mandate.py mandates/*.md

# 2. Verify the produced service builds & starts in a clean offline container
./scripts/verify_offline_container.sh
```
