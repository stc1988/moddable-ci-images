# pull 高速化の調査結果（2026-12-12）

**zstd への変更は見送り、gzip の配布を維持する。** 転送量は約19%減ったが、pull・展開の高速化は確認できなかった。

同じ内容の ESP32 イメージを gzip と OCI zstd level 6 で配布し、新規の Ubuntu 24.04 x64 runner で各10回計測した。

| 計測 | gzip | zstd level 6 |
| --- | ---: | ---: |
| 圧縮容量 | 1,235 MB | 996 MB |
| pull・展開の中央値 | 38.08秒 | 41.90秒 |

両形式とも CoreS3 ビルドと Actions job container での利用は成功した。ただし、runner の性能差や計測値のばらつきがあり、転送と展開のどちらが時間差の原因かは判断できない。

重複ツールのハードリンク化は [別途検証して導入した](https://github.com/stc1988/moddable-ci-images/pull/12)。非圧縮容量を約37.5 MB（全体の約1%）削減し、機能検証は成功したが、runner の性能差もあり高速化は未確認。

レイヤー共有と Python キャッシュ削除は、速度や互換性を未検証のため採用していない。

詳細な計測ログは [比較実行](https://github.com/stc1988/moddable-ci-images/actions/runs/48951604329) を参照。
