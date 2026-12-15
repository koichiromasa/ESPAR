# Apple Silicon Mac で ESPAR を動かす

README.md と pyproject.toml のあるフォルダで作業します。解析用 CUBE はリポジトリの外に保管してください。公開用の動作例には `python tools/example.py results/example` で生成した合成データを使えます。

## 開発環境と起動

macOS 14 以降で、ターミナルの作業ディレクトリを展開した ESPAR にします。ビルドには Xcode Command Line Tools、uv、zip、unzip とネットワーク接続が必要です。ダウンロードされるのは開発環境と依存ソフトウェアです。

```sh
uname -m
sw_vers -productVersion
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -e . pytest
java -version
python tools/setup_jmol.py
python -m pytest -q
python -m espar
```

GUI を閉じてから、同じターミナルでビルドします。出力先がすでにあれば新しい名前を指定します。

```sh
python -m pip install reportlab==4.4.9
python -m tools.build_manuals
python tools/build_macos.py --out dist/mac-local
codesign --verify --verbose=2 dist/mac-local/ESPAR.app
open dist/mac-local/ESPAR.app
```

生成物は dist/mac-local/ESPAR.app と同じフォルダにある ESPAR-バージョン-macos-arm64.zip です。ローカルビルドの署名は開発用です。一般配布には Developer ID による署名と公証を別途確認してください。起動できない場合は dist/mac-local/ESPAR.app/Contents/MacOS/ESPAR をターミナルから実行し、エラーを確認します。解析済みのファイル名や座標を含むログを共有する際は研究データを取り除いてください。

## 合成データでの動作確認

仮想環境を有効にして、未使用の出力先を指定します。

```sh
python tools/example.py results/demo
python -m espar results/demo/center.cube results/demo/surroundings.cube \
  --name demo --out results --structure stick --transparency 25 \
  --angles 12 -5 0 --limits 0.08 0.08 0.006 --xlim -0.1 0.1 --ylim -0.2 0.2
```

GUI では「CUBE pair」の上段に center.cube、下段に surroundings.cube を指定します。実験データや計算結果の例は Git に収録しません。JDK をプロジェクト内に展開した場合は、その JDK の Contents/Home/bin を PATH の先頭に追加してからセットアップと実行を行います。

## 日英ガイドの作成

`python -m tools.build_manuals` は合成点電荷モデルのみを使って日英各4ページの PDF を output/pdf に生成します。日本語は MS ゴシック（msgothic.ttc 内の MS Gothic）、欧文は Arial と Arial Bold を使います。Mac にインストールしたフォントの場所が異なる場合は ESPAR_FONT_JP、ESPAR_FONT_SANS、ESPAR_FONT_BOLD で各ファイルのパスを指定します。生成後に全ページの文字と図を確認してください。フォントファイル自体や研究用の図は配布物に入れません。

`python -m tools.check_desktop build/desktop-check` で新規の合成例を作り、表示と保存を実際の画面で確認できます。Mac と Windows の比較では、OS・画面倍率・Qt のバージョンに加え、実際の書体、論理ピクセル単位の文字サイズとウィンドウ寸法を記録します。
