# 同梱ライブラリと入手先

ESPAR の解析時に外部サービスへの接続は不要です。Mac 用配布候補には以下の実行環境とライブラリを同梱します。各著作者のライセンスがそれぞれの構成要素に適用されます。

* Jmol 13.0.10 は Jmol Development Team による LGPL 2.1 以降のライブラリです。Maven Central の [Jmol](https://repo.maven.apache.org/maven2/net/sourceforge/jmol/jmol/13.0.10/) の未改変バイナリおよびソース JAR を Resources/runtime に収録します。Python から別プロセスの Java アダプターで呼び出します。
* Qt for Python 6.9.3 の PySide6 Essentials と shiboken6、および Qt ライブラリは共有ライブラリとしてロードします。LGPL 3 の本文を同梱します。対応ソースは [Qt 6.9.3](https://download.qt.io/archive/qt/6.9/6.9.3/single/) と [PySide 6.9.3](https://download.qt.io/official_releases/QtForPython/pyside6/PySide6-6.9.3-src/) を参照してください。ライブラリの差し替え、修正、修正をデバッグする目的でのリバースエンジニアリングについて LGPL の権利を制限しません。配布版のライブラリは Contents/Resources/python/lib/python3.12/site-packages にあります。
* Azul Zulu OpenJDK JRE 21.54+201 を含みます。GPL v2 + Classpath Exception 等の条件、および対応ソース入手の案内は Resources/java/Contents/Home の legal、DISCLAIMER、readme.txt を参照してください。[Azul ダウンロード](https://www.azul.com/downloads/)
* [CPython 3.12](https://www.python.org/) は PSF License 等に従います。[python-build-standalone](https://github.com/astral-sh/python-build-standalone) の macOS arm64 ビルドを使用します。標準ライブラリの LICENSE.txt を含みます。
* NumPy、Pandas、Matplotlib、Seaborn、Pillow、その他の Python 依存物にはそれぞれのライセンスが適用されます。配布物内の各パッケージと dist-info 以下の著作権・ライセンス表記を参照してください。

再配布に先立ち、各依存物のライセンス、ソース提供条件、署名、公証を配布者の責任で確認してください。

## Windows x64 試験版

Windows 用 Python 3.12.16 は python-build-standalone の Windows x86_64 版です。配布物の python/LICENSE.txt と python/Lib/site-packages の各ライセンスを参照してください。Java 21 の Windows 向け Azul Zulu JRE は java に、Jmol 本体とソースは runtime にあります。Qt の共有ライブラリは python/Lib/site-packages/PySide6 にあります。使用許諾とソース入手先は上記に従います。試験ツールには pytest と依存パッケージを同梱します。
