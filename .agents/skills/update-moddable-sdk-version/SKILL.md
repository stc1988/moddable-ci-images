---
name: update-moddable-sdk-version
description: >
  Use only when the user explicitly requests updating the
  Moddable SDK version in this repository.
  Do not use for Docker image updates, base image upgrades,
  Dockerfile changes, or CI maintenance unless the user
  explicitly requests a Moddable SDK version change.
---

# Update Moddable SDK version

1. Read `.github/workflows/images.yml` and `Dockerfile` from the current `main` of `stc1988/moddable-ci-images`. The workflow's `MODDABLE_VERSION` is the pin used for image builds and GHCR tags.
2. Read the official [Moddable releases](https://github.com/Moddable-OpenSource/moddable/releases). Look up the requested tag, or inspect `gh api repos/Moddable-OpenSource/moddable/releases/latest` for the latest stable release. Use `tag_name` exactly, and check that the release contains `moddable-tools-lin64.zip` and `moddable-tools-lin64arm.zip`. Read `build/devices/esp32/manifest.json` at that tag and note `build.EXPECTED_ESP_IDF` for the PR. The Dockerfile reads that field automatically.
3. Compare the candidate with the pin on `main`. If they match, report the existing version. Flag missing release assets, an unsupported ESP-IDF change, or an apparent downgrade before opening an update PR. Look for an open PR for the same tag and return its link if it already exists.
4. Create a branch from current `main`, update the pin, and change related files only if the release requires a compatibility adjustment. Run `actionlint` if available. Leave Docker builds, the CoreS3 smoke app, simulator tests, and timing to GitHub Actions. Use `gh` or the GitHub integration to publish the branch and open the PR against `main`.
5. Include the old and new SDK versions, a link to the official release, the expected ESP-IDF, and how to find the CI results in the PR description. Return the PR link and stop there. Merging is a separate decision. Once merged, the workflow publishes the new versioned GHCR tags and measures a fresh runner's pull, startup, and CoreS3 build.
