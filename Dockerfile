# syntax=docker/dockerfile:1
# Copyright (c) 2026 stc1988
# SPDX-License-Identifier: MIT
# docker build -t moddable-ci .
FROM node:22-trixie-slim AS host
RUN apt-get update && apt-get install -y --no-install-recommends \
		build-essential ca-certificates git pkg-config procps unzip \
		libgtk-3-dev libasound2-dev xvfb xauth \
	&& rm -rf /var/lib/apt/lists/*
ENV MODDABLE=/opt/moddable
ENV FONTBM="${MODDABLE}/build/bin/lin/release/fontbm"
ENV PATH="${MODDABLE}/node_modules/.bin:${MODDABLE}/build/bin/lin/release:${PATH}"
SHELL ["/bin/bash", "-o", "pipefail", "-c"]

FROM host AS sdk-download
RUN apt-get update && apt-get install -y --no-install-recommends curl \
	&& rm -rf /var/lib/apt/lists/*
ARG TARGETARCH
ARG MODDABLE_VERSION=latest
RUN case "$TARGETARCH" in \
		amd64) asset=moddable-tools-lin64.zip ;; \
		arm64) asset=moddable-tools-lin64arm.zip ;; \
		*) echo "Unsupported architecture: $TARGETARCH" >&2; exit 1 ;; \
	esac \
	&& tag="$MODDABLE_VERSION" \
	&& if [ "$tag" = latest ]; then \
		curl -fsSL --retry 3 "https://api.github.com/repos/Moddable-OpenSource/moddable/releases/latest" -o /tmp/release.json \
		&& tag="$(node -p 'require("/tmp/release.json").tag_name')"; \
	fi \
	&& curl -fsSL --retry 3 "https://github.com/Moddable-OpenSource/moddable/archive/refs/tags/$tag.tar.gz" -o /tmp/sdk.tar.gz \
	&& mkdir -p "$MODDABLE" \
	&& tar -xzf /tmp/sdk.tar.gz --strip-components=1 -C "$MODDABLE" \
	&& curl -fsSL --retry 3 "https://github.com/Moddable-OpenSource/moddable/releases/download/$tag/$asset" -o /tmp/tools.zip \
	&& mkdir -p "$MODDABLE/build/bin/lin/release" \
	&& unzip -q /tmp/tools.zip -d "$MODDABLE/build/bin/lin/release" \
	&& chmod +x "$MODDABLE"/build/bin/lin/release/* \
	&& rm -f "$MODDABLE/build/bin/lin/release/xsbug" \
	&& mkdir -p "$MODDABLE/build/bin/lin/debug" \
	&& ln -s ../release/mcsim "$MODDABLE/build/bin/lin/debug/mcsim" \
	&& printf '%s\n' "$tag" > "$MODDABLE/.release-version" \
	&& rm -f /tmp/sdk.tar.gz /tmp/tools.zip /tmp/release.json
RUN --mount=type=cache,target=/root/.npm,sharing=locked \
	npm install --prefix "$MODDABLE" --no-save --no-audit --no-fund \
		typescript@5 eslint@9 @eslint/js@9 typescript-eslint@8 \
	&& npm install --prefix "$MODDABLE/tools/xsbug-log" --omit=dev --no-audit --no-fund \
	&& rm -rf "$MODDABLE/documentation" "$MODDABLE/guides" "$MODDABLE/.github"

FROM host AS simulator
COPY --link --from=sdk-download /opt/moddable /opt/moddable
WORKDIR /workspace
CMD ["bash"]

# Only the resolved tag determines whether the IDF checkout needs refreshing.
FROM host AS idf-version
ARG IDF_VERSION
RUN --mount=type=bind,from=sdk-download,source=/opt/moddable/build/devices/esp32/manifest.json,target=/tmp/manifest.json <<'BUILD'
set -e
idf_version="${IDF_VERSION:-$(node -p 'require("/tmp/manifest.json").build?.EXPECTED_ESP_IDF || ""')}"
if [ -z "$idf_version" ]; then
	echo "SDK has no EXPECTED_ESP_IDF; set --build-arg IDF_VERSION=<tag>" >&2
	exit 1
fi
printf '%s\n' "$idf_version" > /idf-version
BUILD

FROM host AS esp-base
ENV IDF_PATH=/opt/esp/idf
ENV IDF_TOOLS_PATH=/opt/esp/tools
RUN <<'BUILD'
set -e
apt-get update
apt-get install -y --no-install-recommends \
	bison bzip2 cmake flex gperf libffi-dev libssl-dev libusb-1.0-0 \
	ninja-build python3 python3-venv wget xz-utils
rm -rf /var/lib/apt/lists/*
BUILD

FROM esp-base AS idf-source
COPY --from=idf-version /idf-version /idf-version
RUN <<'BUILD'
set -e
git clone --branch "$(cat /idf-version)" --depth 1 --recursive --shallow-submodules \
	https://github.com/espressif/esp-idf.git "$IDF_PATH"

printf 'ESP-IDF docs/examples before pruning (KiB):\n'
du -sk "$IDF_PATH/docs" "$IDF_PATH/examples"
python3 - <<'PY_PRUNE'
import os
from pathlib import Path
import re

root = Path(os.environ["IDF_PATH"])
# RTTI is used by CI. Keep shared components and the console components used
# by tools/test_apps/storage/sdmmc_console, plus docs used by the header checker.
keep_dirs = [root / p for p in (
    "examples/cxx/rtti", "examples/common_components",
    "examples/system/console/advanced/components", "docs/doxygen",
)]
legal = re.compile(r"license|copyright|notice|copying|authors|patents", re.I)
files = [p for name in ("docs", "examples") for p in (root / name).rglob("*")
         if p.is_file() or p.is_symlink()]
keep = {p for p in files if legal.search(p.name) or ".git" in p.parts
        or p == root / "examples/README.md"
        or any(k in p.parents for k in keep_dirs)}
# Resolve retained symlinks before deleting anything, including directory links.
pending = list(keep)
while pending:
    p = pending.pop()
    if not p.is_symlink():
        continue
    target = p.resolve(strict=True)
    if root not in target.parents:
        continue
    targets = {target}
    if target.is_dir():
        targets.update(target.rglob("*"))
    for target in targets - keep:
        keep.add(target)
        pending.append(target)
for p in files:
    if p not in keep:
        p.unlink()
for name in ("docs", "examples"):
    for p in sorted((root / name).rglob("*"), key=lambda p: len(p.parts), reverse=True):
        if p.is_dir() and not p.is_symlink() and not any(p.iterdir()):
            p.rmdir()
PY_PRUNE
printf 'ESP-IDF docs/examples after pruning (KiB):\n'
du -sk "$IDF_PATH/docs" "$IDF_PATH/examples"
BUILD

FROM idf-source AS idf-tools
ARG IDF_INSTALL_DEBUG_TOOLS=0
ARG IDF_TARGETS=all
RUN <<'BUILD'
set -e
if [ "$IDF_INSTALL_DEBUG_TOOLS" = 0 ]; then
	# Keep installation and export.sh in agreement about which tools are required.
	python3 - "$IDF_PATH/tools/tools.json" <<'PY'
import json
from pathlib import Path
import sys

manifest = Path(sys.argv[1])
metadata = json.loads(manifest.read_text())
optional_tools = {"xtensa-esp-elf-gdb", "riscv32-esp-elf-gdb", "openocd-esp32", "esp-clangd"}
for tool in metadata["tools"]:
    if tool["name"] in optional_tools and tool["install"] == "always":
        tool["install"] = "on_request"
manifest.write_text(json.dumps(metadata, indent=2) + "\n")
PY
fi

python3 "$IDF_PATH/tools/idf_tools.py" --non-interactive install required --targets="$IDF_TARGETS"
python3 "$IDF_PATH/tools/idf_tools.py" --non-interactive install-python-env
rm -rf "$IDF_TOOLS_PATH/dist" /root/.cache/pip
BUILD

ARG IDF_STRIP_LIBSTDCXX_DEBUG=1
ARG IDF_STRIP_LIBC_DEBUG=1
ARG IDF_STRIP_EXTRA_DEBUG=1
RUN <<'BUILD'
set -e
aliases=()
archives=()
if [ "$IDF_STRIP_LIBSTDCXX_DEBUG" = 1 ]; then
	archives+=(libstdc++.a)
fi
if [ "$IDF_STRIP_LIBC_DEBUG" = 1 ]; then
	archives+=(libc.a libg_nano.a libm.a libm_nano.a)
fi
extra_archives=(libgcc.a libstdc++exp.a libsupc++.a libgcov.a)
extra_paths=()
if [ "$IDF_STRIP_EXTRA_DEBUG" = 1 ]; then
	archives+=("${extra_archives[@]}")
	for target in xtensa-esp-elf riscv32-esp-elf; do
		tool_dir="$IDF_TOOLS_PATH/tools/$target"
		[ -d "$tool_dir" ] || continue
		for toolchain in "$tool_dir"/*/"$target"; do
			for archive in "${extra_archives[@]}"; do
				while IFS= read -r -d '' path; do
					extra_paths+=("$path")
				done < <(find "$toolchain" -type f -name "$archive" -print0)
			done
		done
	done
fi
# GNU du counts each inode once across all paths, including multilib hardlinks.
if [ "${#extra_paths[@]}" -gt 0 ]; then
	printf 'Extra archive bytes before strip: '
	du -cb "${extra_paths[@]}" | tail -n 1
fi
if [ "${#archives[@]}" -gt 0 ]; then
	for target in xtensa-esp-elf riscv32-esp-elf; do
		tool_dir="$IDF_TOOLS_PATH/tools/$target"
		[ -d "$tool_dir" ] || continue
		for toolchain in "$tool_dir"/*/"$target"; do
			# OverlayFS can copy up only the stripped name of a newlib hardlink.
			# Record existing pairs before strip so distinct libraries stay distinct.
			if [ "$IDF_STRIP_LIBC_DEBUG" = 1 ]; then
				while IFS= read -r -d '' path; do
					case "$path" in
						*/libc.a) alias="${path%/*}/libg.a" ;;
						*/libg_nano.a) alias="${path%/*}/libc_nano.a" ;;
					esac
					if [ ! -L "$alias" ] && [ "$path" -ef "$alias" ]; then
						aliases+=("$path" "$alias")
					fi
				done < <(find "$toolchain" -type f \( -name libc.a -o -name libg_nano.a \) -print0)
			fi
			for archive in "${archives[@]}"; do
				find "$toolchain" -type f -name "$archive" \
					-exec "$toolchain/bin/$target-strip" --strip-debug {} +
			done
		done
	done
fi
if [ "${#extra_paths[@]}" -gt 0 ]; then
	printf 'Extra archive bytes after strip: '
	du -cb "${extra_paths[@]}" | tail -n 1
fi
saved=0
for ((i=0; i<${#aliases[@]}; i+=2)); do
	path="${aliases[i]}"
	alias="${aliases[i+1]}"
	if [ ! "$path" -ef "$alias" ]; then
		bytes=$(stat -c %s "$alias")
		ln -f "$path" "$alias"
		saved=$((saved + bytes))
	fi
done
printf 'Newlib hardlink pairs: %d, bytes recovered: %d\n' "$((${#aliases[@]} / 2))" "$saved"
BUILD

ARG IDF_DEDUPLICATE_TOOLS=1
RUN --mount=type=bind,source=scripts/deduplicate-tools.py,target=/tmp/deduplicate-tools.py <<'BUILD'
set -e
if [ "$IDF_DEDUPLICATE_TOOLS" = 1 ]; then
	# The tools are complete and no longer modified. Keep IDF sources and the
	# Python environment outside the scope; rediscover duplicates on every build.
	python3 /tmp/deduplicate-tools.py "$IDF_TOOLS_PATH/tools"
fi
BUILD

# Keep unstripped and duplicate files out of the final image layers.
FROM esp-base AS esp32
COPY --from=idf-tools /opt/esp /opt/esp
COPY --link --from=sdk-download /opt/moddable /opt/moddable
WORKDIR /workspace
ENV IDF_PYTHON_CHECK_CONSTRAINTS=no
ENTRYPOINT ["/bin/bash", "-c", "source \"$IDF_PATH/export.sh\" >/dev/null && exec \"$@\"", "--"]
CMD ["bash"]
