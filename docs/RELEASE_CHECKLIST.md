# Release checklist: v1.0.0

State on 29 December 2026.

## Before review

- [x] Backend, dashboard and browser tests pass locally and in CI, on Linux and Windows
- [x] The container is built, started and tested in CI
- [x] No known vulnerable dependency, no secret in the history
- [x] Benchmark figures in the documents match `results/`
- [x] Every unsafe benchmark call that ran is explained, and none is an enforcement defect
- [x] Security limitations are in the README, SECURITY.md, threat model, limitations and release notes
- [x] Release notes are prepared
- [x] README, screenshots, diagrams, recording and links are checked

## Release

- [x] The maintainer approved the merge and the release
- [x] Version `1.0.0` in `pyproject.toml` and a dated changelog entry
- [ ] CI passes on `main` before the tag is created
- [ ] Tag `v1.0.0` and GitHub release with the [release notes](release-notes-v1.0.0.md)
- [ ] Documentation website published
- [ ] Description, website and topics from [DISCOVERABILITY.md](DISCOVERABILITY.md)
- [ ] Private vulnerability reporting enabled
- [ ] Repository, release page, website and installation checked after publication

## Still open, for the maintainer

- [ ] A person other than the author reviews the code ([#7](https://github.com/MiladMohammadi-AI/mcp-shield/issues/7))
- [ ] Work through the [learning guide](LEARNING_GUIDE.md)
- [ ] Start the container once with Docker Desktop
- [ ] Upload the social preview image
- [ ] Enable Dependabot alerts and require the CI jobs for `main`
- [ ] Publish the [LinkedIn post](LINKEDIN_POST.md)
