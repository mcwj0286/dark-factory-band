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

| Seat | Band Handle | Mandate File | Role & Non-Overlap Boundary | Active Runtime / Model |
|---|---|---|---|---|
| **Planner** | `@johnmok0286/factory-planner` | [`mandates/planner.md`](./mandates/planner.md) | Stage decomposition, contracts, acceptance criteria, progress tracking. Never writes app code. | Antigravity ACP (`agy acp` · `gemini-4-neon`) |
| **Builder** | `@johnmok0286/factory-builder` | [`mandates/builder.md`](./mandates/builder.md) | Single-stage implementation, automated tests, offline-safe container config. Never self-certifies. | Antigravity ACP (`agy acp` · `gemini-4-neon`) |
| **Checker** | `@johnmok0286/factory-checker` | [`mandates/checker.md`](./mandates/checker.md) | Adversarial re-verification, edge-case probing, clean `--network none` Docker gate. Sole pass authority. | Antigravity ACP (`agy acp` · `gemini-4-neon`) |

> **Strict Role & Session Isolation + Model-Agnostic Architecture:** Each seat executes in an isolated BAND session with non-overlapping authority — `@planner` never writes production code, `@builder` never self-certifies, and `@checker` independently reproduces commands and probes edge cases from scratch. All mandates are 100% runtime- and model-agnostic: seats can share a runtime or swap in open-weight or external models via ACP or the BAND SDK without changing any mandate.

## Built-in Disqualifier Guards

1. **Generic Mandate Linter (`scripts/check_mandate.py`):** Automatically fails CI/pre-push if any mandate file misses a required heading (`## Owns`, `## Picks up work`, `## Passes work on`, `## Says no when`) or contains endpoint paths, HTTP status codes, backticked field names, superlatives, or secrets.
2. **Offline Clean-Container Gate (`scripts/verify_offline_container.sh`):** Builds the service from scratch (`--no-cache`) and executes it inside a container with **`--network none`** to prove zero runtime outbound network dependencies.
3. **Room Recording & Deterministic Export (`scripts/record_room.sh` + `scripts/export_room.py` + `room-export/`):** Captures the live BAND Desktop room session for the required `<=5 min` video and exports paginated, secret-redacted JSON and Markdown room transcripts into `room-export/` for judge review without a BAND account.

## Reproducibility (Judge Quickstart)

```bash
# 1. Verify all seat mandates remain 100% generic (must exit 0, 0 findings)
python3 scripts/check_mandate.py mandates/*.md

# 2. Export the full BAND room transcript with automated secret redaction
python3 scripts/export_room.py --chat-id <ROOM_ID> --out-dir room-export

# 3. Verify the produced service builds & starts in a clean offline container
./scripts/verify_offline_container.sh
```
