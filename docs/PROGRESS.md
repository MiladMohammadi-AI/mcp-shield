# Progress

Status of the phases in the [roadmap](ROADMAP.md), 29 December 2026. Evidence per criterion is in the [final report](FINAL_REPORT.md).

| Phase | Status |
| --- | --- |
| 1. Foundations | Done |
| 2. Core engine | Done |
| 3. Gateway | Done |
| 4. API and dashboard | Done |
| 5. Examples | Done |
| 6. Evaluation | Done. The held-out set has been used for two versions of the rules and must not be used for tuning |
| 7. Delivery | Done, except that the container was never built, because Docker is not available on the development machine |
| 8. Review | Done. A security review confirmed 23 defects, all fixed and tested. Waiting for the maintainer's approval to push, tag and publish |

## Next steps for the maintainer

1. Work through the [learning guide](LEARNING_GUIDE.md).
2. Push the branch and wait for CI. The `container` job verifies the Docker set-up for the first time.
3. Enter the [repository settings](DISCOVERABILITY.md).
4. Tag `v1.0.0` and publish the [release notes](release-notes-v1.0.0.md).
5. Start the documentation workflow, then publish the LinkedIn post.
