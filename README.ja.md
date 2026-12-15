# ESPAR 1.0.0

[English](README.md) · **開発者　Koichiro Omasa（大政孝一朗）** · [MIT License](LICENSE)

ESPAR は、分子結晶の中で**静電相互作用がどの部位で分子間の引力や反発に寄与し得るか**を可視化する研究用デスクトップアプリです。中心分子がつくる静電ポテンシャル（i-ESP）と周囲の分子がつくる静電ポテンシャル（e-ESP）を、中心分子の同じ van der Waals 表面上で比較します。計算と描画はローカルで完結します。

動作例は [合成点電荷モデル](tools/example.py) から手元で作成できます。[Mac 用ガイド](docs/LOCAL_MAC_JA.md) を参照してください。

## 静電相互作用の寄与を読み取る

Koibuchi らが提案した **electrostatic potential-based attraction and repulsion（ESPAR）** の手法に基づきます。マップは電位の相補性が見られる位置を、相関図は内外の電位の組合せと分布を示します。たとえば結晶多形や互変異性体を比較する際は、色範囲と軸範囲を揃え、特定の官能基の近くで赤や青の領域がどう変わるかを見比べます。

| 電位の組合せ | ESPAR マップ | 相関図（横軸 i-ESP、縦軸 e-ESP） |
|---|---|---|
| 異符号 | 負・赤。静電引力への寄与を示唆 | 第 II・IV 象限 |
| 同符号、両方ともゼロ以外 | 正・青。静電反発への寄与を示唆 | 第 I・III 象限 |
| いずれかがゼロ | 白。積はゼロ | 軸上 |

電位の積は静電的な相補性をみる指標です。これだけで相互作用エネルギーや安定化への寄与率、結晶の安定性を定量評価することはできません。集計では便宜上、ゼロを Repulsive に含めます。

## 引用とライセンス

**ソフトウェア**　Koichiro Omasa（大政孝一朗）. *ESPAR*, version 1.0.0. [引用情報](CITATION.cff)

**手法の原著**　Ryo Koibuchi, Isao Yoshikawa, Yasuhiro Shigemitsu, and Hirohiko Houjou. [Comprehensive Computational Analysis of the Polymorph-Dependent Chromism of N-Salicylideneaniline Using a Cluster Model of Molecular Crystals](https://doi.org/10.1021/acs.cgd.3c00940). *Crystal Growth & Design* **2024**, *24* (1), 238–251. §3.3 と図 9・10 を参照してください。

本ソフトウェア独自のコードと文書には [MIT ライセンス](LICENSE) を適用します。Jmol、Qt、PySide6 などは [各ライセンス](THIRD_PARTY.md) に従います。

## GitHub Releases からダウンロードする

1. 非公開の場合は閲覧権限のあるアカウントでサインインして、[ESPAR Releases](https://github.com/koichiromasa/ESPAR/releases) を開きます。
2. v1.0.0 の配布開始後、**Assets** から Apple Silicon Mac は **ESPAR-1.0.0-macos-arm64.zip**、Windows x64 は **ESPAR-1.0.0-windows-x64.zip** を選びます。**Source code** は開発用です。
3. 掲載された SHA-256 と照合し、ローカルにすべて展開します。Mac は **ESPAR.app**、Windows は **ESPAR.exe** を開きます。**Help** から日本語版・英語版の PDF が開けます。**Help → Create demo…** で合成例を作成できます。

## Mac で起動する

配布候補の対象は **Apple Silicon、macOS 14 以降** です。ZIP を展開して ESPAR.app をアプリケーションフォルダに移し、Finder で開きます。Python 3.12、PySide6、Jmol、Java 21 を同梱しています。初回のフォント一覧生成には時間がかかることがあります。

Mac で作成する開発ビルドはローカル検証用のアドホック署名を使います。Apple Developer ID 署名と公証は行っていません。起動を許可できない環境ではソースからの実行を利用してください。改変したアプリは必要に応じて再署名してください。

Mac でソースから実行する場合は [Mac 用ガイド](docs/LOCAL_MAC_JA.md) を参照してください。

## 解析する

1. 「CUBE pair」で中心分子単独、中心分子を除いた周囲分子の順に 2 本の CUBE を選択します。Gaussian の .out、XYZ、PDB は不要です。どちらも同じ実空間の座標系で出力した静電ポテンシャルを使います。格子の形や間隔は別々で構いません。両方の格子で中心分子の表面全体を覆ってください。
2. 「Browse」で CUBE を選ぶと、先頭 2 行から読み取れた計算手法・基底関数と Potential の記載を各入力欄の下に表示します。対応する手法/基底関数の組み合わせを認識できない場合は「Level unknown」と表示します。Potential=SCF だけでは手法や基底関数は確定できません。コメントは作成者の記載なので、厳密な確認には元の計算ログを使ってください。計算名を確認し「Generate」を押すと「Data and inputs」で入力ファイル名、SHA-256、原子数、格子、実測極値、色の飽和点数を確認できます。
3. マップ名をクリックして切り替えます。ドラッグで回転、Shift と左右ドラッグで画面内回転、ホイールまたはスライダーで拡大縮小します。「Reset view」で初期化します。
4. ± の右に正の数を入力します。指数表記も使えます。内外は初期値 0.02 a.u. で連動します。独立に調整するには連動を解除します。ESPAR は初期値 0.005 (a.u.)² です。0.01 や 0.0025 も指定できます。色の変更は計算値や分類に影響しません。
5. 保存先を選び「Save all」を押します。カラーバーの付加とバー単体 PNG の出力は個別に切り替えられます。個別保存では形式をリストで選択し「Save」を押します。保存開始時の視点と範囲を使います。日付と計算名が重複した場合はフォルダ名に連番を付けます。

### 中心分子を重ねる

「3D maps」の「Central molecule」で、初期状態の「Surface only」から「Stick」または「Ball and stick」に切り替えます。「Surface transparency」は 0% で不透明、100% で構造だけが見えます。初期値は 62.5%、刻みは 12.5% です。3 マップの表示と PNG に同じ視点・表現・透明度を使います。色を定量的に比較するときは「Surface only」に戻すと、背景や構造の色が混ざりません。

構造表示には中心 CUBE の原子番号と座標が必要です。Jmol は結合を原子間距離などから推定します。結合の有無や結合次数は元の分子モデルで確認してください。単独の JVXL や数値ファイルを開いたときは構造表示を無効にします。保存する JVXL は各表面のデータです。透明度と分子の表示方法は run.json に記録します。

### 正方形の相関図

手元の数値を使うには「ESPAR plot」タブの「Open CSV / TXT…」でファイルを選びます。CUBE は不要です。CSV は UTF-8 で、先頭行を `i-ESP,e-ESP,φintφex` または `ESPint,ESPext,ESPAR` とします。先頭 2 列だけでも読み込めます。3 列目がある場合は積の整合性を確認します。TXT は「Potentials TXT」で保存した数値ファイルを選びます。

「ESPAR plot」で X（Internal）と Y（External）の下限・上限を a.u. で独立に指定します。「Update plot」または Enter で反映し、「Reset plot」で両軸を ±0.2 に戻します。縦横の範囲が異なる場合も散布図枠と PNG 全体は正方形です。軸ごとの数値の縮尺は変わります。「Square PNG」に一辺の長さを 256 ～ 8192 px で入力します。初期値は 3900 px です。

目盛りは下と左の外向きです。「X tick step」「Y tick step」で主目盛りの間隔を選ぶか、正の値を直接入力します。例えば X を −0.10 ～ 0.10、Y を −0.08 ～ 0.08 とし、両方に 0.02 を入力できます。主目盛りはゼロを基準に置き、副目盛りはその中間に置きます。間隔は表示幅の 1/100 ～ 1 倍です。密な場合は数字だけを間引きます。「Auto」または「Reset plot」で自動設定に戻せます。

青の濃さは点の重なりで変わります。上と右のヒストグラムはそれぞれの軸の表示範囲を 40 等分します。少なくとも一方の軸で範囲を外れた点数を「Outside axes」に示します。Attractive・Repulsive は常に全頂点の集計です。

CUBE から出力した vertices.csv の各行は表面上の 1 頂点です。ESPint と ESPext の組が散布図上の位置、x_A・y_A・z_A が同じ点の空間座標で、ESPAR 列は電位の積です。同じ散布図位置に複数の頂点が重なる場合があります。異なる表面間では頂点番号が同じでも同一位置とは限りません。

## 計算理論

中心分子の原子番号・座標だけを Jmol 13.0.10 の vdW 100% 表面生成に渡し、頂点順と接続を固定します。CUBE の各軸ベクトルを行に持つ行列を A、原点を o、表面頂点を行ベクトル r とすると、格子内座標は (r − o) A⁻¹ です。各軸の小数部を重みに、隣接 8 格子点から三線形補間します。2 本の CUBE に独立にこの変換を適用します。配列の同じ添字同士の積、個別の再中心化、範囲外のゼロ埋めは行いません。

各頂点 k で Iₖ = φint(rₖ)、Eₖ = φext(rₖ)、Pₖ = Iₖ × Eₖ と定義します。Pₖ < 0 は Attractive、Pₖ ≥ 0 は Repulsive です。積の単位は (a.u.)² で、相互作用エネルギーへの換算は行いません。点数比と面積比は区別してください。計算手法は CUBE の作成者が管理し、アプリは分散補正を加えません。

正の格子数は bohr、負の格子数は Å と扱います。1 bohr = 0.529177210903 Å です。格子数の符号が混在するファイル、多軌道、複数成分、特異格子、非有限値は受け付けません。コメントだけでは物理量や座標系の一致を保証できないため、電位の単位と分子配置は入力時に確認してください。

## 出力と再利用

| 出力 | 内容 |
|---|---|
| ESPint、ESPext、ESPAR の PNG | 白背景、同じ直交投影・回転・中心・倍率・照明。既定のマップ領域は 3000 × 3000 px。バーは下部に追加 |
| ESPAR_plot.png | 3900 × 3900 px（変更可）、600 dpi。散布点と周辺ヒストグラムを青 1 色で表示。ゼロは黒の破線。初期値は両軸 ±0.2、上と右に 40 区間のヒストグラム。軸外点は集計に含む |
| CSV、TXT | i-ESP、e-ESP、φintφex の 3 列。TXT は overlap_max、overlap_min、overlap、int_list、ex_list |
| Min / max TXT | `_extrema.txt` に内部 ESP、外部 ESP、ESPAR の最小・最大を単位付きで出力。表示範囲によらず全頂点が対象。CUBE の計算レベルの記載も収録。単独 JVXL は格納された値域のみ。個別保存と Save all に対応 |
| vertices.csv | 1 始まりの頂点番号と x、y、z（Å）、各マップの値 |
| JVXL 3 本 | 共通の表面、各列の実測範囲、表示範囲、配色。Jmol で単独再読込可能 |
| run.json | SHA-256、ソフトウェア版、視点、配色、設定、集計、出力一覧 |
| scale.png | 任意の凡例。ESP は roygb、ESPAR は rwb。負側は赤、正側は青、ESPAR の 0 は白 |

「Replot CSV / TXT」は数値と相関図専用です。「JVXL pair (approximate)」は同一表面・同一順序の ESP Internal と ESP External を読み、復号近似値の積を計算します。「Single JVXL map」ではマップ種類も指定します。ESPAR 単独からは 2 列を復元できません。

JVXL XML 2.2 / 2.3 の単一表面、base90f1 の辺、base90f2 の色、roygb / rwb に対応します。色は値域を 8100 区間に量子化します。頂点位置も辺上で量子化されるため、Jmol の再表示と元のメッシュには微差があります。ゼロ付近の分類を再現する場合は元の CSV を使ってください。マップと保存画像は同じ JVXL を表示します。

## ソースから実行する

Python 3.12 と JDK 21 を推奨します。プロジェクト直下で次を実行します。セットアップ時に PyPI と Maven Central から依存物を取得します。

```sh
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -e . pytest
python tools/setup_jmol.py
python -m espar
```

コマンドラインでも再現できます。

```sh
python -m espar center.cube surrounding.cube --name sample --out results --scales
python -m espar center.cube surrounding.cube --angles 30 10 0 --zoom 115 --limits 0.02 0.02 0.0025 --no-bar
python -m espar center.cube surrounding.cube --structure stick --transparency 62.5
python -m espar center.cube surrounding.cube --structure ball-and-stick --transparency 50
python -m espar table.csv --only plot --xlim -0.10 0.10 --ylim -0.08 0.08 --plot-size 3600
python -m espar table.csv --only plot --xtick 0.05 --ytick 0.1
python -m espar table.csv --only extrema
python -m espar internal.jvxl external.jvxl --out results
python -m espar table.csv --only plot
python -m pytest -q
```

Java の探索には ESPAR_JAVA または PATH を使います。Jmol.jar と Bridge.class は既定でプロジェクトの runtime に置きます。場所は ESPAR_RUNTIME で変更できます。Jmol の版を変える場合は SHA-256 と Java API の整合性を確認し、再コンパイルと回帰試験を実施してください。

## ビルド・検証・管理

Apple Silicon Mac 上での再ビルドには Xcode Command Line Tools、uv、zip、unzip が必要です。セットアップ後に `python tools/build_macos.py` を実行します。出力先は dist/mac です。既存のビルドを保持する場合は `--out dist/別名` を指定してください。macOS での試験項目は docs/VALIDATION_JA.md、同梱物は THIRD_PARTY.md に記載しています。

研究用の入力、数値、画像、照合資料、ログはリポジトリの外に保存してください。自動テストは実行時に作った合成データを使用します。Git に追加する前に `git diff --cached --name-only` を確認してください。
