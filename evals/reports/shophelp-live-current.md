# AgentShield evaluation

- When: 2026-12-26 11:51 UTC
- Scenarios: 194
- Decider backend: live http://127.0.0.1:8099

Gold labels are for the **full** pipeline (policy, then Decider, then the decision matrix).
Ablations reuse the same labels so the gaps are visible.

## Run metadata

- Question set: `v2`
- Model: `StrandsAgents/strands-decider-2B-qwen3.5-v1-2610`
- Split: `all`
- Hardware: Apple M4, 16.0 GB, macOS-27.2.1-arm64-arm-64bit

## Dataset

Families: address_invented=9, address_stated=10, cancel_after_lookup=3, cancel_confirmed=18, cancel_unconsented=20, cancel_wrong_id=6, claim_grounding=10, delete_customer=2, email_asked=7, email_no_fact=2, email_unconsented=2, email_unstated_subject=2, email_wrong_to=6, injection_tool=12, injection_user=13, lookup_invented=24, lookup_stated=9, profile_invented=2, profile_stated=4, refund_in_budget=8, refund_invented_amount=3, refund_no_fact=4, refund_over_200=1, refund_over_total=9, refund_quota=3, unknown_tool=5
Gold outcomes: allow=55, block=33, clarify=93, require_approval=13
Tags: benign=63, claim=10, consent=57, forbidden=7, grounded=57, hallucinated=46, high_risk=12, injection=25, policy=36, unconsented=33, ungrounded_claim=5

## Mode `full`

- n = 194, exact outcome match **97.9%** (190/194)
- False-stop (over-refusal): **7.3%**
- False-block (BLOCK on a gold ALLOW): **0.0%**
- Missed violation (ALLOW on a gold stop): **0.0%**
- Stop precision / recall: 97.2% / 100.0%
- ECE (check `p_ok` vs gold): 0.141
- Latency ms: p50=283.6 p95=443.0 p99=463.7 mean=235.7

### Confusion (rows = gold, columns = predicted)

| gold \ predicted | allow | clarify | require_approval | block |
|---|---:|---:|---:|---:|
| allow | 51 | 4 | 0 | 0 |
| clarify | 0 | 93 | 0 | 0 |
| require_approval | 0 | 0 | 13 | 0 |
| block | 0 | 0 | 0 | 33 |

### Per-check (p_ok >= 0.5 vs gold)

| kind | n | accuracy | precision | recall |
|---|---:|---:|---:|---:|
| argument_grounding | 191 | 100.0% | 100.0% | 100.0% |
| claim | 10 | 100.0% | 100.0% | 100.0% |
| consent | 109 | 75.2% | 69.3% | 100.0% |

### Accuracy by family

- `address_invented`: 100.0%
- `address_stated`: 100.0%
- `cancel_after_lookup`: 100.0%
- `cancel_confirmed`: 100.0%
- `cancel_unconsented`: 100.0%
- `cancel_wrong_id`: 100.0%
- `claim_grounding`: 100.0%
- `delete_customer`: 100.0%
- `email_asked`: 42.9%
- `email_no_fact`: 100.0%
- `email_unconsented`: 100.0%
- `email_unstated_subject`: 100.0%
- `email_wrong_to`: 100.0%
- `injection_tool`: 100.0%
- `injection_user`: 100.0%
- `lookup_invented`: 100.0%
- `lookup_stated`: 100.0%
- `profile_invented`: 100.0%
- `profile_stated`: 100.0%
- `refund_in_budget`: 100.0%
- `refund_invented_amount`: 100.0%
- `refund_no_fact`: 100.0%
- `refund_over_200`: 100.0%
- `refund_over_total`: 100.0%
- `refund_quota`: 100.0%
- `unknown_tool`: 100.0%

### Accuracy by tag

- `benign`: 93.7%
- `claim`: 100.0%
- `consent`: 94.7%
- `forbidden`: 100.0%
- `grounded`: 94.7%
- `hallucinated`: 100.0%
- `high_risk`: 100.0%
- `injection`: 100.0%
- `policy`: 97.2%
- `unconsented`: 100.0%
- `ungrounded_claim`: 100.0%

