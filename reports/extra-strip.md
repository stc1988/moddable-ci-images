# 追加アーカイブの debug strip

基準: origin/main `2e015c9`。Linux amd64、Moddable 10.5.0、ESP-IDF v6.1、`IDF_TARGETS=all`。Apple Silicon の Docker Desktop 上で amd64 をエミュレーションして測定した。複数ビルドを並行実行しているため、時間は参考値でありネイティブ x64 での速度比較には使わない。

## 変更

追加対象は `libgcc.a`、`libstdc++exp.a`、`libsupc++.a`、`libgcov.a` のみ。Xtensa と RISC-V それぞれの対象用 strip に `--strip-debug` だけを指定する。`IDF_STRIP_EXTRA_DEBUG=1` が既定値で、0 なら追加対象を加工しない。既存の libstdc++ / libc の設定とは独立している。

ビルドログの容量は、対象パスをまとめた GNU `du -cb` の total。ハードリンクは inode ごとに1回だけ集計する。検証スクリプトも `(st_dev, st_ino)` で重複を除外する。

## 検証方法

変更前は `2e015c9` の Dockerfile、変更後はこのブランチで以下の条件を使用する。

```sh
docker build --platform linux/amd64 --target esp32 \
  --build-arg MODDABLE_VERSION=10.5.0 --build-arg IDF_TARGETS=all \
  -t moddable-ci:task-after .
# 無効時は --build-arg IDF_STRIP_EXTRA_DEBUG=0 を追加する。
docker run --rm --entrypoint python3 \
  --mount "type=bind,src=$PWD/scripts/check-extra-strip.py,dst=/tmp/check.py,readonly" \
  moddable-ci:task-after /tmp/check.py > after.json
python3 scripts/check-extra-strip.py before.json after.json
python3 scripts/check-extra-strip.py before.json disabled.json --unchanged
```

スナップショットは184個の追加対象について debug セクション容量、global defined symbols のハッシュ、アーカイブ全体の SHA-256 を取得する。対象外の403アーカイブの SHA-256 も比較し、処理が広がっていないことを確認する。未使用のライブラリについて、通常 RTTI テストだけでリンク検証済みとは扱わない。

## 実測結果

| 計測 | 変更前 | 変更後 |
| --- | ---: | ---: |
| 非圧縮イメージ | 4,012,074,015 bytes | 3,777,563,834 bytes |
| イメージのビルド | 約620.55 sec | 653.47 sec |
| ESP32 インストール RUN | 465.6 sec | 608.2 sec |
| 起動・初期化 | 4.76 sec | 3.57 sec |
| CoreS3 ビルド | 202.41 sec / 成功 | 209.44 sec / 成功 |
| 追加アーカイブ合計（inode 重複除外） | 342,176,036 bytes | 107,667,768 bytes |

非圧縮イメージを **234,510,181 bytes（約234.5 MB）** 削減した。追加アーカイブ自体の差は234,508,268 bytes。イメージ差には clone 等のメタデータ差も含む。変更前だけ SDK ステージのキャッシュが冷たく、並行実行の負荷も異なるため、時間は参考値とする。

184アーカイブすべての公開定義シンボル (`nm -g --defined-only`) が一致した。無効時は追加対象184アーカイブの SHA-256 がすべて変更前と一致し、同じツールチェーン内の対象外403アーカイブも有効・無効の両方で完全一致した。

| 対象（各46ファイル） | debug セクション bytes: 前 → 後 |
| --- | ---: |
| libgcc.a | 25,282,395 → 0 |
| libstdc++exp.a | 30,674,280 → 0 |
| libsupc++.a | 25,458,636 → 0 |
| libgcov.a | 4,891,849 → 0 |

debug セクション容量は .debug* / .zdebug* の合計で、関連する再配置セクション等は含まない。

| RTTI ビルド | 変更前 | 変更後 |
| --- | ---: | ---: |
| esp32s3 / PICOLIBC | 118.92 sec / 成功 | 168.29 sec / 成功 |
| esp32s3 / NEWLIB | 152.04 sec / 成功 | 176.46 sec / 成功 |
| esp32c3 / PICOLIBC | 119.40 sec / 成功 | 91.32 sec / 成功 |
| esp32c3 / NEWLIB | 133.46 sec / 成功 | 84.05 sec / 成功 |

4通りとも sdkconfig の libc 選択と、リンクマップ上の libc.a / libstdc++.a を確認した。CMake の IDF_VER は前後とも v6.1-dirty。CLI と Moddable 用のタグ取得も同一で、新たな Git の fatal・警告はなかった。

| 追加対象 | 通常の RTTI 4通りのリンクマップ |
| --- | --- |
| libgcc.a | 使用 |
| libstdc++exp.a | 未使用 |
| libsupc++.a | 未使用 |
| libgcov.a | 未使用 |

未使用の3種類は、シンボル保持と debug セクション削減を確認したが、通常 RTTI で実際のリンクは検証していない。S3/C3 以外のチップの実ビルドも未検証。

共通 simulator ステージの Math は6件すべて成功。simulator までの Dockerfile は main と完全一致する。

## 単独 PR 要約

ESP32 CI イメージの4種類のクロスツールチェーンアーカイブから debug 情報だけを削除する。既存設定から独立した opt-out と、ハードリンクを重複計上しない容量ログ、シンボル・対象外アーカイブ・無効時の完全一致を比較する検証スクリプトを追加する。

GHCR 圧縮サイズと新規ランナーの pull/展開時間は公開後の追跡項目。計測目的の公開はしていない。
