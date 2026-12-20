# Team, Roles and Working Agreement

## Roles

| Role | Owns | Does not own |
|---|---|---|
| **Founder / Product & Business Strategy / Japan-market expert** (George) | Product vision and scope decisions; Japan-market expertise; Japanese business communication and validation; the demo, pitch and submission | Infrastructure code |
| **AI engineer** | Fireworks integration; agent prompts; structured outputs; evaluation and reliability | UI styling |
| **Full-stack developer** | Next.js app; FastAPI endpoints; Supabase; deployment; GitHub hygiene | Prompt content |
| **Data / research engineer** | Search adapters; page fetching; company intelligence; provenance and data quality; tests | Final Japanese wording |

The founder's competitive advantage is judgement, not typing: define the commercial problem, assess Japanese
business culture, challenge the AI's assumptions and judge the quality of its recommendations.

## RACI

R = responsible · A = accountable · C = consulted · I = informed

| Workstream | Founder | AI eng. | Full-stack | Data eng. |
|---|---|---|---|---|
| Product requirements & scope | **A/R** | C | C | C |
| Agent orchestration & prompts | A | **R** | I | C |
| Research pipeline & provenance | A | C | I | **R** |
| UI and backend integration | A | C | **R** | I |
| Japanese validation | **A/R** | C | I | I |
| Evaluation & testing | A | **R** | C | **R** |
| Deployment | I | C | **A/R** | I |
| Demo, video & submission | **A/R** | C | **R** | C |

## Competition conditions (from the event rules — re-check on the event page)

- Every teammate **registers individually** and is approved.
- Every teammate uses **their own registered Nexus account** and demonstrates meaningful Nexus use on this project.
- **Each person's Nexus evidence is retained** (see below).
- Nexus usage is mandatory, but token spend and "estimated savings" do not earn judging points.

## Nexus evidence — how to collect it

Create `nexus-evidence/<your-name>/` (the `private/` sub-folder is git-ignored) and save daily:

1. a screenshot of `nexus` status / the session showing your account;
2. 2–3 representative Claude Code sessions through Nexus (prompt + resulting diff or commit link);
3. one paragraph: *"My favourite Nexus feature and why"* — the video asks for this.

Never include API keys or tokens in screenshots.

## Recruitment message (post in `#introduce-yourself`)

> Hi everyone! 👋
>
> I'm George, a Romanian entrepreneur and technology strategist with 30+ years in international business
> development, communications and technology — including extensive professional experience in Japan.
>
> I'm building **Japan-Ready AI** for the Startup track: a multi-agent AI platform that helps SMEs enter the
> Japanese market through market intelligence, buyer discovery, company research, product-buyer matching and
> culturally intelligent Japanese business communication.
>
> **A working vertical slice already exists** (7 agents, FastAPI, Next.js, tests). I'm looking for 2–3 people
> to take it live this week:
> - **AI/LLM engineer** — agentic workflows, structured outputs, evaluation
> - **Full-stack developer** — Next.js, Python/FastAPI, Supabase, deployment
> - **Data/research engineer** — web intelligence, scraping etiquette, data pipelines
>
> I lead product, Japan-market expertise and commercial validation. The ambition is a genuinely working MVP with a
> credible path to becoming a startup.
>
> Bucharest (EET). DM me your background, GitHub/portfolio and availability this week. 🇯🇵🚀

**Select for demonstrated ability to deliver within six days**, not job titles. Before adding anyone, agree on:
ownership, daily availability (hours), repo access, the ground rules in EXECUTION_PLAN.md, and IP (below).

## Working agreement

- **Communication:** one Discord channel; decisions written in the channel or an ADR.
- **Code:** branch per ticket (`d2-1-buyer-intel-live`), pull request, one review, `make test` green.
- **Commits:** small and descriptive; reference the ticket ID.
- **Secrets:** never in git. Share keys only through a password manager.
- **IP and continuation:** agree in writing before day 2 who owns the code and brand after the Buildathon
  (e.g. founder owns the company and brand; contributors are credited; any equity or paid follow-on work is
  agreed separately). This avoids disputes if the project becomes a startup.
