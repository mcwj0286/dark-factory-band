# Dark Factory — Multi-Agent Coding Factory on BAND

Standalone MIT-licensed repository for the **Starfield Labs x BAND Dark Factory Hackathon** (Dec 14–21, 2026).

See [`FACTORY.md`](./FACTORY.md) for the full 3-seat architecture (`Planner`, `Builder`, `Checker`), mandate design, and reproducibility instructions.

## Repository Layout

```text
.
├── FACTORY.md                          # Factory architecture, seat boundaries & judge quickstart
├── LICENSE                             # MIT License
├── mandates/
│   ├── planner.md                      # Generic Planner seat mandate
│   ├── builder.md                      # Generic Builder seat mandate
│   └── checker.md                      # Generic Checker (Blind Skeptic) seat mandate
├── scripts/
│   ├── check_mandate.py                # Zero-dependency mandate linter (catches DQ leaks)
│   ├── export_room.py                  # Paginated BAND room exporter with secret redaction
│   ├── verify_offline_container.sh     # Clean Docker build + --network none startup verifier
│   └── record_room.sh                  # Local X11 BAND Desktop room recorder (ffmpeg)
├── tests/
│   └── bad_mandate_fixture.md          # Negative control fixture for check_mandate.py
└── room-export/
    └── README.md                       # Destination for exported BAND Desktop room transcript
```

## Pre-Submission Checklist

- [ ] `python3 scripts/check_mandate.py mandates/*.md` exits `0` with `0 findings`
- [ ] All `>=3` seats ran inside BAND Desktop with zero human steering after job post
- [ ] Exported BAND Desktop room transcript committed under `room-export/` (`python3 scripts/export_room.py --chat-id <ROOM_ID> --out-dir room-export`)
- [ ] `./scripts/verify_offline_container.sh` passes from a clean build with `--network none`
- [ ] Zero API keys or `.env` files committed (`git status` & secret scan clean)
- [ ] Demo video (`<=5 min`) includes BAND Desktop room recording + walkthrough
- [ ] PDF presentation deck exported and attached on Starfield Labs submission form
