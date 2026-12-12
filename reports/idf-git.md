# ESP-IDF Git 情報の削減調査

**不採用。** Git 情報を削除すると CoreS3 のビルドが IDF バージョン検出で失敗する。Dockerfile は変更せず、Git 情報を保持する。

| 試したこと | 結果 | 判断 |
| --- | --- | --- |
| インストール後に IDF 配下の .git ディレクトリとサブモジュールの .git 参照を削除 | 非圧縮イメージを約164.9 MB削減。CoreS3 は `Could not detect ESP-IDF version` で失敗（exit 2） | 互換性がないため見送り |
| 削除直前の実バージョンを version.txt に保存（既存ファイルは保持） | CMake 向けの保存は可能だが、Moddable の Git 直接参照を代替できない | 解決策にはならない |

Moddable 10.5.0 の `tools/mcconfig/make.esp32.mk:121` は `git describe --always --abbrev=0` を使用する。ESP-IDF の `idf.py --version` も version.txt を参照せず、Git の fatal と警告を伴って version.cmake にフォールバックする。CMake のサブモジュール確認でも新たな Git エラーが出る。

## 測定条件・容量

origin/main `2e015c9`、Moddable 10.5.0、ESP-IDF v6.1、Linux amd64、IDF_TARGETS=all。Apple Silicon の Docker Desktop でエミュレーション実行。複数ビルドの並行実行・SDK キャッシュ条件が異なるため、時間は参考値。

shallow clone (`--depth 1 --recursive --shallow-submodules`) 完了直後、ツールインストール前に `du -sk` で測定した。

| 対象 | 容量 |
| --- | ---: |
| .git 全体 | 168,340 KiB |
| .git/modules（上記の内数。合算しない） | 98,476 KiB |
| 変更前イメージ | 4,012,074,015 bytes |
| 未採用の実験イメージ | 3,847,177,276 bytes |
| 差 | −164,896,739 bytes |
| 変更前のビルド（冷たい SDK キャッシュ、概算） | 約620.55 sec |
| 実験イメージのビルド（SDK キャッシュあり） | 609.96 sec |
| 変更前の起動・初期化 | 4.76 sec |
| 変更前の CoreS3 | 202.41 sec（成功） |
| 実験イメージの起動・初期化 | 9.88 sec（成功） |
| 実験イメージの CoreS3 | 4.41 sec（失敗。速度比較の対象外） |

ソース、ライセンス、docs、examples は削除対象にしていない。既存 version.txt は無条件に上書きせず、ない場合だけ削除直前の `git describe --always --tags --dirty --match='v*.*'` を保存した。

## バージョンとビルド確認

| 確認 | 変更前 | 実験イメージ |
| --- | --- | --- |
| export.sh | 成功 | 成功 |
| idf.py --version | v6.1-dirty | v6.1.0（新たな Git fatal・警告あり） |
| CMake の IDF_VER | v6.1-dirty | v6.1-dirty |
| 成果物 | .bin の ESP-IDF フィールドは v6.1-dirty | ELF 内で v6.1-dirty を確認 |
| CoreS3 | 成功 | バージョン検出で失敗 |
| ESP32-C3 / Picolibc RTTI | 成功 | 成功（133.94 sec、Git エラーあり） |

サブモジュールの再取得はログに認めなかった。CoreS3 の失敗で互換性を満たさないため、実験イメージの残り3通りの RTTI は実施していない。変更前の成果物は esptool image-info、実験イメージの成果物は ELF の文字列で確認した。

## 単独 PR 要約

ESP-IDF Git 情報の削除は約164.9 MB削減できるが、Moddable のバージョン検出を壊すため見送る。イメージ内容の変更はなく、README と調査記録だけを追加する。共通の Math テストは6件すべて成功。GHCR の圧縮サイズと新規ランナーでの pull/展開時間は将来採用する場合の公開後追跡項目とし、計測目的の公開はしていない。
