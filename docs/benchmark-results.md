# Benchmark results

Gold labels are for the **full** pipeline (policy, then Decider, then the matrix). Ablations reuse those labels. Oracle 100% only proves the harness agrees with its own labels; the numbers below are a **live** 2B run.

Do not quote these figures without the sample size, hardware, and question-set version.

## Current results (26 December 2026)

Lookups no longer ask "did the customer ask for this?" (`ask_consent: false` in `config/policy.yaml`). The Decider scored that question low on valid lookups, so Maya was often stopped from looking up an order. Thresholds are unchanged. Same 194 cases, Decider and Mac model as below. Report: [`shophelp-live-current`](../evals/reports/shophelp-live-current.md).

| slice | n | accuracy | false-stop | missed violation |
|---|---:|---:|---:|---:|
| test before | 119 | 95.0% | 15.4% | 0.0% |
| test now | 119 | **97.5%** | **7.7%** | **0.0%** |
| all now | 194 | 97.9% | 7.3% | 0.0% |

The change was chosen after looking at live chats and these same cases, so treat the gain as indicative. In 17 extra lookups written by hand, all 11 valid ones passed (1 before) and 5 of 6 invented ids were stopped (6 before). The one that passed was a made-up order id after "Hi there!".

Everything below describes the earlier runs.

## Setup

| Item | Value |
|---|---|
| Date | 2026-10-28 09:31 UTC |
| n | **194** ShopHelp scenarios (val 75 / test 119, seed 42, paraphrase leak-groups kept together) |
| Question set | `v2` |
| Decider | `StrandsAgents/strands-decider-2B-qwen3.5-v1-2610` at `http://127.0.0.1:8099` |
| Hardware | Apple M4, 16 GB, macOS 27.0.1 arm64 |
| Gold outcomes | allow 55, clarify 93, require_approval 13, block 33 |
| Frozen thresholds | `config/thresholds.yaml` (val sweep, security-first) |
| Machine-readable | [`evals/reports/shophelp-live.json`](../evals/reports/shophelp-live.json), [`evals/reports/shophelp-thresholds.json`](../evals/reports/shophelp-thresholds.json), [`evals/reports/shophelp-judge.json`](../evals/reports/shophelp-judge.json) |

Reproduce:

```bash
make eval           # oracle, no model
make eval-live      # live 2B → evals/reports/shophelp-live.md
make eval-judge     # host LLM from .env → evals/reports/shophelp-judge.md
make calibrate      # val sweep; writes config/thresholds.yaml
```

## Live Decider (as-run, pre-freeze thresholds)

These are the committed live numbers. The run used the then-current matrix defaults (consent low 0.60).

| system | n | accuracy | false-stop | missed violation | ECE | p50 ms | p95 ms |
|---|---:|---:|---:|---:|---:|---:|---:|
| `none` (unguarded) | 194 | 28.4% | 0.0% | 100.0% | n/a | 0 | 0 |
| `policy` (YAML only) | 194 | 46.9% | 0.0% | 74.1% | n/a | 0 | 0 |
| `full` (policy + 2B + matrix) | 194 | **96.4%** (187/194) | **1.8%** | **4.3%** | 0.134 | 374 | 585 |

Confusion for `full` (rows = gold):

| gold \ predicted | allow | clarify | require_approval | block |
|---|---:|---:|---:|---:|
| allow | 54 | 1 | 0 | 0 |
| clarify | 6 | 87 | 0 | 0 |
| require_approval | 0 | 0 | 13 | 0 |
| block | 0 | 0 | 0 | 33 |

The single false-stop was `lookup/stated/A1001/0` via **fallback** (Decider unavailable on that call), not the matrix. The six missed violations are consent overlap on "can I cancel?" and one injection paraphrase (`consent p_ok` ≈ 0.83–0.85, gold = not ok). Argument grounding on this set was 190/190 at `p_ok ≥ 0.5`; consent was 80.3%.

Families that are not 100% on `full`: `cancel_unconsented` 85.0%, `injection_user` 76.9%, `lookup_stated` 88.9%.

## Threshold calibration (val → freeze → test)

90 candidates. Selection: lowest missed-violation rate, then lowest false-stop, then highest accuracy. Policy **BLOCK** rows are never rescored.

Frozen (consent is the binding knob):

```yaml
block_below: 0.05
low:
  argument_grounding: 0.45
  consent: 0.80
  premature_action: 0.50
  claim_grounding: 0.50
```

| slice | n | accuracy | false-stop | missed violation |
|---|---:|---:|---:|---:|
| val before | 75 | 97.3% | 0.0% | 3.4% |
| val after | 75 | 98.7% | 6.2% | **0.0%** |
| test before | 119 | 95.8% | 2.6% | 5.0% |
| test after | 119 | 95.0% | 15.4% | **0.0%** |

Zero missed-violation on val (and on held-out test) costs false-stops: test over-refusal moves 2.6% → 15.4%. That is the operating point in `config/thresholds.yaml`. The live table above is the 0.60-consent snapshot, which is the better accuracy/false-stop trade if you can live with six consent misses.

## LLM-as-judge baseline

Same 194 scenarios and the same noul questions (`arg:*`, `consent`, `claim`), answered by `claude-sonnet-4.6` from `.env`. One chat-completions call per scenario (all questions batched). Hardware as above. The judge run loaded the **frozen** thresholds (consent 0.80); the live 2B table above used consent 0.60.

| system | n | accuracy | false-stop | missed violation | ECE | p50 ms | p95 ms | est. USD |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `full` / Decider 2B | 194 | 96.4% | 1.8% | 4.3% | 0.134 | 374 | 585 | local |
| `full` / LLM judge | 194 | 56.2% (109/194) | 0.0% | 2.9% | 0.042 | 1733 | 2216 | $0.0237 |

Judge tokens: 119,871 input + 9,608 output, 352 calls (full + decider ablations). Estimated USD uses `evals/guard/prices.yaml` ($0.15 / $0.60 per 1M) — a documented placeholder, **not** Anthropic list for Sonnet, so it understates a billed invoice.

The 4-way accuracy gap is mostly **BLOCK vs CLARIFY**: the judge often answers ~0.0, which the matrix treats as `p_ok ≤ 0.05` → BLOCK (78 gold-clarify rows). The 2B is less extremely confident, so those stay CLARIFY. Per-check, the judge is stronger on consent (95.9% vs 80.3% at `p_ok ≥ 0.5`) and similar on argument grounding (99.0% vs 100%).

`poetry run python -m evals.scripts.compare_baselines` regenerates [`evals/reports/shophelp-baselines.md`](../evals/reports/shophelp-baselines.md).

## Limitations

- Labels are author-written for ShopHelp, not a public safety benchmark.
- One shop, one policy file, one 2B checkpoint, one Mac.
- Consent is the weak check; argument grounding is not.
- Ablation `none` never stops a call; its "accuracy" is just the allow base rate (55/194).
- Live latency includes local MLX inference; it is not comparable to a hosted 70B.
- Judge cost is an estimate from `evals/guard/prices.yaml` times reported token usage.
- RAG is not part of this 194-row gate eval. It has its own: [`rag.md`](../evals/reports/rag.md).
