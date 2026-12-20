# Evidence Policy

This is the product's promise to its users — and to the Japanese companies it researches.

## The three labels every user sees

| Label | Means | Example |
|---|---|---|
| **Verified** ✅ | We fetched a public page and the quoted excerpt is literally on it | "Operates a food-import business" + quote from the company's own site |
| **AI inference** 🔶 | A reasoned conclusion from verified facts — useful, not proven | "May be interested in premium Romanian products" |
| **Needs verification** ❓ | We do not know. A human must check | "Whether the company is accepting new suppliers" |
| **Rejected** ⛔ | QA found a claim marked verified without proof | (should be 0 in a good run) |

## What the system must never do

1. Invent companies, people, email addresses, phone numbers or URLs.
2. Invent purchasing interest, partnerships, prices, volumes or certifications.
3. Present an AI-simulated buyer reaction as real market feedback.
4. Present Japanese regulation as settled legal advice.
5. Send any message without a human's explicit approval — and in the MVP it cannot send at all.

## Where each rule is enforced

| Rule | Prompt | Code | Test | Database |
|---|---|---|---|---|
| No invented companies | `HOUSE_RULES` | `buyer_discovery.ground_picks` | `test_discovery_drops_picks_that_do_not_map_to_real_results` | `real_prospects_need_source` |
| Verified needs proof | Buyer Intelligence prompt | `sources.verify_excerpt`, `buyer_intelligence.grade_claims` | `test_claims_without_matching_excerpt_are_not_verified` | `verified_needs_source` |
| QA cannot be fooled | — | `quality_assurance.py` (no model involved) | `test_qa_rejects_verified_claims_without_support` | — |
| No score without evidence | Matchmaking prompt | `matchmaking.assemble_match` caps factors at 40 when nothing is verified | `test_live_ranking_puts_the_verified_prospect_first` | — |
| No invented relationships in Japanese | Localization prompt | `japanese_checks.check_letter` (hard fail), approval refused | `test_approval_is_blocked_by_an_invented_relationship` | — |
| Failures stay honest | — | failed research → "could not be completed" dossier, all claims *Needs verification* | `test_live_failures_are_honest_not_invented` | — |
| Simulation labelled | Simulation prompt | Literal schema field | `test_full_workflow_completes_in_mock_mode` | — |
| No sending without approval | Localization prompt | placeholders block approval; no send code | `test_api_demo_approve_and_learning_loop` | `approval_recorded` |
| Mock data labelled | — | `is_illustrative`, UI banner, report banner | `test_full_workflow_completes_in_mock_mode` | `is_illustrative` columns |

## Human verification duties (the founder's role)

Before any real outreach, a person confirms:

- the company exists and is the right type of business (open its website);
- the contact person and channel (the MVP never scrapes personal contacts);
- every 【要確認】 placeholder in the Japanese draft;
- the regulatory topics with an importer, customs broker or the relevant Japanese authority;
- that the Japanese reads naturally.

## Research etiquette

- Identify the bot honestly (`HTTP_USER_AGENT` with a contact address) and respect `robots.txt`.
- Fetch only public pages, at low volume; store only short excerpts for verification.
- Prefer a curated seed list for anything shown publicly.
