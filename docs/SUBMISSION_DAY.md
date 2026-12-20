# Submission Day — Sunday 20 December 2026

**Hard cutoff: Monday 21 December, 07:59 UTC = 09:59 Bucharest.** Internal target: **today 20:00 Bucharest.**
Everything after 20:00 is buffer for upload problems — not for features.

## First: pick your track honestly (10 minutes)

| If… | Track | What the demo shows |
|---|---|---|
| Live mode works end-to-end with real prospects | **A — Live** | A real run for a permissioned producer |
| Fireworks works but the prospect list is thin | **B — Live, small** | A live run on 3–5 curated companies; say so |
| Live mode is not working yet | **C — Mock** | The illustrative demo, labelled as such, plus the simulated live test in CI as proof of the live path |

Track C is a legitimate submission: the evidence architecture, tests and UI are real. Never present mock data as research.

## Timeline (Bucharest time)

| Time | Do | Done when |
|---|---|---|
| 10:30–11:00 | Pull latest code; `make test`; `make eval`; choose track | green |
| 11:00–12:30 | **Track A/B:** finalise seed list (`scripts/validate_seeds.py`), run live, review every source link and the Japanese drafts. **Track C:** skip to deployment | founder signs off |
| 12:30–14:00 | Deploy (docs/DEPLOYMENT.md); test from a phone on mobile data | public URL works |
| 14:00–14:30 | Lunch. Away from the screen. | — |
| 14:30–15:30 | Rehearse docs/DEMO_SCRIPT.md three times; cut until it is under 3:00 | 3 runs < 3:00 |
| 15:30–17:00 | Record the video (two clean takes); record the Nexus segment with your own account | video file saved twice |
| 17:00–18:00 | Fill docs/PROJECT_OVERVIEW.md; screenshots; collect Nexus evidence from every teammate | all fields filled |
| 18:00–18:30 | Make repo public; secret scan; README links point to the live demo and video | no secrets |
| 18:30–20:00 | **Submit.** Save the confirmation. | confirmation saved |
| After 20:00 | Only fixes to the submission itself. Sleep. | — |

## Pre-recording checklist

- [ ] API woken up (open `/health` 5 minutes before)
- [ ] Completed run already on the dashboard; a second tab on the onboarding form
- [ ] Browser zoom 125 %, notifications off, no bookmarks bar, no personal tabs
- [ ] No API keys, e-mails or private data on screen
- [ ] The producer approved what is shown about them

## If something breaks

| Problem | Response |
|---|---|
| Live run slow on camera | Show the completed run; say a new one is processing |
| Deploy broken at 18:00 | Submit with the last working URL; the web app falls back to the labelled offline demo |
| Video upload fails | Upload to a second host (YouTube unlisted + Google Drive); submit both links |
| Teammate's Nexus evidence missing | Submit with what you have; note it honestly |
