# How to evaluate an MCP security gateway

These questions apply to any product, including this one.

**1. Were the test cases unseen?** Rules always do well on the examples they were written for. MCP Shield blocks 95% of its own development examples and 42% of unseen ones. Ask for the second kind of number, and how the data was kept apart.

**2. Who says a call was stopped?** The gateway's own answer is not proof. Let the server log what it executed and compare.

**3. What does it break?** A gateway that denies everything has a perfect block rate. Ask for the share of legitimate calls that still work.

**4. What does each layer add?** Measure inspection, policy and both together, and always include a run without the gateway.

**5. What happens on failure?** Stop the database, crash a server, send invalid input. Nothing should run.

**6. Can approvals be cheated?** Change an argument after approval, replay it, send ten copies at once.

**7. How much time does it add?** Look at the median and the 95th percentile, on your own hardware.

**8. What is not covered?** If the answer is "nothing", be careful.

To use this project's harness with your own cases, copy the format of `benchmarks/datasets/train_tools.json`, and keep one part that you never look at while tuning. The [methodology](../benchmark-methodology.md) lists what can go wrong.
