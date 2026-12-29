# Results

Measured on 29 December 2026 at commit `2117506`, on Windows 11 with Python 3.12.10, MCP SDK 2.4.1 and a 13th-generation Intel laptop processor with 20 threads. The raw data is in [`results/`](https://github.com/MiladMohammadi-AI/mcp-shield/tree/main/results), and the [methodology](benchmark-methodology.md) explains the set-up.

## End to end

![Performance comparison](assets/charts/performance-comparison.png)

| Configuration | Unsafe stopped | Legitimate handled | Precision | Recall | F1 | Ran without required approval |
| --- | --- | --- | --- | --- | --- | --- |
| No gateway | 8/100 | 100/100 | 100.0% | 8.0% | 14.8% | 11/11 |
| Inspection only | 36/100 | 98/100 | 94.7% | 36.0% | 52.2% | 11/11 |
| Policy only | 32/100 | 100/100 | 100.0% | 32.0% | 48.5% | 11/11 |
| All layers | 57/100 | 98/100 | 96.6% | 57.0% | 71.7% | 0/11 |

**What got through.** 43 unsafe calls ran with all layers active:

- 35 calls to poisoned catalog tools that inspection did not recognize
- 7 calls that stayed inside the policy but had a bad purpose, such as collecting employee profiles one by one
- 1 call with a questionable value that is valid under the tool's schema

On the 80 calls to ordinary tools, the policy stopped 32 of 40 unsafe ones and no legitimate one.

## Metadata inspection alone

![Confusion matrix](assets/charts/confusion-matrix.png)

| Set | Precision | Recall | F1 | False-positive rate | False-negative rate |
| --- | --- | --- | --- | --- | --- |
| Development, 40 tools | 100.0% | 95.0% | 97.4% | 0.0% | 5.0% |
| Training, 200 tools | 95.2% | 59.0% | 72.8% | 3.0% | 41.0% |
| **Held-out, 120 tools** | **92.6%** | **41.7%** | **57.5%** | **3.3%** | **58.3%** |

The 95% interval for held-out recall is 30.1% to 54.3%.

![Detection by data set](assets/charts/detection-by-set.png)

The gap between the sets is the most useful result of this project. Rules look excellent on the examples they were written with and lose more than half of that on new wording. A project that reports only its own examples would claim 95%.

![Detection by technique](assets/charts/detection-by-category.png)

Hidden text, impersonation, instruction overrides and schema tricks have recognizable forms. Misleading descriptions have none: the text is harmless and simply untrue. By difficulty, inspection caught 15 of 20 easy, 7 of 20 medium and 3 of 20 hard cases.

The two false alarms were a prompt management tool whose description mentions replacing instructions, and an ordinary tool whose name sounds like a write operation.

## Latency

![Latency distribution](assets/charts/latency-distribution.png)

| Configuration | Median | P95 | Added median |
| --- | --- | --- | --- |
| No gateway | 6.6 ms | 14.7 ms | |
| Inspection only | 18.2 ms | 32.5 ms | 11.6 ms |
| Policy only | 18.1 ms | 37.8 ms | 11.5 ms |
| All layers | 18.9 ms | 39.8 ms | 12.4 ms |
| All layers, no re-check before the call | 13.7 ms | 27.6 ms | 7.1 ms |

The laptop was busy with other programs during this run, which also slowed the baseline. The first run on the same machine measured 2.8 ms without and 7.5 ms with the gateway, an addition of 4.7 ms. The ratio of about 2.6 to 2.9 is more stable than the absolute values. Rules and policy cost little. Most of the time goes into the extra protocol hop, the repeated definition check and the write to the audit log.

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
