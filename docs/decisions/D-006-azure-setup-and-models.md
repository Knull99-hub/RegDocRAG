# D-006: Azure setup and model choice
Date: 2026-12-02 · Status: accepted

## Context
Provisioned on the **Azure for Students** subscription in **Switzerland North** (`rg-regdoc`). Constraints found during setup:
- **One `OpenAI`-kind resource per region** on this subscription, and Switzerland North's slot is used by another project (`flipguard-aoai`, left untouched).
- **`gpt-4o-mini` (2024-07-18) is "Deprecating"**: Azure refuses new deployments. `gpt-4o` 2024-11-20 is "Legacy" (retires 2027-04-14).
- **No DataZone quota** for `gpt-5.4-mini` on this subscription (0/0); GlobalStandard has 1,000k TPM.
- GPT-5.x models are reasoning models. `gpt-5.4-mini` accepts `temperature=0` and `reasoning_effort="none"` (0 reasoning tokens), and supports strict JSON-schema structured outputs (checked with a live call).

## Decision
| Resource | Name | Notes |
|---|---|---|
| Resource group | `rg-regdoc` | Switzerland North, tagged `project=regdoc-rag` |
| AI resource | `regdoc-ai-p1xf9` (kind **AIServices**, S0) | Serves the Azure OpenAI API at `https://regdoc-ai-p1xf9.openai.azure.com/`; avoids the 1-per-region `OpenAI` limit |
| Embeddings | `text-embedding-3-small` v1, **Standard** (regional), 300k TPM (raised from 50k on 2026-12-04 for the one-off 387k-token indexing; no cost impact, pay per token) | 1,536 dims |
| Generator | `gpt-5.4-mini` 2026-03-17, **GlobalStandard**, 50k TPM | GA, retires 2027-09-21 |
| Search | `regdoc-search-p1xf9`, **Free** tier | 50 MB, max 3 indexes, no semantic ranker |
| Budget | `regdoc-budget` on `rg-regdoc`: $50 (~£40), alerts at 50/80/100% actual + 100% forecast to the subscription **Owner** role | Student credit is in USD |

Generation settings: `temperature=0`, `reasoning_effort="none"`, `seed=42`, strict JSON schema.

## Consequences
- **Data residency:** embeddings are processed in Switzerland North; generator requests (GlobalStandard) may be processed in any Azure region (data at rest stays in Switzerland North). Acceptable because inputs are public FCA text plus our own eval questions; no personal data is sent. Revisit if user-entered questions are ever logged in a deployed app.
- **The generator is no longer `gpt-4o-mini`.** Paper D's judge models (`gpt-4o-mini`, `gpt-4o`) can only be partly matched: `gpt-4o` 2024-11-20 is deployable (GlobalStandard quota 450k) until 2027-04-14, `gpt-4o-mini` is not. D-003 (judges) must take this into account, and must avoid judging with the generator's own model (self-preference bias).
- `reasoning_effort` becomes a config knob (`generation.reasoning_effort`). It could also be a cheap extra E1/E2 variable (does thinking before answering change canary violations?), but it stays fixed at "none" unless we decide otherwise.
- The provisioning steps are recorded in `infra/provision.ps1` so the setup can be recreated or torn down.
