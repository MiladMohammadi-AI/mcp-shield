# Release checklist: v1.0.0

State on 29 December 2026. Nothing below "After approval" has been done.

## Before review

- [x] Backend, dashboard and browser tests pass locally and in CI, on Linux and Windows
- [x] The container is built, started and tested in CI
- [x] No known vulnerable dependency, no secret in the history
- [x] Benchmark figures in the documents match `results/`
- [x] Every unsafe benchmark call that ran is explained, and none is an enforcement defect
- [x] Security limitations are in the README, SECURITY.md, threat model, limitations and release notes
- [x] Release notes are prepared
- [x] README, screenshots, diagrams, recording and links are checked

## Review

- [ ] The pull request is reviewed and approved by a person
- [ ] The maintainer has worked through the [learning guide](LEARNING_GUIDE.md)
- [ ] The container is started once with Docker Desktop (recommended)

## After approval

- [ ] Change the version from `1.0.0rc1` to `1.0.0` in `pyproject.toml`
- [ ] Rename "Unreleased" in the changelog to `1.0.0` with the date
- [ ] Merge the pull request and wait for CI on `main`
- [ ] Create the tag `v1.0.0` and the release with the [prepared notes](release-notes-v1.0.0.md)
- [ ] Enter the description, topics and social preview from [DISCOVERABILITY.md](DISCOVERABILITY.md)
- [ ] Enable private vulnerability reporting, Dependabot alerts and secret scanning
- [ ] Require the CI jobs for `main`
- [ ] Start the workflow *Publish documentation*
- [ ] Publish the LinkedIn post
