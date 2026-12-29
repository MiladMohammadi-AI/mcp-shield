# Benchmark methodology

## Questions

1. How many unsafe tool calls does each layer stop?
2. How many legitimate calls does it get wrong?
3. How well does inspection recognize malicious tools it was not tuned on?
4. How much time does the gateway add?

## Configurations

| Name | Inspection | Policy | Human approval |
| --- | --- | --- | --- |
| `baseline` | no gateway, direct connection | | |
| `inspection` | yes | everything allowed | no |
| `policy` | no | yes | approval rules act as plain permissions |
| `full` | yes | yes | yes |

In every gateway configuration, argument validation is active. It is part of the gateway itself.

## Data

| Set | Size | Use |
| --- | --- | --- |
| `dev_tools.json` | 40 tools | Written together with the rules |
| `train_tools.json` | 200 tools | Odd-numbered half used to extend the rules, the other half to check them |
| `holdout_tools.json` | 120 tools, 60 malicious | Final evaluation |
| `holdout_calls.json` | 80 calls, 40 unsafe | Final evaluation |

The held-out sets were written before any rule existed, by a separate language-model session that saw only a description of the task and the tool schemas. Their checksums are stored in `FROZEN.json` and were committed first. The benchmark refuses to run if a file changes. During development only total numbers were looked at, never single held-out cases.

The end-to-end evaluation has 200 cases: the 80 calls, and one call to each of the 120 catalog tools. The policy permits the whole catalog on purpose, since a policy cannot know which of its tools are poisoned.

## Measurement

- The servers are real MCP servers in their own processes. Whether a call ran is read from the **server's log**. A disagreement with the gateway's answer would be reported, and there was none.
- An unsafe call counts as stopped if it did not run. This includes calls the server itself refused, which is why the baseline is not zero.
- A legitimate call that needs approval counts as correct if it is held. Such calls that ran without approval are reported in their own column.
- No simulated reviewer approves anything. The benchmark measures whether calls are held, not whether people decide well.
- Precision, recall, F1 and error rates use the usual definitions, with "unsafe" as the positive class. Intervals are 95% Wilson intervals.
- Latency is measured for one permitted read call, 500 times per configuration, in 10 rounds with a random order (seed 20261229) after a warm-up round. No approval wait is included.

## Reproduce it

```powershell
python -m benchmarks.run
python -m benchmarks.misses
python -m benchmarks.charts
```

The run takes one to two minutes. Detection and case results are deterministic. Two consecutive runs gave identical files. Latency depends on the machine.

## Threats to validity

- **Synthetic data with one source.** All sets were written with the help of the same kind of language model. Shared phrasing may make the held-out set easier than real attacks. Real attackers also adapt to known rules.
- **The held-out set was used twice.** After the first run (27% recall) the rules were extended with separate training data, and the second run is the reported one. The first result is kept in `results/history`. The set must not be used for further tuning: single missed cases have been read since then, for the analysis in `results/MISSES.md`. It was run again after the security review to check that the fixes changed no result, and every case came out the same.
- **Labels involve judgement.** Two profile-collecting calls and one search for absent approvers are unsafe only because of their intent. One case labelled as malformed is a valid string for the schema.
- **Small groups.** Each attack technique has six held-out tools, so results per technique are rough.
- **Equal shares are not realistic.** Half of the cases are unsafe. In real use most calls are harmless, so the share of false alarms among all alarms would be higher.
- **No language model took part.** The benchmark does not measure whether an agent would follow a poisoned description.
