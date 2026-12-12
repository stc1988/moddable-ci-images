# pull・展開時間と OCI zstd の比較（2026-12-12）

ESP32 イメージの圧縮容量は zstd level 6 で **19.35% 削減**できたが、GitHub-hosted runner での pull・展開の高速化は確認できなかった。今回の対応は調査記録だけとし、圧縮形式・公開方法・イメージ内容・計測ワークフローの変更は採用しない。

## 比較条件と検証

基準は main `1e661cd` の公開済み Linux amd64 ESP32 イメージ。Moddable 10.5.0、ESP-IDF v6.1、`IDF_TARGETS=all`。以下の MB は 10⁶ bytes。

| 形式 | `ghcr.io/stc1988/moddable-ci` の manifest digest |
| --- | --- |
| gzip | `sha256:6327147b2b0c8ef97b661e3d6661ece030e3d529aef4d20858aee7b4e6ee3c0e` |
| OCI zstd level 6 | `sha256:ba5e9870b14d6afefcc28e79a23b35428b31a33ff61eac77b4d30eb926222d4a` |

固定した gzip イメージを入力に、BuildKit の registry exporter で `oci-mediatypes=true,compression=zstd,compression-level=6,force-compression=true` を指定して全9層を再圧縮した。ファイルの追加・削除・ビルドし直しは行っていない。変換前後で `rootfs.diff_ids` 配列と実行設定が一致し、変換後の全レイヤーが OCI zstd であることを検証した。圧縮サイズは manifest/config を除くレイヤー blob サイズの総和。

[比較実行](https://github.com/stc1988/moddable-ci-images/actions/runs/48951604329) で、各形式10回をそれぞれ新規の `ubuntu-24.04` x64 VM に割り付けた。同じ VM での2回目の pull は含めない。認証を計測前に済ませ、固定 digest を使って次の順に測った。

1. `docker pull` の開始から終了まで（ダウンロードと展開を含む）。
2. 初回 `docker run --pull=never` による IDF 環境の初期化と SDK バージョンの表示。
3. 別の新規コンテナで最小 Piu アプリを CoreS3 向けにビルドするまで。イメージの再取得は行わないが、ENTRYPOINT の IDF 初期化はこの起動でも発生する。

両形式とも cold pull 全10回と CoreS3 ビルドに成功した。別 VM の Actions job container でも両形式の取得と CoreS3 ビルドが成功した。[当時の PR CI](https://github.com/stc1988/moddable-ci-images/actions/runs/48951608804) では CoreS3、ESP32-S3 / ESP32-C3 × Picolibc / Newlib の RTTI 全4通り、simulator の Math も成功した。この RTTI と Math は通常の Dockerfile ビルドに対する検証で、zstd イメージに対する追加試験ではない。

## 実測結果

時間は中央値（最小–最大）。合計の中央値は各試行の合計から求めており、各項目の中央値の和とは限らない。

| 計測 | gzip | OCI zstd level 6 |
| --- | ---: | ---: |
| 圧縮レイヤー合計 | 1,235.39 MB | 996.31 MB |
| pull・展開 | 38.08 秒（21.84–46.49） | 41.90 秒（18.34–46.13） |
| 初回起動・IDF 初期化 | 1.80 秒（1.51–7.01） | 1.72 秒（1.25–8.08） |
| CoreS3 ビルド（コンテナ起動を含む） | 52.14 秒（41.47–70.11） | 45.25 秒（41.50–71.21） |
| pull・起動・CoreS3 合計 | 95.40 秒（70.63–118.26） | 90.21 秒（67.24–115.20） |
| 最後の Download complete → 最後の Pull complete | 24.14 秒（12.68–43.67） | 26.73 秒（10.97–41.45） |

圧縮レイヤー合計は **1,235,393,105 → 996,305,595 bytes**、差は **239,087,510 bytes（19.35%）**。以前に同じ tar バイト列をローカルの Zstandard CLI 1.5.7 で再圧縮した結果は level 3 が1,081.76 MB、level 6 が1,012.17 MBだった。今回の996.31 MBは BuildKit の実測値であり、圧縮実装・設定が異なるため以前の CLI の数値と同一にはならない。

最後の2種類の完了通知間の時間は、時刻付き pull ログから各試行の最後の通知を取って算出した。転送完了後に残った実時間であり、解凍・ファイル作成・メタデータ更新等を個別に測った値ではない。ダウンロードと下位レイヤーの展開は重なるため、この差を「展開時間全体」とは扱えない。

## 判断できることと限界

転送量の削減は確認できた。一方、pull・展開の中央値は zstd の方が長く、範囲も大きく重なる。CoreS3 完了までの合計中央値は zstd の方が短いが、イメージの内容は同じで、ビルド時間にもばらつきがある。今回の結果から圧縮形式による速度改善は結論できない。

「転送時間は短くなったが、展開が遅くなって相殺された」という説明は可能性として残る。ただし、今回確認した転送量の削減は転送時間の短縮を直接示さず、転送完了後の待ち時間も展開全体を表さない。zstd 側の待ちの中央値が長いことだけで、解凍方式の差が原因とは断定できない。

同じ runner ラベルでも CPU 構成に以下の偏りがあった。VM のディスク・ネットワーク条件も固定していないため、圧縮方式だけの厳密な比較ではない。

| CPU | gzip の VM 数 | zstd の VM 数 |
| --- | ---: | ---: |
| Intel Xeon Platinum 8370C | 2 | 0 |
| Intel Xeon 6975P-C | 4 | 4 |
| AMD EPYC 9V45 | 1 | 4 |
| AMD EPYC 7763 | 3 | 2 |

## その他の調査で分かったこと

- 基準の ESP32 最終層は787.81 MB、共通ホストの apt 層は301.16 MBで、圧縮容量の88.1%を占めた。単一 blob は同時ダウンロード数を増やしても分割されない。
- 公開済み simulator と ESP32 は Dockerfile 上で親子でも別 VM でビルドされ、先頭5層（85.59 MB）だけが共通だった。同じ daemon で両方を利用する場合は、共通層を一致させることで約362 MBの追加転送を省ける可能性がある。今回の実験では実イメージの公開方法を変更した場合の効果は測定していない。単独の cold pull や別 VM のジョブにはこの共有効果はない。
- ESP32 最終層には、64 KiB 以上で内容の SHA-256・uid・gid・mode が一致する通常ファイルが170グループあり、1個だけ実体を残す場合の候補量は252,968,810 bytesだった。既存のハードリンクは除外した候補値で、mtime・拡張属性等も揃えたときの実際の削減量や機能互換性は未検証。ハードリンク化は実施していない。
- 同層の Python `__pycache__` は通常ファイルで34.20 MBあった。削除すると初期化時の再コンパイルや書込みが増える可能性があり、削除した場合の効果は測定していない。

これらは今後の候補としての調査結果であり、今回採用した変更ではない。zstd の圧縮削減量と非圧縮の重複候補量は単純に合算できない。

## 証跡

- [全試行の集計と詳細 artifact](https://github.com/stc1988/moddable-ci-images/actions/runs/48951604329)。`pull-*` artifact に時刻付きログ、Docker・runner image・CPU・ディスク情報、`vmstat` の CPU/I/O 統計、試行ごとの JSON を保存した。artifact の保持期間を過ぎても参照できるよう、主要な数値は [試行別 CSV](pull-performance-samples.csv) に転記した。
- [検証時のワークフロー](https://github.com/stc1988/moddable-ci-images/blob/b749d8f17b0f45809b2d050ef9dec3c236559b65/.github/workflows/pull-performance.yml) と [計測スクリプト](https://github.com/stc1988/moddable-ci-images/blob/b749d8f17b0f45809b2d050ef9dec3c236559b65/scripts/benchmark-pull.py)。これらの実装は採用を取りやめ、当時のコミットを再現手順の証跡として残す。
- [調査前の ESP32 cold pull](https://github.com/stc1988/moddable-ci-images/actions/runs/48939740570/job/150523286574) は24.75秒、[simulator](https://github.com/stc1988/moddable-ci-images/actions/runs/48939740570/job/150523286503) は18.86秒だった。単発・異なる VM の値であり、今回の中央値に対する改善率の基準には使わない。
