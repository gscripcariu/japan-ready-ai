# Deployment — click by click

## Fastest: one Vercel project from GitHub (about 3 minutes, no settings)

The repository includes `vercel.json`, which builds the website and runs the API on the **same address**
(`/api/...`). Hosting defaults live in `core/hosting.py`, so the import needs no settings.

1. vercel.com → **Add New → Project** → choose the GitHub repository `japan-ready-ai` → **Deploy**.
   Leave every setting as Vercel shows it. The app opens in **demo mode** (clearly labelled).
2. To make it **real**: Project → **Settings → Environment Variables**, add two secrets, then **Deployments →
   ⋯ → Redeploy**:
   - `FIREWORKS_API_KEY` — from fireworks.ai → API Keys
   - `SUPABASE_SERVICE_KEY` — Supabase → project *japan-ready-ai* → Project Settings → API keys → `service_role` / secret key
3. Open the address; the dashboard's Technology panel should show **live** mode.

The database (Supabase project `japan-ready-ai`, Frankfurt) is already created with all tables.

---

## Alternative: separate hosts (Supabase + Render + Vercel)

Goal: a public web address judges can open from a phone, backed by the live API.

```
Vercel (web app)  ──HTTPS──▶  Render (API, Docker)  ──▶  Supabase (database)
                                      └──▶ Fireworks (inference) · company websites
```

Allow 45–60 minutes the first time. Do it **before** recording the video.

## 0. Before you start

- [ ] Code pushed to GitHub (private is fine until submission).
- [ ] `make test` passes locally.
- [ ] Accounts: Vercel, Render, Supabase (all have free tiers), Fireworks API key.
- [ ] Curated prospect list in `data/seeds/prospects.json`, checked with `python scripts/validate_seeds.py`.

## 1. Database — Supabase (10 min)

1. supabase.com → **New project** → name `japan-ready-ai`, region **Frankfurt** (closest to Bucharest), set a database password.
2. Left menu **SQL Editor** → **New query** → paste all of `database/migrations/001_init.sql` → **Run**. Expect "Success".
3. **Project Settings → API**: copy the **Project URL** and the **service_role** key.
   The service key is a master key — it goes only into Render, never into the web app or GitHub.

## 2. API — Render (15 min)

1. render.com → **New → Blueprint** → connect GitHub → choose the repository. Render reads `render.yaml`.
2. Fill the secret values it asks for:

| Variable | Value |
|---|---|
| `FIREWORKS_API_KEY` | your key |
| `FIREWORKS_MODEL` | the model you chose, e.g. `accounts/fireworks/models/kimi-k3p1-pro` (check it in the Fireworks model catalog) |
| `FIREWORKS_MODEL_LOCALIZATION` | the winner of `scripts/compare_localization_models.py`, or leave empty |
| `SUPABASE_URL`, `SUPABASE_SERVICE_KEY` | from step 1 |
| `CORS_ORIGINS` | leave `http://localhost:3000` for now; you will add the Vercel address in step 4 |
| `API_KEY` | any long random string (protects paid runs) |
| `MAX_RUNS_PER_HOUR` | optional, default 30 — caps new analyses so a public demo cannot burn your credits |

3. **Apply**. When the deploy is green, open `https://<your-service>.onrender.com/health` — you should see `"status":"ok","mode":"live"`.
4. Open `/docs` on the same address and run `POST /demo` once to confirm the full pipeline works on the server.

> Free Render services sleep after inactivity; the first request then takes ~30–60 s. Open the API
> address a few minutes before the demo, or use a paid instance during judging.

## 3. Web — Vercel (10 min)

1. vercel.com → **Add New → Project** → import the repository.
2. **Root Directory**: `apps/web` (important). Framework: Next.js (detected).
3. **Environment Variables**:
   - `NEXT_PUBLIC_API_URL` = `https://<your-service>.onrender.com`
   - `NEXT_PUBLIC_API_KEY` = the same `API_KEY` as on Render
     (visible in the browser — it only stops casual visitors from starting paid runs).
4. **Deploy** → note the address, e.g. `https://japan-ready-ai.vercel.app`.

## 4. Connect them (5 min)

1. Render → your service → **Environment** → set `CORS_ORIGINS` to your Vercel address
   (comma-separate several, no trailing slash) → **Save** (redeploys).
2. Open the Vercel address → **New company** → run the analysis → watch the agents work live.

## 5. Final checks

- [ ] Works from a phone on mobile data (not your Wi-Fi)
- [ ] `/health` shows `mode: live`
- [ ] A completed run is visible on the dashboard before you start recording
- [ ] No keys in the repository: `git log -p | grep -iE "fw_|service_role|api_key="` returns nothing real

## If something goes wrong

| Symptom | Fix |
|---|---|
| Web shows "Illustrative demo data — bundled offline demo" | `NEXT_PUBLIC_API_URL` missing or wrong; redeploy Vercel after fixing (it is baked in at build time) |
| Browser console: CORS error | `CORS_ORIGINS` on Render must exactly match the Vercel address |
| "Invalid or missing X-API-Key" | `NEXT_PUBLIC_API_KEY` (Vercel) ≠ `API_KEY` (Render) |
| Run fails at Product Analyst | Fireworks key or model name wrong — check Render logs |
| Run says "No prospects found" | seed file empty in the deployed commit, or search provider misconfigured |
| Data disappears after redeploy | you are on `STORAGE_BACKEND=local`; switch to Supabase |
