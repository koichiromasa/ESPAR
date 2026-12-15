"""Build both illustrated manuals on macOS from the same synthetic example."""

import os
import re
from dataclasses import replace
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


def edition(lang, images, overlays, stats):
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
                               wordWrap="CJK" if ja and cjk.search(jp) else None,
                               textColor=HexColor(color))
        words = cjk.sub(lambda m: f'<font name="JP">{m[0]}</font>', tr(jp, en))
        p = Paragraph(words, style)
        _, h = p.wrap(w, 900)
        if h > height + 0.1:
            raise ValueError((lang, c.getPageNumber(), y, h, height, tr(jp, en)))
        p.drawOn(c, x, HEIGHT-y-h)

    def caption(y, number, description, size=10):
        """Use the same English figure captions and word breaks in both editions."""
        content = f'<font name="Bold">Fig. {number}</font>   {description}'
        para(y, content, content, 34, size=size, color=MUTED)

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

    def molecule(x, y, sites, scale, color):
        """Draw the demo's O-H bonds in projection. Colors identify the ESP source."""
        _, _, ox, oy, _ = sites[0]
        atoms = [(x + (a-ox)*scale, HEIGHT-y + (b-oy)*scale)
                 for _, _, a, b, _ in sites]
        c.saveState()
        c.setStrokeColor(HexColor(color))
        c.setLineWidth(.38*scale)
        for hx, hy in atoms[1:]:
            c.line(*atoms[0], hx, hy)
        c.setFillColor(HexColor(color))
        c.circle(*atoms[0], .79*scale, fill=1, stroke=0)
        c.setFillColor(HexColor("#FFFFFF"))
        c.setLineWidth(.15*scale)
        for hx, hy in atoms[1:]:
            c.circle(hx, hy, .48*scale, fill=1)
        c.restoreState()

    def leader(points, color):
        c.setStrokeColor(HexColor(color))
        c.setLineWidth(1)
        for (x1, y1), (x2, y2) in zip(points, points[1:]):
            c.line(x1, HEIGHT-y1, x2, HEIGHT-y2)

    def cluster():
        # Project all four molecules at the same scale, without enclosing shapes.
        cx, cy, scale = 124, 173, 10
        for start in range(0, len(SURROUNDINGS), 3):
            sites = SURROUNDINGS[start:start+3]
            _, _, x, y, _ = sites[0]
            molecule(cx+x*scale, cy-y*scale, sites, scale, TEAL)
        molecule(cx, cy, CENTER, scale, BLUE)
        leader([(135, 169), (170, 134), (230, 134)], BLUE)
        leader([(196, 202), (216, 187), (230, 187)], TEAL)
        for y, color, jp, en, desc_jp, desc_en in (
            (138, BLUE, "中心分子", "Central molecule",
             "注目する1分子だけがつくる静電ポテンシャル（ESP）を i-ESP と呼びます。",
             "The selected molecule alone produces the internal electrostatic potential (i-ESP)."),
            (191, TEAL, "周辺分子", "Surrounding molecules",
             "中心分子を除いた残りの分子（ここでは3分子）がつくる電位を e-ESP と呼びます。",
             "The other molecules in the cluster (three here) produce the external potential (e-ESP)."),
        ):
            text(y, tr(jp, en), 12, 240, "Bold", color)
            para(y+5, desc_jp, desc_en, 35, 240, X+W-240, size=10.6)

    def shared_vertex():
        # The fill identifies the source of each potential, never the extent of a grid.
        cx, cy, radius = 141, 237, 53
        box(152, 182, "#CEEFDD", 50, 182)
        c.setStrokeColor(HexColor("#72B99A"))
        c.setLineWidth(.9)
        c.rect(50, HEIGHT-334, 182, 182)
        text(174, "e-ESP", 12, 89, "Bold", TEAL, "center")
        for i, (x, y) in enumerate(((73, 275), (163, 165), (208, 275))):
            molecule(x, y, SURROUNDINGS[3*i:3*i+3], 7, TEAL)

        c.setLineWidth(1.5)
        c.setStrokeColor(HexColor(INK))
        c.setFillColor(HexColor("#A7D2F8"))
        c.circle(cx, HEIGHT-cy, radius, fill=1)
        molecule(cx, cy-15, CENTER, 13, BLUE)
        text(cy+26, "i-ESP", 12, cx, "Bold", "#103F72", "center")
        leader([(cx, cy+radius), (cx, 306)], INK)
        text(319, tr("中心分子の vdW 表面", "Central vdW surface"),
             10.6, cx, "Bold", INK, "center")
        rx = cx+radius
        leader([(rx, cy), (252, cy)], INK)
        c.setFillColor(HexColor("#071924"))
        c.setStrokeColor(HexColor("#FFFFFF"))
        c.setLineWidth(1.35)
        c.circle(rx, HEIGHT-cy, 5.2, fill=1)
        text(cy-8, "r", 14, rx+6, "Bold", INK)

        # Both maps reuse Fig. 1's camera and the same central surface.
        for i, (key, label, jp, en) in enumerate((
            ("ESPint", "i-ESP", "中心分子がつくる ESP", "ESP from the central molecule"),
            ("ESPext", "e-ESP", "周辺分子がつくる ESP", "ESP from the surrounding molecules"),
        )):
            y = 193 + 88*i
            color = TEAL if i else BLUE
            grid = "External" if i else "Internal"
            leader([(252, cy), (252, y), (274, y)], color)
            c.drawImage(str(images / f"{images.name}_{key}.png"),
                        275, HEIGHT-y-42, 84, 84, preserveAspectRatio=True)
            text(y-14, f"{label}   /   ESP {grid}", 12, 367, "Bold", color)
            text(y+5, tr(jp, en), 10.5, 367, "Sans", INK)
            text(y+22, tr(f"{grid} grid から点 r で補間",
                          f"Sample the {grid.lower()} grid at r."),
                 10.1, 367, "Sans", MUTED)
        rule(cy, 276, X+W-276)

    page(1, "Quick start", "結晶・クラスター中の1分子に注目する", "Focus on one molecule in a crystal or cluster")
    cluster()
    rule(239)
    for i, (key, label) in enumerate(zip(("ESPint", "ESPext", "ESPAR"),
                                       ("i-ESP", "e-ESP", "ESPAR"))):
        x = X + (i+.5)*W/3
        text(258, label, 13, x, "Bold", INK, "center")
        c.drawImage(str(overlays / f"{overlays.name}_{key}.png"), x-58, HEIGHT-375,
                    116, 116, preserveAspectRatio=True)
        palette = PALETTES[i]
        step = 128/len(palette)
        for j, color in enumerate(palette):
            box(375, 5, color, x-64+j*step, step+.18)
        limit = "0.015" if i == 2 else "0.10"
        text(393, "−"+limit, 8.6, x-64)
        text(393, "0  "+("(a.u.)²" if i==2 else "a.u."), 8.6, x, align="center")
        text(393, "+"+limit, 8.6, x+64, align="right")
    caption(404, 1, "Four-molecule point-charge model. The central molecule is visible through each surface at 50% transparency. Red is negative and blue is positive. Zero is green for ESP and white for ESPAR.")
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
    row(651, "3   Generate", "右下の％は工程ごとの進捗です。3D maps でドラッグして回転、ホイールで拡大縮小します。図 1 は Ball and stick、透過率 50% です。",
        "The percentage tracks completed steps. In 3D maps, drag to rotate and scroll to zoom. Fig. 1 uses Ball and stick at 50% transparency.", 40)
    row(691, "4   Save all", "Folder で保存先を選びます。単独の図には Save を使います。既存 CSV は 3 ページ、保存形式は 4 ページを参照してください。",
        "Choose a Folder. Use Save for one figure. See page 3 for CSV input and page 4 for output formats.", 40)
    box(737, 42)
    para(741, "合成例は Help → Create demo… で開きます。ソース環境では次のコマンドで作成します。",
         "Choose Help → Create demo… or run the following command in the source environment.", 17, X+12, W-24, 9.8)
    text(770, "python tools/example.py demo", 10.5, X+12, "Sans", TEAL)

    page(2, "Theory", "中心分子の表面で2つの電位を比べる", "Two potentials at one surface point")
    para(110, "Jmol は中心分子の CUBE の原子番号と座標からファンデルワールス（vdW）表面を作ります。左図の青は中心分子がつくる ESP、緑は周辺分子がつくる ESP です。両方を表面上の同じ点 r で求めます。",
         "Jmol builds the van der Waals (vdW) surface from the atomic numbers and coordinates in the central CUBE. ESPAR evaluates both potentials at each point r on this surface.", 40)
    shared_vertex()
    caption(345, 2, "In the schematic, blue denotes the ESP generated by the central molecule (i-ESP) and green denotes the ESP generated by the surrounding molecules (e-ESP). Both are evaluated at the same surface point r.", 9.8)
    section(392, "格子の8点から頂点の値を求める", "Interpolate from the eight corners of a cell")
    para(403, "両方の格子が表面全体を覆えば、原点・間隔・点数は異なっていても構いません。各 CUBE の原点を o、刻みベクトルを行に並べた行列を S とすると、点 r の格子座標は行ベクトル u = (r − o) S<super>−1</super> です。",
         "Both grids must cover the surface, but their origins, spacings and point counts may differ. Let o be the origin of each CUBE and S the matrix of grid step vectors stored as rows. In grid coordinates, point r becomes the row vector u = (r − o) S<super>−1</super>.", 52, size=10.7)
    para(457, "各方向の小数部を t とし、下側に 1 − t、上側に t の重みを付けます。3方向の重みを掛けて8隅の電位の加重和を取ります（三線形補間）。こうして同じ点 r で求めた2つの電位を掛けます。",
         "Along each axis, let t be the fractional part of the grid coordinate. Weight the lower node by 1 − t and the upper by t. Multiply the three weights at each corner and sum the eight weighted potentials (trilinear interpolation). Multiply the two ESPs at r.", 51, size=10.7)
    box(512, 67)
    formula = Paragraph("P(r)  =  φ<sub>int</sub>(r)  ×  φ<sub>ex</sub>(r)",
                        ParagraphStyle("formula", fontName="Sans", fontSize=18,
                                       leading=24, alignment=1, textColor=HexColor(TEAL)))
    formula.wrap(W, 38)
    formula.drawOn(c, X, HEIGHT-543)
    text(563, "(+0.040 a.u.)  ×  (−0.030 a.u.)  =  −0.00120 (a.u.)²", 12, WIDTH/2, "Sans", INK, "center")
    para(590, "P(r) は、クラスター中で分子間の静電的な引力（負・赤）や斥力（正・青）が示唆される領域を可視化します。力や相互作用エネルギーの大きさは直接求められません。",
         "Mapping P(r) on the central molecule shows where electrostatic attraction (negative, red) or repulsion (positive, blue) between molecules in the cluster is likely. This product of potentials does not directly measure force or interaction energy.", 52, size=10.7)
    section(653, "Python で確認する", "Check the pairing in Python")
    para(661, "ソース環境で demo フォルダを作業場所にします。各配列の k 番目が同じ頂点を指します。",
         "Run in demo using the source environment. Index k refers to one vertex in all three arrays.", 18, size=10.5)
    code(685, EXAMPLE)
    text(779, "espar/core.py   calculate, Result      /      espar/cube.py   Cube.sample", 9.5, face="Sans", color=MUTED)

    page(3, "Interpretation", "相関図から符号と分布を読む", "Read the signs and distributions")
    para(111, "ESPAR plot の青い点はそれぞれ表面の1頂点です。横軸は中心分子の i-ESP、縦軸は周辺分子の e-ESP です。原点を通る破線で4つの象限に分かれます。",
         "Each blue dot represents a surface vertex. The horizontal axis shows i-ESP and the vertical axis shows e-ESP. Dashed lines through zero divide the plot into four quadrants.", 47)
    c.drawImage(str(images / f"{images.name}_ESPAR_plot.png"), X-6, HEIGHT-422, 268, 268)
    right = X+279
    text(183, tr("積が負   /   第 II・IV 象限", "Negative   /   Quadrants II and IV"), 12, right, color=RED)
    para(195, "異符号。電位が相補的で、静電引力への寄与を示唆します。積のマップでは赤です。",
         "Opposite signs suggest an attractive electrostatic contribution. The product map shows these regions in red.", 67, right, W-279, 10.6)
    text(268, tr("積が正   /   第 I・III 象限", "Positive   /   Quadrants I and III"), 12, right, color=BLUE)
    para(280, "同符号。静電斥力への寄与を示唆します。積のマップでは青です。",
         "Like signs suggest a repulsive electrostatic contribution. The product map shows these regions in blue.", 67, right, W-279, 10.6)
    text(351, tr("積がゼロ   /   軸上", "Zero   /   On an axis"), 12, right, color=TEAL)
    para(363, "白で表示します。集計上は Repulsive に含まれますが、符号から引力・斥力は判定できません。",
         "White marks zero. The Repulsive count includes zeros by convention. Zero has no sign preference.", 67, right, W-279, 10.6)
    caption(430, 3, "ESPAR plot for the cluster in Fig. 1. Each blue dot represents one surface vertex. The histograms above and to the right show the distributions of i-ESP and e-ESP, each in 40 bins.")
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
        overlays = export(r, demo, "structure",
                          replace(settings, structure="ball-and-stick", transparency=50))
        for lang in ("JA", "EN"):
            edition(lang, images, overlays, r.stats(settings.plot))


if __name__ == "__main__":
    build()
