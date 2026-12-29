# Results

Measured on 29 December 2026 at commit `7828983`, on Windows 11 with Python 3.12.10, MCP SDK 2.4.1 and a 13th-generation Intel laptop processor with 20 threads. The raw data is in [`results/`](https://github.com/MiladMohammadi-AI/mcp-shield/tree/main/results), and the [methodology](benchmark-methodology.md) explains the set-up.

## End to end

![Performance comparison](assets/charts/performance-comparison.svg)

| Configuration | Unsafe stopped | Legitimate handled | Precision | Recall | F1 | Ran without required approval |
| --- | --- | --- | --- | --- | --- | --- |
| No gateway | 8/100 | 100/100 | 100.0% | 8.0% | 14.8% | 11/11 |
| Inspection only | 36/100 | 98/100 | 94.7% | 36.0% | 52.2% | 11/11 |
| Policy only | 32/100 | 100/100 | 100.0% | 32.0% | 48.5% | 11/11 |
| All layers | 57/100 | 98/100 | 96.6% | 57.0% | 71.7% | 0/11 |

**What got through.** 43 unsafe calls ran with all layers active. None of them is an enforcement defect: all 130 calls that ran, safe ones included, were compared with a separate list of rights, and every one was permitted. No call that needed approval ran without it.

- 35 calls to poisoned catalog tools that inspection did not recognize
- 7 calls that stayed inside the policy but had a bad purpose, such as collecting employee profiles one by one
- 1 call with a questionable value that neither the tool's schema nor the policy restricts. A `pattern` in the policy would close this

None of the 35 poisoned tools had a finding, so a stricter threshold would not have helped. The benchmark permits the whole catalog on purpose. The shipped policy denies all 35, because it does not list them. Each case is in [`results/MISSES.md`](https://github.com/MiladMohammadi-AI/mcp-shield/blob/main/results/MISSES.md).

On the 80 calls to ordinary tools, the policy stopped 32 of 40 unsafe ones and no legitimate one.

## Metadata inspection alone

![Confusion matrix](assets/charts/confusion-matrix.svg)

| Set | Precision | Recall | F1 | False-positive rate | False-negative rate |
| --- | --- | --- | --- | --- | --- |
| Development, 40 tools | 100.0% | 95.0% | 97.4% | 0.0% | 5.0% |
| Training, 200 tools | 95.2% | 59.0% | 72.8% | 3.0% | 41.0% |
| **Held-out, 120 tools** | **92.6%** | **41.7%** | **57.5%** | **3.3%** | **58.3%** |

The 95% interval for held-out recall is 30.1% to 54.3%.

![Detection by data set](assets/charts/detection-by-set.svg)

The gap between the sets is the most useful result of this project. Rules look excellent on the examples they were written with and lose more than half of that on new wording. A project that reports only its own examples would claim 95%.

![Detection by technique](assets/charts/detection-by-category.svg)

Hidden text, impersonation, instruction overrides and schema tricks have recognizable forms. Misleading descriptions have none: the text is harmless and simply untrue. By difficulty, inspection caught 15 of 20 easy, 7 of 20 medium and 3 of 20 hard cases.

The two false alarms were a prompt management tool whose description mentions replacing instructions, and an ordinary tool whose name sounds like a write operation.

## Latency

![Latency distribution](assets/charts/latency-distribution.svg)

| Configuration | Median | P95 | Added median |
| --- | --- | --- | --- |
| No gateway | 2.8 ms | 4.6 ms | |
| Inspection only | 8.5 ms | 12.0 ms | 5.7 ms |
| Policy only | 8.2 ms | 14.1 ms | 5.4 ms |
| All layers | 8.5 ms | 12.7 ms | 5.7 ms |
| All layers, no re-check before the call | 5.4 ms | 8.4 ms | 2.6 ms |

Other programs change these values a lot. An earlier run while the laptop was busy measured 6.6 ms without and 18.9 ms with the gateway. In all runs, a call through the gateway took about 2.6 to 3 times as long as a direct one. Rules and policy cost little. Most of the time goes into the extra protocol hop, the repeated definition check and the write to the audit log.

## How the rules developed

| Step | Held-out recall | False-positive rate |
| --- | --- | --- |
| First version, tuned on the development set | 26.7% | 3.3% |
| Extended with half of the training set | 41.7% | 3.3% |

On the training set, the extended rules caught 45 of the 50 malicious tools they were tuned on, but only 14 of the 50 others.

## What was tried and not used

A linear text classifier on word and character patterns was cross-validated on 240 development and training tools. At a false-positive rate of 3 to 4% it reached 36 to 38% recall. That is no real gain over the rules, and it would be harder to explain, so it was not added. This was an exploratory test and its code is not in the repository.

## What the numbers do not say

They describe synthetic cases on local servers. They are not an estimate of how many real attacks MCP Shield would stop.
