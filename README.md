# Moddable CI Images

Moddable SDK アプリの CI 向け Docker イメージ。SDK ソースと Linux 用の公式ビルド済みツールを同じリリースから取得します。

| イメージ | 用途 |
| --- | --- |
| `ghcr.io/stc1988/moddable-ci:<sdk-version>-esp32` | ESP32 系アプリのビルドとシミュレーター。SDK が指定する ESP-IDF と全チップ用の必須ツールチェーンを含む |
| `ghcr.io/stc1988/moddable-ci:<sdk-version>-simulator` | GTK、Xvfb、xsdb を使った Linux シミュレーターのビルドとテスト |

両方のイメージに TypeScript と ESLint を含みます。`mcconfig` で `-tc` と `-lc` を指定するとチェックを追加できます。
GitHub Actions では Linux amd64 版を配信し、Dockerfile は Linux arm64 の配布ツールにも対応しています。

## イメージが提供する環境

両イメージで次の環境を利用できます。

| 項目 | 内容 |
| --- | --- |
| `MODDABLE` | `/opt/moddable` |
| `FONTBM` | `/opt/moddable/build/bin/lin/release/fontbm` |
| `PATH` | SDK の `node_modules/.bin` と `build/bin/lin/release` を追加済み。`mcconfig` などを直接実行可能 |
| SDK バージョン | `/opt/moddable/.release-version` に取得したリリースタグを記録 |
| 基本ツール | Node.js 22・npm、Bash、C/C++ ビルドツール、Git、pkg-config、procps、`unzip` |
| シミュレーター | GTK 3・ALSA の開発ライブラリ、Xvfb、xauth |
| 静的検査 | TypeScript 5、ESLint 9、typescript-eslint 8 |

SDK の利用に旧セットアップ処理の `xs-dev-export.sh` を読み込む必要はありません。
ESP32 版では `IDF_PATH=/opt/esp/idf` と `IDF_TOOLS_PATH=/opt/esp/tools` を設定し、コンテナ起動時に `export.sh` で ESP-IDF を初期化します。

Emscripten とブラウザは含みません。WASM のビルドでは利用側のジョブで必要なバージョンの Emscripten をセットアップし、ブラウザテストではブラウザとその実行に必要な OS パッケージを追加してください。
GitHub の Ubuntu runner にプリインストールされたツールはコンテナ内には引き継がれないため、後続ステップが使うツールも確認してください。

## ビルドと実行

```sh
docker build --target esp32 --build-arg MODDABLE_VERSION=10.5.0 -t moddable-ci:baseline .
docker run --rm -w /workspace/esp32-smoke \
  --mount "type=bind,src=$PWD/examples/esp32-smoke,dst=/workspace/esp32-smoke,readonly" \
  moddable-ci:baseline mcconfig -d -m -p esp32/m5stack_cores3 -t build -o /tmp
```

アプリは `/workspace` にマウントできます。シミュレーターのみの場合は `--target simulator` を指定します。
ESP32 版を特定のチップに絞る場合は `--build-arg IDF_TARGETS=esp32s3` のように指定します。

`MODDABLE_VERSION` を省略すると `latest` を使います。キャッシュ済みのビルドで最新リリースを取得し直す場合は `--no-cache` を指定します。

## イメージ容量の削減

ESP32 版は、[ESP-IDF v6.1 の公式 Dockerfile](https://github.com/espressif/esp-idf/blob/v6.1/tools/docker/Dockerfile) をそのまま使わず、Moddable の CI 向けに次の変更を加えています。

- **Git 履歴を最小限にする**：ESP-IDF とサブモジュールを `--depth 1 --shallow-submodules` で取得します。バージョン検出に必要な Git 管理情報は保持します。
- **導入するツールを絞る**：GDB、OpenOCD、clangd を既定で除外し、QEMU も追加しません。デバッグツールが必要な場合は `--build-arg IDF_INSTALL_DEBUG_TOOLS=1` で GDB、OpenOCD、clangd を含められます。CMake は apt から導入します。
- **静的ライブラリのデバッグ情報を削除する**：Xtensa・RISC-V の C/C++・数学・GCC ランタイムの静的ライブラリに、対象用 strip の `--strip-debug` を適用します。リンク用シンボルは保持します。対象と無効化設定は下表を参照してください。追加4種類の処理前後の容量は、ハードリンクの重複を除いてビルドログに出力します。[検証記録](reports/README.md#採用済み)
- **重複するツールファイルを共有する**：インストールと strip 後に、内容・所有者・権限・mtime・拡張属性が一致する64 KiB以上のファイルを毎回抽出し、ハードリンクで共有します。IDF ソースと Python 環境は対象外です。共有したファイルの直接書き換えは他のパスにも影響するため、ツールを変更する用途では `--build-arg IDF_DEDUPLICATE_TOOLS=0` で無効にしてください。
- **IDF の docs/examples を整理する**：CI やツールが参照するファイルと法的表示を残し、大部分を削除します。削除は ESP-IDF の取得と同じ RUN 内で行い、削除前のファイルが下位レイヤーに残ることを防ぎます。[検証記録](reports/README.md#採用済み)
- **OS パッケージの推奨依存を追加しない**：apt に `--no-install-recommends` を指定し、必要なパッケージを明示します。

Moddable 側も、SDK の documentation・guides・`.github` と GUI 版 xsbug を省略し、マルチステージビルドで取得用のアーカイブやパッケージを最終イメージに持ち込みません。apt の一覧、IDF ツールのダウンロードアーカイブ、pip キャッシュも削除します（apt の一覧と IDF アーカイブの削除は公式でも実施しています）。

デバッグ情報を保持する設定の対応は次のとおりです。3つの設定は独立しており、いずれも `--build-arg` で指定します。

| 設定 | デバッグ情報を保持するライブラリ |
| --- | --- |
| `IDF_STRIP_LIBSTDCXX_DEBUG=0` | `libstdc++.a` |
| `IDF_STRIP_LIBC_DEBUG=0` | `libc.a`、`libg_nano.a`、`libm.a`、`libm_nano.a` |
| `IDF_STRIP_EXTRA_DEBUG=0` | `libgcc.a`、`libstdc++exp.a`、`libsupc++.a`、`libgcov.a` |

ESP32 イメージでは ESP-IDF の docs/examples の大部分を省略します。CI 用の `examples/cxx/rtti`、`examples/common_components`、ツールが参照する console の共有部品と `docs/doxygen`、ライセンス・著作権表示は保持します。RTTI 以外の IDF サンプルやローカルのプログラミングガイド、IDF 自身の一部の開発テストを利用する場合は、対応する ESP-IDF ソースを別途取得してください。Moddable の examples/tests と ESP-IDF の Git 管理情報は保持します。

追跡ファイルを省略するため、Git の dirty 表記が付きます。既定設定はツール定義の変更ですでに dirty ですが、`IDF_INSTALL_DEBUG_TOOLS=1` でも dirty になります。詳しくは [検証記録](reports/README.md#採用済み) を参照してください。

ESP-IDF の Git 管理情報は保持します。削除すると Moddable 10.5.0 の Linux ビルドが IDF バージョン検出で失敗するため、削減を見送りました。容量と確認結果は [調査記録](reports/README.md#git-管理情報) を参照してください。

## PR の検証と GHCR への登録

[Validate and publish CI images](https://github.com/stc1988/moddable-ci-images/actions/workflows/images.yml) は、`main` 宛ての PR で ESP32 版を作り、リポジトリ内の最小 Piu アプリ `examples/esp32-smoke` を CoreS3 向けにビルドします。アプリはイメージへ読み取り専用でマウントします。PR のジョブはリポジトリの読み取り権限だけで実行します。
PR の実行サマリーには、イメージのローカル容量（非圧縮）、イメージのビルド時間、コンテナの起動・初期化時間、CoreS3 ビルドの所要時間と終了コードを記録します。
ESP32-S3 と ESP32-C3 では ESP-IDF の C++ RTTI サンプルで Picolibc・Newlib 両方の `libc.a` と `libstdc++.a` へのリンクも確認します。
シミュレーター版は Xvfb 上で SDK の Math テストを実行します。
両イメージで `unzip` による ZIP の展開と内容の一致、`FONTBM` が指すツールによる TTF からの `.fnt` と `.png` の生成を確認します。この確認は GHCR への登録前にも実行します。

イメージに関わるファイルが `main` に反映されたとき（PR のマージを含む）、または手動実行時に GHCR へ登録します。
通常のビルドでは SDK 10.5.0 を使います。別のバージョンを追加で作る場合は、Actions の `Run workflow` で `moddable_version` に公式リリースタグ（例：`10.1.1`）を指定し、`experiment` を無効のまま実行します。空欄なら既定の 10.5.0 を使います。手動指定はその実行だけに適用され、既定バージョンは変わりません。
指定したバージョンの `ghcr.io/stc1988/moddable-ci:<sdk-version>-esp32` と `ghcr.io/stc1988/moddable-ci:<sdk-version>-simulator` を登録します。`latest` タグは公開しません。`experiment` が有効な場合は、比較実験用の固定バージョンを使い、`moddable_version` は適用しません。

CLI からも実行できます。

```sh
gh workflow run images.yml --repo stc1988/moddable-ci-images --ref main -f moddable_version=10.1.1
```

GHCR に push した後、別の Ubuntu 24.04 x64 ランナーで同じ実行のイメージを pull し、展開完了までの時間とコンテナの起動・初期化時間を実行サマリーに記録します。認証時間は計測範囲外です。
サマリーの `Compressed layer size` は GHCR の Linux amd64 用マニフェストに記載された圧縮レイヤーの合計容量です。マニフェストの取得は時間計測の後に行います。
OCI zstd への変更を見送った理由は [pull 高速化の調査結果](reports/README.md#pull-高速化) を参照してください。
続けて ESP32 版とシミュレーター版で PR と同じ動作確認を実行します。
ESP32 版は CoreS3 ビルド単体の所要時間と、pull・展開・起動を含む合計も記録します。
GHCR パッケージが非公開の場合は、pull する側にパッケージの読み取り権限が必要です。

## Moddable SDK の更新

プロジェクトの `update-moddable-ci-images` スキルで、正式リリースの Linux 配布物と対応 ESP-IDF を確認し、`.github/workflows/images.yml` の既定バージョンを更新する PR を作成できます。PR を開くと Actions がビルドと計測を行い、マージ後に新しいバージョンタグを GHCR へ登録します。既定を変更せず別バージョンを追加する場合は、上記の手動実行を使います。

## ライセンス

このリポジトリの独自の Dockerfile、ワークフロー、検証コード、ドキュメントには [MIT ライセンス](LICENSE) が適用されます。

GHCR で配布するイメージには Moddable SDK、ESP-IDF、クロスツールチェーン、ベースイメージや各種パッケージが含まれます。同梱ソフトウェアには各コンポーネントのライセンスと著作権表示が適用されます。Moddable SDK のライセンス文書はイメージ内の `/opt/moddable/licenses`、ESP-IDF のライセンス文書は `/opt/esp/idf/LICENSE` と各コンポーネントのディレクトリにあります。

Moddable 10.5.0 と ESP-IDF v6.1 を使用するイメージの配布元とライセンス情報は以下を参照してください。

| 同梱ソフトウェア | ソース・ライセンス情報 |
| --- | --- |
| Moddable SDK と配布ツール | [10.5.0 のリリース](https://github.com/Moddable-OpenSource/moddable/releases/tag/10.5.0) · [SDK のライセンス](https://github.com/Moddable-OpenSource/moddable/blob/10.5.0/licenses/readme.md) |
| ESP-IDF | [v6.1 のソース](https://github.com/espressif/esp-idf/tree/v6.1) · [ESP-IDF のライセンス](https://github.com/espressif/esp-idf/blob/v6.1/LICENSE) |
| Xtensa・RISC-V・ULP ツールチェーンと ROM ELF | [ESP-IDF v6.1 のツール定義](https://github.com/espressif/esp-idf/blob/v6.1/tools/tools.json) · [Espressif の GCC ツールチェーン](https://github.com/espressif/crosstool-NG/tree/esp-15.2.0_20251204) · [ULP 用 binutils](https://github.com/espressif/binutils-gdb/tree/esp32ulp-elf-2.38_20240113) · [ROM ELF](https://github.com/espressif/esp-rom-elfs/releases/tag/20241011) |

イメージのビルド時に行う ESP-IDF のツール選択やライブラリのデバッグ情報削除は、[Dockerfile](Dockerfile) に記載しています。
