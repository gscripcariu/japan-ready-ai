# Product Brief — Japan-Ready AI

| | |
|---|---|
| **Version** | 1.0 · 14 December 2026 |
| **Owner** | George V. Scripcariu — Founder, Product & Japan-market lead |
| **Status** | Approved for the Buildathon MVP |
| **Tagline** | From Romanian products to Japanese markets. Powered by autonomous intelligence. |

---

## 1. Product thesis

Entering Japan today is a fragmented, expensive consulting exercise that usually ends in a report.
Japan-Ready AI turns it into an **evidence-driven, AI-assisted commercial operation**: it helps a company
discover *whom* to approach, understand *why* they might buy, prepare the *right* proposition, engage them
*appropriately* and *learn* from their responses.

**Value proposition:** *Know whom to approach in Japan, why they might buy, and what to say — before spending
money on market entry.*

## 2. The problem

Romanian SMEs that want to export to Japan face six connected barriers:

| # | Barrier | What it costs them today |
|---|---|---|
| 1 | Cannot identify the right importers, distributors and partners | Months of desk research or a costly consultant |
| 2 | No reliable Japanese business intelligence | Decisions based on guesswork |
| 3 | Language and business-etiquette barriers | Outreach that is ignored or damages credibility |
| 4 | Cannot test buyer interest before investing | Trade-fair and certification spend with no signal |
| 5 | Research, outreach, translation and CRM live in different tools | Lost context, no follow-through |
| 6 | No feedback loop from the market | The same mistakes repeated |

## 3. Target customer

**Initial segment (beachhead):** Romanian producers of **premium food** with an exportable product and an
interest in Japan — honey, speciality cheese, traditional preserves, organic products, wine and speciality
food. Later: natural cosmetics, industrial materials.

**Primary persona — "Ana, export-minded owner"**
Owner or commercial director of a 10–80-person producer. Sells in Romania and one or two EU markets.
Speaks English, no Japanese. Has heard Japan pays for quality but does not know where to start and cannot
justify €10–20k for a consulting study.

**Secondary persona — the consultant (our own founder role)**
A Japan-market expert who uses the platform to serve several SMEs faster, validating what the AI finds.

## 4. Scope — what the MVP does and does not do

**One product · one market · one commercial workflow.**

| In scope (MVP) | Out of scope (later) |
|---|---|
| Premium Romanian food | Other sectors |
| Japan only | Korea, China, other markets |
| One product per analysis run | Full catalogue analysis |
| 10–20 prospects from identifiable public sources or a curated list | Paid B2B databases |
| Three tailored Japanese proposals | Automated mass emailing (never) |
| Human approval of every message | Sending email from the platform |
| Recording real buyer responses (learning loop) | Full CRM |
| Exportable report | Billing, multi-user teams |

### Product principles (non-negotiable)

1. **Evidence before eloquence.** No company, contact, email address, buying interest or relationship is
   ever invented.
2. **Facts, inferences and unknowns are always visibly separated.**
3. **Humans approve; the AI prepares.** The platform never sends a message.
4. **Simulation is not validation.** AI-simulated buyer reactions are always labelled as such.
5. **Regulation is flagged, never advised.** Food-import rules are listed for human verification.

## 5. The core user journey

| Step | The user… | The system… | Output |
|---|---|---|---|
| 1 Onboarding | enters company + product | validates the profile | Company & product profile |
| 2 Product intelligence | — | assesses attributes, gaps, regulatory topics | Japan-readiness assessment |
| 3 Market research | — | gathers sector evidence | Market evidence with sources |
| 4 Buyer discovery | (optionally curates a seed list) | finds candidates from real sources only | 10–20 candidates |
| 5 Buyer intelligence | — | reads each prospect's public website | Verified dossiers |
| 6 Matchmaking | reviews the ranking | scores fit with a transparent formula | Ranked, explained prospects |
| 7 Japanese proposal | edits and approves | drafts formal Japanese + back-translation | 3 proposals |
| 8 Buyer simulation | rehearses | lists likely objections (labelled simulated) | Objection notes |
| 9 Engagement | sends from own mailbox | records approval | Outreach log |
| 10 Learning loop | records real replies | re-prioritises prospects | Updated ranking |

## 6. User stories and acceptance criteria

| ID | As a… | I want to… | So that… | Accepted when… |
|---|---|---|---|---|
| US-01 | producer | enter my company and one product in under 5 minutes | the agents can start | form submits; profile validated; run starts |
| US-02 | producer | see a Japan-readiness score with concrete gaps | I know what to fix first | score 0–100 + ≥1 gap + regulatory topics shown |
| US-03 | producer | get 10–20 real candidate buyers | I stop guessing | every non-illustrative candidate has a discovery source URL |
| US-04 | producer | open a dossier and see where each fact came from | I can trust it | every *Verified* claim shows URL + quoted excerpt |
| US-05 | producer | see why a prospect is ranked where it is | I can challenge it | 6 factor scores with rationale + formula displayed |
| US-06 | producer | receive a polite Japanese proposal with an English back-translation | I can send it confidently | body in Japanese; placeholders highlighted; back-translation shown |
| US-07 | producer | be blocked from approving a draft with unfilled placeholders | I never send a broken email | approval refused while 【要確認】 remains |
| US-08 | producer | rehearse likely objections | I am prepared for the call | ≥3 objections, each labelled AI-simulated |
| US-09 | founder | record a real buyer reply | the ranking learns | outcome stored; adjusted score changes |
| US-10 | founder | export the intelligence report | I can share it with a client | Markdown report with all sections |
| US-11 | judge | run the demo without any API key | I can evaluate the product | mock mode works end-to-end, clearly labelled |

## 7. Success metrics

**For the Buildathon (by 21 Dec 2026, 07:59 UTC):**

- End-to-end workflow completes in live mode for one real (permissioned) producer.
- ≥ 10 real prospects, ≥ 70 % of dossier claims *Verified*, **0** invented companies (QA check).
- 3 Japanese proposals judged natural by a native-level business reader.
- Public demo URL + public repo + 3-minute video submitted.

**After the Buildathon (first 90 days):**

- 5 paying pilot customers (Intelligence Report tier).
- ≥ 20 % of approved proposals receive a real reply.
- ≥ 1 sample shipment or meeting created for a customer.

## 8. Key risks

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| AI invents companies or facts | Medium | Fatal to credibility | Grounding gate in code, excerpt verification, QA agent, DB constraints |
| Japanese reads unnaturally | Medium | High | Founder review, model comparison, template structure, back-translation |
| Search returns few Japanese importers | Medium | Medium | Curated seed list prepared by the founder; Japanese-language queries |
| Websites block fetching / robots.txt | Medium | Low | Respect robots; mark as "Needs verification"; manual notes |
| Team too small or late recruits | Medium | High | Vertical slice first; mock mode lets UI and backend work in parallel |
| Scope creep | High | High | "No new major features after 19 December" rule |
| Legal/regulatory advice perceived as authoritative | Low | High | Flags only, phrased as items to verify |

## 9. Demo scenario

A permissioned real Romanian premium-food producer (preferred) — or the clearly-labelled illustrative
**Carpathia Craft Foods** (raw acacia honey) when permission is not yet available.
Finishes with three prioritised Japanese buyer profiles and a personalised Japanese proposal for each.
