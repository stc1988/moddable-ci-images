#!/bin/bash
set -euo pipefail

command -v unzip
scratch_dir=$(mktemp -d)
trap 'rm -rf "$scratch_dir"' EXIT

# Deflated ZIP containing nested/check.txt; no zip utility is needed at runtime.
printf '%s' 'UEsDBBQAAAAIAAAAIVzG4K+NHwAAAB0AAAAQAAAAbmVzdGVkL2NoZWNrLnR4dMvNT0lJTMpJ1U3OVCjNq8osUCjOzc9OVShJLS7hAgBQSwECFAMUAAAACAAAACFcxuCvjR8AAAAdAAAAEAAAAAAAAAAAAAAAgAEAAAAAbmVzdGVkL2NoZWNrLnR4dFBLBQYAAAAAAQABAD4AAABNAAAAAAA=' \
  | base64 --decode > "$scratch_dir/check.zip"
unzip -q "$scratch_dir/check.zip" -d "$scratch_dir/extracted"
printf 'moddable-ci unzip smoke test\n' | cmp - "$scratch_dir/extracted/nested/check.txt"
echo 'ZIP extraction passed'
