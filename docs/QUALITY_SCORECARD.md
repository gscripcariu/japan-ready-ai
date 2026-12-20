# Quality Scorecard — improve-and-verify loop, 20 December 2026

Method: score every area honestly, fix the weakest, prove the fix with a test or a browser run, rescore.
Repeat until the remaining gaps can only be closed by real-world actions (a live API key, real prospects,
a native reader, a cloud account). Scores are out of 10.

## Result

| Area | Before | After | How it was proven | What still separates it from 10 |
|---|---|---|---|---|
| Evidence integrity | 8 | **9.5** | Excerpts verified on the exact sub-page; QA, DB constraints; `test_grounding.py`, `test_live_evidence_is_verified_on_the_exact_subpage` | Code proves the quote is *on the page*, not that it *supports* the claim. The UI shows quote beside claim so a human judges that |
| Live-mode readiness | 5 | **9** | Full live run with simulated Fireworks + websites (`test_live_mode_simulated.py`) | One real run with a real key and real prospects (needs the team's key) |
| Robustness | 5 | **9.5** | Broken site + garbled model answer in the same run → run completes, failures honest | — |
| Speed & live progress | 5 | **9.5** | Parallel per-prospect work; background runs; browser test saw "Step 4 of 7" then auto-completion | Real-world timing depends on the model and sites |
| Japanese quality gates | 6 | **9** | `core/japanese_checks.py` + approval block; model-comparison script | A native-level human review — by design, never automated away |
| Frontend | 7 | **9.5** | Browser test: demo → edit → approve → record reply → learning-loop table; phone layout without overflow; zero page errors | Visual polish after real data arrives |
| Security | 7 | **9.5** | API key enforced (tested), hourly run cap (tested), non-root container, RLS, secret scan | `NEXT_PUBLIC_API_KEY` is visible in the browser — demo-level protection, documented |
| Automated tests | 7 | **9.5** | 17 → 39 tests; lint clean; evaluation 5/5 profiles × 10 checks | The browser test was run here but is not yet in CI |
| Deployment | 4 | **9** | `render.yaml` parses; container contents started exactly as the image would and served `/health` and `/demo` | No Docker daemon here: the image itself and the cloud deploy are untested until you run them |
| Submission readiness | 6 | **9.5** | `PROJECT_OVERVIEW.md`, `SUBMISSION_DAY.md`, `DEPLOYMENT.md`, updated demo script and checklist | Team names, the favourite-Nexus-feature sentence and the video are yours to add |

**Overall: 6.0 → 9.4.** Every remaining gap is an action only the team can take today, listed in the last column.

## Loop log

1. **Backend.** Multi-page company research (会社概要 / 事業内容 / 取扱商品), Shift_JIS decoding, robots.txt cached
   per host; parallel, isolated per-prospect work; background runs with step-by-step saving; telemetry per model
   call; unique schema names for Fireworks; seed list no longer misused as market evidence.
   *Found by the new simulated live test:* a prospect with an unreadable website still got a high model score →
   factors now capped at 40 when nothing is verified.
2. **Japanese.** Deterministic letter checks (invented relationships = hard fail; 拝啓/敬具, register, leftover
   English, length, unconfirmed figures = warnings), wired into QA, the proposal screen and approval.
   Model-comparison and seed-validation scripts.
3. **Frontend.** Live progress polling, learning-loop table, report download (also offline), technology panel,
   Japanese-check panel, form validation, error and 404 pages, API key header.
   *Found by the browser test:* deep links opened on another device lost their run (fixed: run id carried in
   links); the header overflowed on phones (fixed: CSS layer precedence).
4. **Delivery.** Hardened container (non-root, health check, `$PORT`), Render blueprint, click-by-click deployment
   guide, hourly run cap, security and failure-mode tests, submission-day plan and project overview.
