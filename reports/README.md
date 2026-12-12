# イメージ削減・pull 高速化の調査サマリ

2026-12-12 時点。実装と設定は [README](../README.md#イメージ容量の削減) と [Dockerfile](../Dockerfile) を参照。以下は、同じ案を再調査しないための判断記録。

## 採用済み

| 施策 | 非圧縮容量の削減 | 確認結果・注意点 |
| --- | ---: | --- |
| `libgcc.a`・`libstdc++exp.a`・`libsupc++.a`・`libgcov.a` の debug strip | 約234.5 MB | 184アーカイブの公開定義シンボルを保持。無効時と対象外403アーカイブのハッシュ一致も確認。通常の RTTI で実際にリンクされたのは `libgcc.a` のみ |
| IDF docs/examples の整理 | 約73.9 MB | 6,800ファイルを省略。保持ファイルとツールチェーンのハッシュ一致を確認。RTTI・共有部品・ツールの参照先・法的表示を保持 |
| 重複ツールのハードリンク化 | 約37.5 MB | 機能検証は成功。pull の高速化は未確認。[PR #12](https://github.com/stc1988/moddable-ci-images/pull/12) |

strip と docs/examples は、それぞれ `2e015c9` の約4.01 GBを基準に独立して測定した差分。条件は Moddable 10.5.0、ESP-IDF v6.1、Linux amd64、全チップ。Apple Silicon 上のエミュレーション・並行ビルド・キャッシュ条件の違いがあるため、実行時間の比較には使わない。

両変更とも CoreS3、S3/C3 × Picolibc/Newlib の RTTI 4通り、シミュレーターの Math 6件が成功。S3/C3 以外のチップ、デバッグツールを含めたフルビルド、RTTI が使用しない追加ライブラリの実リンクは未検証。

docs/examples の削除後は、デバッグツールを含めた設定でも IDF に dirty 表記が付く。既定設定はツール定義の変更ですでに dirty。IDF サンプルや開発テストの一部は利用できない。

## Git 管理情報

**削除は不採用。shallow clone のまま保持する。** `.git` とサブモジュールの Git 参照を削除すると約164.9 MB減るが、CoreS3 が `Could not detect ESP-IDF version` で失敗した。

Moddable 10.5.0 の `tools/mcconfig/make.esp32.mk` が `git describe --always --abbrev=0` を直接使うため、削除前のバージョンを `version.txt` に保存しても代替できない。IDF 側でも Git のエラー・警告が増える。再検討するなら、先に Moddable と IDF の Git 依存を解消する必要がある。

## pull 高速化

**OCI zstd への変更は見送り、gzip を維持する。** 同じ内容のイメージを新規 Ubuntu 24.04 x64 runner で各10回測定した。

| 計測 | gzip | zstd level 6 |
| --- | ---: | ---: |
| 圧縮容量 | 1,235 MB | 996 MB |
| pull・展開の中央値 | 38.08秒 | 41.90秒 |

転送量は約19%減ったが、高速化は確認できなかった。両形式とも CoreS3 と Actions job container で利用できた。runner の性能差やばらつきがあり、転送と展開のどちらが時間差の原因かは未特定。再検討する場合は、その切り分けから始める。[計測ログ](https://github.com/stc1988/moddable-ci-images/actions/runs/48951604329)

レイヤー共有と Python キャッシュ削除は、速度や互換性を未検証のため不採用。効果がないと確認した案ではない。
