# syntax=docker/dockerfile:1
# Copyright (c) 2026 Moddable Tech, Inc.
# SPDX-License-Identifier: GPL-3.0-or-later
# docker build -t moddable-ci .
FROM node:22-trixie-slim AS host
RUN apt-get update && apt-get install -y --no-install-recommends \
		build-essential ca-certificates git pkg-config procps \
		libgtk-3-dev libasound2-dev xvfb xauth \
	&& rm -rf /var/lib/apt/lists/*
ENV MODDABLE=/opt/moddable
ENV PATH="${MODDABLE}/node_modules/.bin:${MODDABLE}/build/bin/lin/release:${PATH}"
SHELL ["/bin/bash", "-o", "pipefail", "-c"]

FROM host AS sdk-download
ARG TARGETARCH
ARG MODDABLE_VERSION=latest
RUN apt-get update && apt-get install -y --no-install-recommends curl unzip \
	&& rm -rf /var/lib/apt/lists/* \
	&& case "$TARGETARCH" in \
		amd64) asset=moddable-tools-lin64.zip ;; \
		arm64) asset=moddable-tools-lin64arm.zip ;; \
		*) echo "Unsupported architecture: $TARGETARCH" >&2; exit 1 ;; \
	esac \
	&& release="$MODDABLE_VERSION" \
	&& if [ "$release" != latest ]; then release="tags/$release"; fi \
	&& curl -fsSL --retry 3 "https://api.github.com/repos/Moddable-OpenSource/moddable/releases/$release" -o /tmp/release.json \
	&& tag="$(node -p 'require("/tmp/release.json").tag_name')" \
	&& url="$(node -p 'const a = require("/tmp/release.json").assets.find(a => a.name === process.argv[1]); if (!a) throw new Error(`Missing release asset: ${process.argv[1]}`); a.browser_download_url' "$asset")" \
	&& curl -fsSL --retry 3 "https://github.com/Moddable-OpenSource/moddable/archive/refs/tags/$tag.tar.gz" -o /tmp/sdk.tar.gz \
	&& mkdir -p "$MODDABLE" \
	&& tar -xzf /tmp/sdk.tar.gz --strip-components=1 -C "$MODDABLE" \
	&& curl -fsSL --retry 3 "$url" -o /tmp/tools.zip \
	&& mkdir -p "$MODDABLE/build/bin/lin/release" \
	&& unzip -q /tmp/tools.zip -d "$MODDABLE/build/bin/lin/release" \
	&& chmod +x "$MODDABLE"/build/bin/lin/release/* \
	&& rm -f "$MODDABLE/build/bin/lin/release/xsbug" \
	&& mkdir -p "$MODDABLE/build/bin/lin/debug" \
	&& ln -s ../release/mcsim "$MODDABLE/build/bin/lin/debug/mcsim" \
	&& printf '%s\n' "$tag" > "$MODDABLE/.release-version" \
	&& npm install --prefix "$MODDABLE" --no-save --no-audit --no-fund \
		typescript@5 eslint@9 @eslint/js@9 typescript-eslint@8 \
	&& npm install --prefix "$MODDABLE/tools/xsbug-log" --omit=dev --no-audit --no-fund \
	&& rm -rf "$MODDABLE/documentation" "$MODDABLE/guides" "$MODDABLE/.github"

FROM host AS simulator
COPY --from=sdk-download /opt/moddable /opt/moddable
WORKDIR /workspace
CMD ["bash"]

FROM simulator AS esp32
ARG IDF_VERSION
ARG IDF_TARGETS=all
ENV IDF_PATH=/opt/esp/idf
ENV IDF_TOOLS_PATH=/opt/esp/tools
RUN apt-get update && apt-get install -y --no-install-recommends \
		bison bzip2 cmake flex gperf libffi-dev libssl-dev libusb-1.0-0 \
		ninja-build python3 python3-venv unzip wget xz-utils \
	&& rm -rf /var/lib/apt/lists/* \
	&& idf_version="${IDF_VERSION:-$(node -p 'require(process.env.MODDABLE + "/build/devices/esp32/manifest.json").build?.EXPECTED_ESP_IDF || ""')}" \
	&& if [ -z "$idf_version" ]; then echo "SDK has no EXPECTED_ESP_IDF; set --build-arg IDF_VERSION=<tag>" >&2; exit 1; fi \
	&& git clone --branch "$idf_version" --depth 1 --recursive --shallow-submodules \
		https://github.com/espressif/esp-idf.git "$IDF_PATH" \
	&& python3 "$IDF_PATH/tools/idf_tools.py" --non-interactive install required --targets="$IDF_TARGETS" \
	&& python3 "$IDF_PATH/tools/idf_tools.py" --non-interactive install-python-env \
	&& rm -rf "$IDF_TOOLS_PATH/dist" /root/.cache/pip
ENV IDF_PYTHON_CHECK_CONSTRAINTS=no
ENTRYPOINT ["/bin/bash", "-c", "source \"$IDF_PATH/export.sh\" >/dev/null && exec \"$@\"", "--"]
CMD ["bash"]
