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
| **Planner** | `@johnmok0286/factory-planner` | [`mandates/factory-planner.md`](./mandates/factory-planner.md) | Stage decomposition, self-contained spec handoffs, stage-isolation guard. Never writes app code. | Antigravity ACP (`agy acp` · `Gemini 4 Hydrogen High`) |
| **Builder** | `@johnmok0286/factory-builder` | [`mandates/factory-builder.md`](./mandates/factory-builder.md) | Single-stage spec-first implementation, objective optimization, clean atomic commits, offline-safe container config. Never self-certifies. | Antigravity ACP (`agy acp` · `Gemini 4 Hydrogen High`) |
| **Checker** | `@johnmok0286/factory-checker` | [`mandates/factory-checker.md`](./mandates/factory-checker.md) | Independent isolated-harness runs, spec-gap probing, objective benchmarking, anti-overshoot gate. Sole pass authority. | Antigravity ACP (`agy acp` · `Gemini 4 Hydrogen High`) |

> **Strict Role & Session Isolation + Model-Agnostic Architecture:** Each seat executes in an isolated BAND session with non-overlapping authority — `@planner` never writes production code, `@builder` never self-certifies, and `@checker` independently reproduces commands and probes edge cases from scratch. All mandates are 100% runtime- and model-agnostic: seats can share a runtime or swap in open-weight or external models via ACP or the BAND SDK without changing any mandate.

## Mandate Delivery Architecture (BAND Desktop + ACP)

BAND Desktop `v0.6.3` does not natively inject custom seat instructions into ACP-backed runtimes (`instructions.supported = false`), and by default exposes every host-level skill into Turn-0 context. We enforce deterministic mandate loading without coupling to any single runtime via two complementary layers:

1. **Workspace Router ([`AGENTS.md`](./AGENTS.md)):** Standing repo-root instruction directing each seat to load its own canonical mandate file (`mandates/factory-{planner,builder,checker}.md`) before taking any action.
2. **Per-Seat BAND Skill Allowlist:** Each seat registers a single dedicated folder skill (`factory-{planner,builder,checker}-mandate`) synced from `mandates/*.md` and locked via `band agent skills only <content-sha256>`. This strips 30+ unrelated host skills, shrinking Turn-0 context from **`86 KB` to `38 KB`** and achieving verified **`3/3` live mandate reads** across every seat.

## Empirical Calibration Summary

Before kick-off, we calibrated the factory offline on **6 private multi-stage benchmarks** (`16` zero-steering end-to-end runs, `0` human messages after job post, `--network none` black-box grading) using single-factor ablation and a fresh-context Blind Skeptic audit:

| Variant | What Changed | Outcome | Disposition |
|---|---|---|---|
| **`A0_baseline`** *(Active)* | Canonical 3-seat mandates (`mandates/*.md`) | Validated across all 6 benchmarks (`0` DQ across `7/7` runs; `100%` functional pass on every non-dropped run) | **Retained (`HOLD`)** |
| `A1_s2_preexec` / `A2_s3_blind_negctrl` | Blocking pre-exec review / heavy blind negative-control ceremony | No functional lift over live `A0` control; added wall-time/turn overhead | Rejected |
| `A3_stage_branch_gate` | Per-stage git branch, diff-scoped Checker review, gated merge | `100.00` (`1,908s`, `-17.8%` on zero-reject stages, `-14.4%` Checker peak context, clean commit history, `0` git errors across 5 `A3`-bearing runs) | **#1 Candidate** *(pending 2-task replication gate)* |
| `A4_early_docker_qc` | Mandatory per-stage Builder + Checker offline Docker rebuilds | Looked neutral solo (`N=1`), but caused severe `A3 × A4` bloat when combined | Rejected |
| `A5_circuit_breaker` | 3-fail escalation cap + 5-field compact handoffs | `100.00` (`313K` Builder peak, `-31%` chat bytes), but breaker never triggered (`0/5`) and `0` git commits | 2nd place *(not promoted)* |
| `A6_acos_combined` (`A3+A4+A5`) & `A6v2_lean` (`A3+A5`) | Multi-factor combinations | `A6`: `2/2` timeouts (`418K–517K` peak context, 1 functional regression); `A6v2_lean`: `0/2` full completions | Rejected |

**Key Audit Takeaway:** Stage 4 Fresh-Context Blind Skeptic ruled **`HOLD`** on `A0_baseline` (upholding our 3-task generalization bar) and identified an upstream `agy acp` turn-finalization drop hazard (`7/16 = 43.8%` of runs, `~0.94%/turn` immediately following `ProgressReport`) as the primary operational risk to monitor during the official submission window.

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
