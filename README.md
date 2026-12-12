# Moddable CI Images

Moddable SDK アプリの CI 向け Docker イメージ。SDK ソースと Linux 用の公式ビルド済みツールを同じリリースから取得します。

| イメージ | 用途 |
| --- | --- |
| `ghcr.io/stc1988/moddable-ci:<sdk-version>-esp32` | ESP32 系アプリのビルドとシミュレーター。SDK が指定する ESP-IDF と全チップ用の必須ツールチェーンを含む |
| `ghcr.io/stc1988/moddable-ci:<sdk-version>-simulator` | GTK、Xvfb、xsdb を使った Linux シミュレーターのビルドとテスト |

両方に TypeScript と ESLint を含みます。`mcconfig` で `-tc` と `-lc` を指定するとチェックを追加できます。
GitHub Actions では Linux amd64 版を配信し、Dockerfile は Linux arm64 の配布ツールにも対応しています。

## ビルドと実行

```sh
docker build --target esp32 --build-arg MODDABLE_VERSION=10.5.0 -t moddable-ci:baseline .
docker run --rm -w /workspace/esp32-smoke \
  --mount "type=bind,src=$PWD/examples/esp32-smoke,dst=/workspace/esp32-smoke,readonly" \
  moddable-ci:baseline mcconfig -d -m -p esp32/m5stack_cores3 -t build -o /tmp
```

アプリは `/workspace` にマウントできます。シミュレーターのみの場合は `--target simulator` を指定します。
ESP32 版を特定のチップに絞る場合は `--build-arg IDF_TARGETS=esp32s3` のように指定します。
ESP32 版では、インストールと strip 後のツールから内容・所有者・権限・mtime・拡張属性が一致する64 KiB以上のファイルを毎回抽出し、ハードリンクで共有します。IDF ソースと Python 環境は対象外です。無効にする場合は `--build-arg IDF_DEDUPLICATE_TOOLS=0` を指定します。共有したファイルを直接書き換えると他のパスにも影響するため、ツールを変更する用途では無効にしてください。
ESP32 版はコンパイル用です。GDB、OpenOCD、clangd も含める場合は `--build-arg IDF_INSTALL_DEBUG_TOOLS=1` を指定します。
`libstdc++.a` 内のデバッグ情報が必要な場合は `--build-arg IDF_STRIP_LIBSTDCXX_DEBUG=0` を指定します。
`libc.a`、`libg_nano.a`、`libm.a`、`libm_nano.a` のデバッグ情報は `--build-arg IDF_STRIP_LIBC_DEBUG=0` で保持できます。
`libgcc.a`、`libstdc++exp.a`、`libsupc++.a`、`libgcov.a` も対象用 strip の `--strip-debug` でデバッグ情報だけを削除します。リンク用シンボルは保持します。これら4種類のデバッグ情報を保持する場合は `--build-arg IDF_STRIP_EXTRA_DEBUG=0` を指定します。既存の2つの strip 設定とは独立しています。ビルドログには追加対象のハードリンクを重複計上しない処理前後の合計バイト数を出力します。[検証記録](reports/extra-strip.md) に容量とビルド確認の結果を記載しています。
`MODDABLE_VERSION` を省略すると `latest` を使います。キャッシュ済みのビルドで最新リリースを取得し直す場合は `--no-cache` を指定します。

## PR の検証と GHCR への登録

[Validate and publish CI images](https://github.com/stc1988/moddable-ci-images/actions/workflows/images.yml) は、`main` 宛ての PR で ESP32 版を作り、リポジトリ内の最小 Piu アプリ `examples/esp32-smoke` を CoreS3 向けにビルドします。アプリはイメージへ読み取り専用でマウントします。PR のジョブはリポジトリの読み取り権限だけで実行します。
PR の実行サマリーには、イメージのローカル容量（非圧縮）、イメージのビルド時間、コンテナの起動・初期化時間、CoreS3 ビルドの所要時間と終了コードを記録します。
ESP32-S3 と ESP32-C3 では、ESP-IDF の C++ RTTI サンプルで Picolibc・Newlib 両方の `libc.a` と `libstdc++.a` へのリンクも確認します。
シミュレーター版は Xvfb 上で SDK の Math テストを実行します。
イメージに関わるファイルが `main` に反映されたとき（PR のマージを含む）、または手動実行時に GHCR へ登録します。
GHCR に push した後、別の Ubuntu 24.04 x64 ランナーで同じ実行のイメージを pull し、展開完了までの時間とコンテナの起動・初期化時間を実行サマリーに記録します。認証時間は計測範囲外です。
サマリーの `Compressed layer size` は、GHCR の Linux amd64 用マニフェストに記載された圧縮レイヤーの合計容量です。マニフェストの取得は時間計測の後に行います。
OCI zstd への変更を見送った理由は [pull 高速化の調査結果](reports/pull-performance.md) を参照してください。
続けて ESP32 版とシミュレーター版で PR と同じ動作確認を実行します。
ESP32 版は、CoreS3 ビルド単体の所要時間と、pull・展開・起動を含む合計も記録します。
GHCR パッケージが非公開の場合は、pull する側にパッケージの読み取り権限が必要です。

比較の目安は [stack-chan のキャッシュ命中時のジョブ](https://github.com/stack-chan/stack-chan/actions/runs/48709253345/job/149728109964) の復元 46.5 秒、Setup 全体 1 分 27 秒です。環境を使えるようになるまでの比較には Setup 全体を使います。構成差があるため、方式だけの比較には同じ SDK・ESP-IDF・チップ範囲での測定が必要です。

前回の Linux arm64 ローカルビルドでは、Moddable 10.5.0 と ESP-IDF v6.1 の全チップ版が約 6.54 GB（非圧縮）で、CoreS3 向けの balls のデバッグビルドが成功しました。

ESP32 イメージでは ESP-IDF の docs/examples の大部分を省略します。CI 用の `examples/cxx/rtti`、`examples/common_components`、ツールが参照する console の共有部品と `docs/doxygen`、ライセンス・著作権表示は保持します。RTTI 以外の IDF サンプルやローカルのプログラミングガイド、IDF 自身の一部の開発テストを利用する場合は、対応する ESP-IDF ソースを別途取得してください。Moddable の examples/tests と ESP-IDF の Git 管理情報は保持します。

追跡ファイルを省略するため、Git の dirty 表記が付きます。既定設定はツール定義の変更ですでに dirty ですが、`IDF_INSTALL_DEBUG_TOOLS=1` でも dirty になります。詳しくは [検証記録](reports/idf-docs-examples.md) を参照してください。

## Moddable SDK の更新

プロジェクトの `update-moddable-ci-images` スキルで、正式リリースの Linux 配布物と対応 ESP-IDF を確認し、`.github/workflows/images.yml` の固定バージョンを更新する PR を作成できます。PR を開くと Actions がビルドと計測を行い、マージ後に新しいバージョンタグを GHCR へ登録します。

## ライセンス

このリポジトリの独自の Dockerfile、ワークフロー、検証コード、ドキュメントには [MIT ライセンス](LICENSE) が適用されます。

GHCR で配布するイメージには、Moddable SDK、ESP-IDF、クロスツールチェーン、ベースイメージや各種パッケージが含まれます。同梱ソフトウェアには、各コンポーネントのライセンスと著作権表示が適用されます。Moddable SDK のライセンス文書はイメージ内の `/opt/moddable/licenses`、ESP-IDF のライセンス文書は `/opt/esp/idf/LICENSE` と各コンポーネントのディレクトリにあります。

Moddable 10.5.0 と ESP-IDF v6.1 を使用するイメージの配布元とライセンス情報は以下を参照してください。

| 同梱ソフトウェア | ソース・ライセンス情報 |
| --- | --- |
| Moddable SDK と配布ツール | [10.5.0 のリリース](https://github.com/Moddable-OpenSource/moddable/releases/tag/10.5.0) · [SDK のライセンス](https://github.com/Moddable-OpenSource/moddable/blob/10.5.0/licenses/readme.md) |
| ESP-IDF | [v6.1 のソース](https://github.com/espressif/esp-idf/tree/v6.1) · [ESP-IDF のライセンス](https://github.com/espressif/esp-idf/blob/v6.1/LICENSE) |
| Xtensa・RISC-V・ULP ツールチェーンと ROM ELF | [ESP-IDF v6.1 のツール定義](https://github.com/espressif/esp-idf/blob/v6.1/tools/tools.json) · [Espressif の GCC ツールチェーン](https://github.com/espressif/crosstool-NG/tree/esp-15.2.0_20251204) · [ULP 用 binutils](https://github.com/espressif/binutils-gdb/tree/esp32ulp-elf-2.38_20240113) · [ROM ELF](https://github.com/espressif/esp-rom-elfs/releases/tag/20241011) |

イメージのビルド時に行う ESP-IDF のツール選択やライブラリのデバッグ情報削除は、[Dockerfile](Dockerfile) に記載しています。

ESP-IDF の Git 管理情報は保持します。削除すると Moddable 10.5.0 の Linux ビルドが IDF バージョン検出で失敗するため、削減を見送りました。容量と確認結果は [調査記録](reports/idf-git.md) を参照してください。
