# ESPAR 1.0.0

**Visualizing electrostatic interactions in molecular crystals**

Developed by **Koichiro Omasa (大政孝一朗)** · [Japanese guide / 日本語](README.ja.md) · [Citation](CITATION.cff) · [MIT License](LICENSE)

ESPAR shows where electrostatic attraction or repulsion may contribute to contacts between a molecule and its neighbors. It maps two electrostatic potentials onto the same van der Waals surface, one from the central molecule and one from its surroundings. Comparing their product across crystal polymorphs, tautomers or conformers helps identify the contacts most affected by changes in molecular packing or charge distribution.

[Run the synthetic example](#try-a-synthetic-example) to generate the maps and plot locally.

## Reading the maps and plot

The method follows the **electrostatic potential-based attraction and repulsion** (ESPAR) maps and plots proposed by [Koibuchi and colleagues](https://doi.org/10.1021/acs.cgd.3c00940). At each surface vertex $\mathbf{r}_k$, ESPAR evaluates

$$P_k = \phi_{\mathrm{int}}(\mathbf{r}_k)\,\phi_{\mathrm{ex}}(\mathbf{r}_k).$$

The map locates each contact region in three dimensions. Each dot on the plot represents one vertex, with internal potential (i-ESP) on the horizontal axis and external potential (e-ESP) on the vertical axis.

| Potentials at a vertex | ESPAR map | Plot | Interpretation |
|---|---|---|---|
| Opposite signs | Negative, red | Quadrants II and IV | Electrostatic complementarity, consistent with attraction |
| Same nonzero sign | Positive, blue | Quadrants I and III | Like-signed potentials, consistent with repulsion |
| Either value is zero | Zero, white | On an axis | No sign preference from the product |

The product has units of (a.u.)². It is a spatial indicator of electrostatic complementarity. It does not quantify interaction energy, the percentage of stabilization due to electrostatics or the relative stability of crystals. The summary counts vertices, with zero included in *Repulsive* by convention. Vertex counts are sensitive to mesh sampling and do not measure surface area.

## Download the application

When v1.0.0 is released, sign in to GitHub with access to the repository and open [ESPAR Releases](https://github.com/koichiromasa/ESPAR/releases). Under **Assets** choose **ESPAR-1.0.0-macos-arm64.zip** for Apple Silicon or **ESPAR-1.0.0-windows-x64.zip** for Windows x64. The **Source code** archives are for developers. Check the ZIP against the supplied SHA-256, extract the whole archive to a local folder, then open **ESPAR.app** or **ESPAR.exe**. The **Help** menu opens both illustrated manuals. Choose **Help → Create demo…** to generate practice files locally.

## Run locally

The desktop application uses Python, PySide6 and Jmol. The first target is Apple Silicon with macOS 14 or later. Use Python 3.12 and a JDK such as JDK 21. Setup downloads packages from PyPI and Jmol from Maven Central. Analysis runs locally.

```sh
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -e . pytest
python tools/setup_jmol.py
python -m pytest -q
python -m espar
```

1. Choose **CUBE pair**. Select the potential of the central molecule alone, then the potential of the surrounding molecules with the central molecule removed. Both grids must use the same Cartesian frame, potential units and reference, and must cover the entire central surface. Gaussian output logs are optional.
2. Click **Generate**. Switch between **ESP Internal**, **ESP External** and **ESPAR** without changing the view. Use **Stick** or **Ball and stick** to see the central molecule under the surface. Jmol infers bonds from the CUBE geometry.
3. Under **ESPAR plot**, set independent X and Y limits. Choose or type the outward major tick spacing using **X tick step** and **Y tick step**. Use **Auto** to reset the interval. Crowded axes retain the ticks with fewer labels. The plot is square with two 40-bin marginal histograms.
4. Choose an output directory and click **Save all**. The application exports three map PNGs, a 600 dpi plot, JVXL surfaces, numerical CSV and TXT files, vertex coordinates and a JSON record of settings and input hashes. Standalone color bars are optional.

**Open CSV / TXT…** on the plot tab reads existing potential pairs directly. Use a UTF-8 CSV with the header `i-ESP,e-ESP,φintφex` or `ESPint,ESPext,ESPAR`. The third column is optional and checked against the product. You can also reload a **Potentials TXT** export.

**Min / max TXT** saves a separate `_extrema.txt` table with units and full-data extrema, also included in **Save all**. The app shows recognizable method/basis and potential annotations from the two CUBE comment lines. A missing or unrecognized method/basis appears as **Level unknown**. Verify the original calculation log for provenance. The CLI accepts `--only extrema`, `--xtick` and `--ytick`.

The software transforms each surface vertex into the grid coordinates of each CUBE separately and uses trilinear interpolation. Grid origins, shapes and steps may differ. Positive voxel counts specify bohr and negative counts specify angstroms. The program rejects mixed signs and vertices outside a grid.

Use the vertex CSV to relate plotted points to surface coordinates in angstroms. For comparisons between different surfaces, verify spatial correspondence before comparing vertex numbers. Use the original numeric exports for sign statistics near zero, where JVXL quantization may change the sign.

## Try a synthetic example

From the activated environment, choose a new directory for the two example grids. This example uses softened point charges and requires no research files.

```sh
python tools/example.py results/demo
python -m espar results/demo/center.cube results/demo/surroundings.cube \
  --name demo --out results --structure stick --transparency 25 \
  --angles 12 -5 0 --limits 0.08 0.08 0.006 --xlim -0.1 0.1 --ylim -0.2 0.2
```

Run `python -m espar --help` for other options. See the [Japanese manual](README.ja.md), [Mac build guide](docs/LOCAL_MAC_JA.md) and [validation checklist](docs/VALIDATION_JA.md). The Apple Silicon build uses an ad hoc signature for local testing. It has no Developer ID signature or notarization.

## Citation

**Software**

Koichiro Omasa (大政孝一朗). *ESPAR*, version 1.0.0. [Citation metadata](CITATION.cff).

**Method**

Ryo Koibuchi, Isao Yoshikawa, Yasuhiro Shigemitsu, and Hirohiko Houjou. “Comprehensive Computational Analysis of the Polymorph-Dependent Chromism of N-Salicylideneaniline Using a Cluster Model of Molecular Crystals.” *Crystal Growth & Design* **2024**, *24* (1), 238–251. [DOI 10.1021/acs.cgd.3c00940](https://doi.org/10.1021/acs.cgd.3c00940). See Section 3.3 and Figures 9 and 10.

## License

Copyright © 2026 Koichiro Omasa (大政孝一朗). The original ESPAR software and documentation are distributed under the [MIT License](LICENSE). Jmol, Qt, PySide6 and other dependencies retain their [respective licenses](THIRD_PARTY.md).
