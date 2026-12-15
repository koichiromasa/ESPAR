"""Build both illustrated manuals on macOS from the same synthetic example."""

import os
import re
from pathlib import Path
from tempfile import TemporaryDirectory

from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import Paragraph

from espar import __version__
from espar.core import PlotSettings, calculate
from espar.export import Settings, export
from espar.render import PALETTES
from espar.demo import CENTER, SURROUNDINGS, write_grid

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "output/pdf"
WIDTH, HEIGHT = A4
X, W = 40, WIDTH - 80
INK, TEAL, MUTED = "#14364B", "#006961", "#486278"
PALE, RED, BLUE = "#E7F5F2", "#AA3341", "#165A9E"
RELEASES = "https://github.com/koichiromasa/ESPAR/releases"
DOI = "10.1021/acs.cgd.3c00940"
EXAMPLE = """from espar.core import calculate
r = calculate("center.cube", "surroundings.cube")
assert len(r.xyz) == len(r.internal) == len(r.external)
print(r.stats()["extrema"]["ESPAR"])"""


def edition(lang, images, stats):
    ja = lang == "JA"

    def tr(jp, en):
        return jp if ja else en

    title = tr("操作と理論", "User guide and theory")
    path = OUT / f"ESPAR_User_Manual_{lang}.pdf"
    c = Canvas(str(path), pagesize=A4, pageCompression=1, invariant=1)
    c.setTitle(f"ESPAR  |  {title}  |  {__version__}")
    c.setAuthor("Koichiro Omasa (大政孝一朗)")
    cjk = re.compile(r"([、-ヿ㐀-鿿！-｠]+)")

    def text(y, s, size=11, x=X, face=None, color=INK, align="left"):
        runs = [("JP" if cjk.fullmatch(t) else face or "Sans", t)
                for t in cjk.split(s) if t]
        width = sum(pdfmetrics.stringWidth(t, f, size) for f, t in runs)
        x -= {"right": 1, "center": .5, "left": 0}[align] * width
        if x < 20 or x + width > WIDTH-20:
            raise ValueError((lang, y, s, x, width))
        c.setFillColor(HexColor(color))
        for font, part in runs:
            c.setFont(font, size)
            c.drawString(x, HEIGHT-y, part)
            x += pdfmetrics.stringWidth(part, font, size)

    def rule(y, x=X, w=W, color="#C7D8DF"):
        c.setLineWidth(0.65)
        c.setStrokeColor(HexColor(color))
        c.line(x, HEIGHT - y, x + w, HEIGHT - y)

    def box(y, h, color=PALE, x=X, w=W):
        c.setFillColor(HexColor(color))
        c.rect(x, HEIGHT - y - h, w, h, fill=1, stroke=0)

    def para(y, jp, en, height, x=X, w=W, size=11, color=INK):
        style = ParagraphStyle("p", fontName="Sans", fontSize=size, leading=size*1.53,
                               wordWrap="CJK" if ja else None, textColor=HexColor(color))
        words = cjk.sub(lambda m: f'<font name="JP">{m[0]}</font>', tr(jp, en))
        p = Paragraph(words, style)
        _, h = p.wrap(w, 900)
        if h > height + 0.1:
            raise ValueError((lang, c.getPageNumber(), y, h, height, tr(jp, en)))
        p.drawOn(c, x, HEIGHT-y-h)

    def section(y, jp, en, x=X):
        text(y, tr(jp, en), 14, x, "Bold", TEAL)

    def page(n, topic, jp, en):
        if n > 1:
            c.showPage()
        name = tr(jp, en)
        c.bookmarkPage(topic)
        c.addOutlineEntry(name, topic)
        text(41, "ESPAR", 19, face="Bold", color=TEAL)
        text(40, f"{n:02}    /    {topic.upper()}", 10, X+91, "Bold", MUTED)
        text(40, f"{title}     {lang}", 10, X+W, color=MUTED, align="right")
        rule(55, color=TEAL)
        text(95, name, 23, face="Bold")
        rule(792)
        text(812, "Koichiro Omasa   /   大政孝一朗", 9, face="Sans", color=MUTED)
        text(812, f"ESPAR   ver. {__version__}", 9, WIDTH/2, "Sans", MUTED, "center")
        text(812, f"0{n}    /    04", 10, X+W, "Bold", TEAL, "right")

    def code(y, src):
        lines = src.splitlines()
        box(y, 22+15*len(lines), INK)
        for i, s in enumerate(lines):
            assert pdfmetrics.stringWidth(s, "Sans", 10) < W-24
            text(y+20+i*15, s, 10, X+13, "Sans", "#F6FFFF")

    def row(y, label, jp, en, h=50, offset=149):
        rule(y)
        text(y+20, label, 10.6, face="Bold", color=TEAL)
        para(y+5, jp, en, h-7, X+offset, W-offset, size=10.5)

    page(1, "Quick start", "2つの電位を、同じ分子表面で見る", "Two potentials on one molecular surface")
    para(112, "中心分子と周囲分子がつくる静電ポテンシャル（ESP）を比較します。左から右へ同じ場所を追い、2つの電位の符号が積の色にどう表れるかを見てください。",
         "Compare the electrostatic potentials (ESPs) of a molecule and its neighbors. Follow one patch from left to right to see how the two signs determine the product.", 44, size=12)
    for i, (key, label) in enumerate(zip(("ESPint", "ESPext", "ESPAR"),
                                       ("i-ESP", "e-ESP", "ESPAR"))):
        x = X + (i+.5)*W/3
        text(180, label, 13, x, "Bold", INK, "center")
        c.drawImage(str(images / f"{images.name}_{key}.png"), x-82, HEIGHT-353,
                    164, 164, preserveAspectRatio=True)
        palette = PALETTES[i]
        step = 128/len(palette)
        for j, color in enumerate(palette):
            box(358, 5, color, x-64+j*step, step+.18)
        limit = "0.015" if i == 2 else "0.10"
        text(376, "−"+limit, 8.6, x-64)
        text(376, "0  "+("(a.u.)²" if i==2 else "a.u."), 8.6, x, align="center")
        text(376, "+"+limit, 8.6, x+64, align="right")
    para(393, "図 1　合成点電荷モデル。表面の形と視点は共通です。電位は赤・緑・青、積は赤・白・青の順に負・ゼロ・正を表します。",
         "Fig. 1   Synthetic point charges. All views share a mesh and camera. The two ESP scales run from red through green to blue. The product runs from red through white to blue.", 40, size=10, color=MUTED)
    section(451, "GitHub Releases からダウンロード", "Download from GitHub Releases")
    text(471, RELEASES, 10.8, face="Bold", color=TEAL)
    c.linkURL(RELEASES, (X, HEIGHT-475, X+270, HEIGHT-458), relative=0)
    para(480, f"閲覧権限のあるアカウントでサインインします。配布開始後は v{__version__} の Assets から、Apple Silicon Mac は macos-arm64、Windows は windows-x64 の ZIP を選び、すべて展開します。Source code は開発用です。",
         f"For a private repository, sign in with access. Once v{__version__} is available, open Assets and download the macos-arm64 ZIP for Apple Silicon or the windows-x64 ZIP for Windows. Extract the entire ZIP. The Source code archives are for developers.", 53, size=10.6)
    section(557, "CUBE 2本から始める", "Start with two CUBE files")
    row(571, "1   CUBE pair", "Mac は ESPAR.app、Windows は ESPAR.exe を開きます。上段の Browse で中心分子だけの電位を指定します。",
        "Open ESPAR.app on Mac or ESPAR.exe on Windows. In the first Browse field, choose the ESP of the central molecule alone.", 40)
    row(611, "2   Surroundings", "下段は中心を除いた周囲の電位です。座標系、電位の基準と単位（a.u.）は共通にします。Gaussian の .out は不要です。",
        "Select the ESP of the surroundings without the center. Match the frame, potential reference and units (a.u.). No .out is required.", 40)
    row(651, "3   Generate", "3D maps で表示を切り替え、ドラッグで回転、ホイールで拡大します。Stick と Surface transparency で原子の位置を確認します。",
        "Switch maps, drag to rotate and scroll to zoom. Use Stick and Surface transparency to identify atoms under a patch.", 40)
    row(691, "4   Save all", "Folder で保存先を選びます。単独の図には Save を使います。既存 CSV は 3 ページ、保存形式は 4 ページを参照してください。",
        "Choose a Folder. Use Save for one figure. See page 3 for CSV input and page 4 for output formats.", 40)
    box(737, 42)
    para(741, "合成例は Help → Create demo… で開きます。ソース環境では次のコマンドで作成します。",
         "Choose Help → Create demo… or run the following command in the source environment.", 17, X+12, W-24, 9.8)
    text(770, "python tools/example.py demo", 10.5, X+12, "Sans", TEAL)

    page(2, "Theory", "周囲の電位をどこで評価するか", "Where is the external potential sampled?")
    para(111, "中心分子の CUBE にある原子番号と座標から、Jmol がファンデルワールス（vdW）表面を一度だけ作ります。周囲の電位も、この表面の各頂点 r で読み取ります。",
         "Jmol constructs one van der Waals (vdW) surface from the atomic numbers and positions in the central CUBE. ESPAR samples both potential fields at each vertex r of this surface.", 57)
    # Two registered slices with different origins and spacing. The marker is common.
    for i, (spacing, label) in enumerate(((14, "Internal grid"), (22, "External grid"))):
        cx, cy = X + (i+.5)*W/2, HEIGHT - 240
        box(168, 138, "#F1F6F8", cx-115, 230)
        c.setStrokeColor(HexColor("#B9D2DA"))
        c.setLineWidth(.65)
        for d in range(-110+i*6, 111, spacing):
            c.line(cx+d, cy-59, cx+d, cy+66)
        for d in range(-56, 67, spacing):
            c.line(cx-110, cy+d, cx+110, cy+d)
        c.setFillColor(HexColor("#FFFFFF"))
        c.setStrokeColor(HexColor(TEAL))
        c.setLineWidth(2)
        c.ellipse(cx-77, cy-42, cx+63, cy+42, fill=1)
        c.setFillColor(HexColor(RED))
        c.circle(cx+49, cy+25.2, 4.4, stroke=0, fill=1)
        text(205, "r", 14, cx+56, "Bold", RED)
        text(244, label, 11, cx-7, "Bold", TEAL, "center")
    para(315, "図 2　格子の断面を模式的に示します。赤い点は同じ空間座標です。格子点数や間隔、原点が違っても、両格子が表面全体を覆えば補間できます。",
         "Fig. 2   Schematic slices. Both red dots mark the same position. Grid origins, spacings and dimensions may differ. Both grids must cover the entire surface.", 36, size=10, color=MUTED)
    section(382, "格子の8点から頂点の値を求める", "Interpolate from the eight corners of a cell")
    para(397, "各 CUBE の原点を o、格子の刻みベクトルを行に並べた行列を S とします。行ベクトル u = (r − o) S<super>−1</super> で格子座標を求めます。各方向の小数部を t とし、下側に 1 − t、上側に t の重みを付けます。",
         "Let o be the grid origin and S the matrix of step vectors stored as rows. For each CUBE, convert the row vector r to grid coordinates u = (r − o) S<super>−1</super>. Along each axis, weight the lower node by 1 − t and the upper by t, where t is the fractional position in the cell.", 62, size=10.7)
    para(461, "3方向の重みを掛け、8隅の電位の加重和を取ります（三線形補間）。中心と周囲を別々に補間した後、同じ頂点で電位を掛けます。",
         "Multiply the three weights at each corner and sum the eight weighted potentials. After this trilinear interpolation, multiply the two values at the same vertex.", 44)
    box(512, 67)
    formula = Paragraph("P(r)  =  φ<sub>int</sub>(r)  ×  φ<sub>ex</sub>(r)",
                        ParagraphStyle("formula", fontName="Sans", fontSize=18,
                                       leading=24, alignment=1, textColor=HexColor(TEAL)))
    formula.wrap(W, 38)
    formula.drawOn(c, X, HEIGHT-543)
    text(563, "(+0.040 a.u.)  ×  (−0.030 a.u.)  =  −0.00120 (a.u.)²", 12, WIDTH/2, "Sans", INK, "center")
    section(612, "Python で確認する", "Check the pairing in Python")
    para(626, "ソース環境で demo フォルダを作業場所にします。各配列の k 番目が同じ頂点を指します。",
         "Run in demo using the source environment. Index k refers to one vertex in all three arrays.", 37, size=10.5)
    code(660, EXAMPLE)
    text(765, "espar/core.py   calculate, Result      /      espar/cube.py   Cube.sample", 9.5, face="Sans", color=MUTED)

    page(3, "Interpretation", "相関図から符号と分布を読む", "Read the signs and distributions")
    para(111, "ESPAR plot の青い点はそれぞれ表面の1頂点です。横軸は中心の i-ESP、縦軸は周囲の e-ESP です。原点を通る破線で4つの象限に分かれます。",
         "Each blue dot represents a surface vertex. The horizontal axis shows i-ESP and the vertical axis shows e-ESP. Dashed lines through zero divide the plot into four quadrants.", 47)
    c.drawImage(str(images / f"{images.name}_ESPAR_plot.png"), X-6, HEIGHT-422, 268, 268)
    right = X+279
    text(183, tr("積が負   /   第 II・IV 象限", "Negative   /   Quadrants II and IV"), 12, right, color=RED)
    para(195, "異符号。電位が相補的で、静電引力への寄与を示唆します。積のマップでは赤です。",
         "Opposite signs suggest an attractive electrostatic contribution. The product map shows these regions in red.", 67, right, W-279, 10.6)
    text(268, tr("積が正   /   第 I・III 象限", "Positive   /   Quadrants I and III"), 12, right, color=BLUE)
    para(280, "同符号。静電反発への寄与を示唆します。積のマップでは青です。",
         "Like signs suggest a repulsive electrostatic contribution. The product map shows these regions in blue.", 67, right, W-279, 10.6)
    text(351, tr("積がゼロ   /   軸上", "Zero   /   On an axis"), 12, right, color=TEAL)
    para(363, "白で表示します。集計上は Repulsive に含まれますが、符号から引力・反発は判定できません。",
         "White marks zero. The Repulsive count includes zeros by convention. Zero has no sign preference.", 67, right, W-279, 10.6)
    para(430, "図 3　図 1 の合成例。上と右は各軸を40区間に分けた度数分布です。散布図の青色は符号を表しません。",
         "Fig. 3   The model in Fig. 1. The top and right histograms each use 40 bins. Blue dots encode position only.", 36, size=10, color=MUTED)
    box(476, 41)
    for i, key in enumerate(("vertices", "Attractive", "Repulsive", "outside")):
        label = {"vertices":"Vertices","outside":"Outside axes"}.get(key, key)
        text(501, f"{label}   {stats[key]:,}", 10.6, X+(i+.5)*W/4, "Bold", TEAL, "center")
    section(550, "目盛りを揃えて比較する", "Use common scales for comparisons")
    para(565, "図 3 は X を ±0.10、Y を ±0.20 a.u. とし、X tick step に 0.05、Y tick step に 0.10 を指定しました。Update plot で反映します。主目盛りは外向きで、副目盛りはその中間です。",
         "For Fig. 3, set X to ±0.10 and Y to ±0.20 a.u. Enter 0.05 for X tick step and 0.10 for Y tick step. Click Update plot. Major ticks point outwards, with a minor tick halfway between them.", 56)
    para(627, "既存の表は Open CSV / TXT… から開きます。UTF-8 の CSV なら先頭行を i-ESP,e-ESP とします。3列目の φintφex は任意で、読み込み時に積との一致を検査します。",
         "Open a table with Open CSV / TXT… and use i-ESP,e-ESP as the UTF-8 CSV header. An optional third column named φintφex is checked against the recalculated product.", 57)
    section(709, "解釈の限界", "What the product can tell you")
    para(724, "積は静電的な相補性の指標です。相互作用エネルギーや結晶の安定性をこれだけで求めることはできません。頂点密度は一様とは限らず、点数の割合を表面積の割合とはみなせません。",
         "The product measures local electrostatic complementarity. It cannot determine interaction energies or rank crystal stability on its own. Mesh density varies, so a fraction of vertices does not give an area fraction.", 58, size=10.8)

    page(4, "Reference", "数値を保存し、結果を照合する", "Save and verify your results")
    para(111, "Export で出力の種類を選び Save を押します。Save all では入力に応じた一式を日付と計算名のフォルダに保存します。同名のフォルダがあれば連番が付きます。",
         "Select an output under Export and click Save. Save all writes the available outputs to a dated folder with your chosen name. A number distinguishes repeated exports.", 48)
    row(168, "Min / max TXT", "各列の全頂点の範囲を _extrema.txt に保存します。軸外点や色の飽和も含みます。ESPAR の極値は各頂点の積から求めます。",
        "The _extrema.txt report covers all rows, including clipped colors and points outside the axes. Product extrema come from paired values.", 58)
    row(227, "Potentials CSV / TXT", "再描画や数値比較に使います。座標は含みません。Min / max TXT は要約なので再描画には使えません。",
        "Replot or compare numeric pairs. These files omit coordinates. The separate extrema report alone cannot recreate a plot.", 54)
    row(282, "vertices.csv", "頂点番号（1始まり）と XYZ（Å）を記録します。別の計算と比較するときは点数に加えて、座標と並び順を確認します。",
        "Check the one-based vertex index and XYZ coordinates (Å). To compare runs point by point, verify coordinates and order as well as counts.", 59)
    row(342, "PNG / JVXL", "PNG は図、JVXL は表面の再表示用です。JVXL は圧縮でゼロ付近の符号が変わり得るので、数値は元の CSV で比較します。",
        "Use PNG for figures and JVXL to reopen a surface. Quantization can change a sign near zero. Compare original CSV values for precision.", 58)
    row(401, "_run.json", "入力の SHA-256、表示条件、バージョンを保存します。Data and inputs で入力の役割と色範囲を超えた点数も確認できます。",
        "Keep input SHA-256 hashes, settings and versions. Data and inputs shows the input roles and counts beyond the color limits.", 57)
    section(488, "困ったときの確認点", "Troubleshooting")
    row(502, "Level unknown", "先頭2行から手法と基底関数を読めません。Potential=SCF だけでは判別できません。D3 補正や収束は元の計算ログで確認します。",
        "The two header lines lack a recognized method and basis. Potential=SCF alone is insufficient. Check the original log for dispersion and convergence.", 60)
    row(563, "Outside the grid", "位置や向きが揃っているか、両格子が表面を覆うかを確認します。範囲不足なら格子を広げて CUBE を再作成します。",
        "Check the molecular alignment and grid coverage. Regenerate a larger grid if needed. ESPAR stops at out-of-grid vertices.", 54)
    row(618, "Outside axes", "グラフの表示範囲を広げます。集計は全点を含みます。比較する図では軸・色範囲・視点を揃えてください。",
        "Widen the plot limits. Counts still include all vertices. Match axes, color limits and camera across samples.", 54)
    rule(676)
    text(699, tr("ソース版で極値だけを出力する", "Export only the extrema from the source environment"), 10.5, color=TEAL)
    text(718, "python -m espar demo/center.cube demo/surroundings.cube --only extrema", 10, face="Sans")
    text(750, "R. Koibuchi et al.   Crystal Growth & Design   24 (2024), 238-251.   Section 3.3, Figs. 9-10.", 10, face="Sans", color=MUTED)
    text(768, f"https://doi.org/{DOI}", 10, face="Bold", color=TEAL)
    c.linkURL("https://doi.org/"+DOI, (X, HEIGHT-772, X+230, HEIGHT-756), relative=0)
    c.save()
    print(path)


def build():
    fonts = Path("/System/Library/Fonts/Supplemental")
    gothic = Path("/Applications/Microsoft Word.app/Contents/Resources/DFonts/msgothic.ttc")
    for key, file in (("JP", gothic), ("Sans", fonts/"Arial.ttf"), ("Bold", fonts/"Arial Bold.ttf")):
        source = os.environ.get(f"ESPAR_FONT_{key.upper()}", file)
        pdfmetrics.registerFont(TTFont(key, str(source), subfontIndex=0))
    OUT.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory() as tmp:
        demo = Path(tmp)
        a, b = demo/"center.cube", demo/"surroundings.cube"
        write_grid(a, CENTER)
        write_grid(b, SURROUNDINGS)
        r = calculate(a, b)
        settings = Settings(limits=(.10,.10,.015), angles=(12,-5,0), size=800, bar=False,
                            plot=PlotSettings((-.1,.1),(-.2,.2),1500,.05,.1))
        images = export(r, demo, "model", settings)
        for lang in ("JA", "EN"):
            edition(lang, images, r.stats(settings.plot))


if __name__ == "__main__":
    build()
