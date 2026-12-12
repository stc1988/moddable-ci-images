# ESP-IDF docs/examples の削減

## 実装と利用者への影響

基準は origin/main の 2e015c9。ESP-IDF のインストールと同じ RUN 内で docs/examples の不要ファイルを削除する。Moddable の examples/tests、ESP-IDF の Git 管理情報、ルートの LICENSE と各コンポーネントは変更しない。

保持する範囲は `examples/cxx/rtti`（既存 CI と同じパス）、`examples/common_components`、`examples/system/console/advanced/components`、`docs/doxygen`、`examples/README.md` と、ファイル名に license/copyright/notice/copying/authors/patents を含む法的表示。保持するシンボリックリンクは削除前に解決し、そのリンク先も保持する。空になったディレクトリだけを整理する。

RTTI の CMakeLists は IDF の project.cmake を直接 include し、main と sdkconfig.defaults は自身のディレクトリ内で完結する。共通の `protocol_examples_common/Kconfig.projbuild` が参照する env_caps も common_components 全体として保持する。RTTI、common_components、console の保持対象にシンボリックリンクはなかった。削除対象の build_system/cmake/idf_as_lib にあったシンボリックリンクは、リンク元ごと削除する。

IDF の `tools/test_apps/storage/sdmmc_console` が参照する console のコンポーネントと、`tools/ci/check_soc_headers_leak.py` が参照する docs/doxygen は残す。Moddable の ESP32 ビルドに docs/examples への依存は見つからなかった。

RTTI 以外の実行用 IDF サンプル、ローカルのプログラミングガイド、削除サンプルを使う IDF 自身の `tools/test_build_system` 等の開発テストは利用できなくなる。必要な利用者は同じバージョンの ESP-IDF ソースを別途取得する。

## バージョン表記

Linux 版 Moddable 10.5.0 の `tools/mcconfig/make.esp32.mk:121` は `git describe --always --abbrev=0` で IDF のタグを取得する。dirty 表記を付けず、Git 管理情報を保持する本変更の前後で同じタグを返す。

`idf.py --version` と IDF の CMake は dirty 表記を含む。最新 main の既定設定は、デバッグツールの除外に伴う tools/tools.json の変更により、すでに `v6.1-dirty` となる。docs/examples の削除後もこの表記は変わらない。`IDF_INSTALL_DEBUG_TOOLS=1` の未変更ツリーとの比較では、本変更により clean から dirty へ変わる。この影響を README に明記した。

## 実測と検証（2026-12-12）

Linux amd64、Moddable 10.5.0、IDF v6.1、IDF_TARGETS=all。Apple Silicon の Docker Desktop によるエミュレーション。複数ビルドを並行実行し、変更前だけ SDK ステージのキャッシュが冷たい。時間は単発の参考値とし、速度差の結論は出さない。

| 計測 | 変更前 | 変更後 |
| --- | ---: | ---: |
| 非圧縮イメージ | 4,012,074,015 bytes | 3,938,214,970 bytes |
| イメージのビルド | 約620.55 sec | 651.94 sec |
| ESP32 インストール RUN | 465.6 sec | 634.7 sec |
| 起動・初期化 | 4.76 sec | 4.37 sec |
| CoreS3 ビルド | 202.41 sec / 成功 | 178.57 sec / 成功 |
| docs（du -sk） | 44,124 KiB | 160 KiB |
| examples（du -sk） | 54,580 KiB | 476 KiB |

非圧縮イメージの削減量は **73,859,045 bytes（約73.9 MB）**。ファイルは6,881 → 81で、6,800ファイルを省略した。法的表示4ファイル、共有部品76ファイルと examples/README.md はすべて変更前とハッシュが一致した。クロスツールチェーンの587アーカイブも完全一致した。

| RTTI ビルド | 変更前 | 変更後 |
| --- | ---: | ---: |
| esp32s3 / PICOLIBC | 118.92 sec / 成功 | 110.71 sec / 成功 |
| esp32s3 / NEWLIB | 152.04 sec / 成功 | 171.10 sec / 成功 |
| esp32c3 / PICOLIBC | 119.40 sec / 成功 | 172.47 sec / 成功 |
| esp32c3 / NEWLIB | 133.46 sec / 成功 | 177.19 sec / 成功 |

4通りとも sdkconfig の libc 選択と、リンクマップ上の libc.a / libstdc++.a を確認した。CMake の IDF_VER は前後とも v6.1-dirty。CLI の表記と Moddable 用のタグ取得も同一で、新たな Git の fatal・警告はなかった。

共通 simulator ステージの Math は6件すべて成功。このブランチの simulator までの Dockerfile は main と完全一致する。

未検証: IDF_INSTALL_DEBUG_TOOLS=1 のフルビルド、S3/C3 以外のチップの実ビルド、GHCR の圧縮サイズと新規ランナーでの pull/展開時間。Git 情報は保持しているが、削除されたサンプルを使う IDF 自身の開発テストは対象外。

## 単独 PR 要約

ESP32 CI イメージから ESP-IDF の docs と不要な examples をインストール時に除去する。RTTI、共有コンポーネント、ツールが参照する共有部品、法的表示とシンボリックリンク先は保持する。README に省略する機能と Git dirty 表記への影響を記載する。

GHCR 圧縮サイズと新規ランナーの pull/展開時間は公開後の追跡項目。計測目的の公開はしていない。
