import argparse
import sys
from pathlib import Path


def main():
    if len(sys.argv) == 1 or sys.argv[1] == "--gui":
        from .gui import launch

        return launch()
    from .core import DEFAULT_AXIS, PlotSettings, calculate, read_numbers
    from .export import Settings, export
    from .maps import read_jvxl
    from .render import STRUCTURES, TRANSPARENCIES

    parser = argparse.ArgumentParser(
        prog="espar",
        description="Analyze electrostatic potentials on a common vdW surface.",
    )
    parser.add_argument(
        "first", type=Path, help="Central CUBE, internal JVXL or CSV/TXT file"
    )
    parser.add_argument(
        "second", type=Path, nargs="?", help="Surrounding CUBE or external JVXL"
    )
    parser.add_argument("-o", "--out", type=Path, default=Path("results"))
    parser.add_argument("--name")
    parser.add_argument("--limits", type=float, nargs=3, default=(0.02, 0.02, 0.005))
    parser.add_argument("--angles", type=float, nargs=3, default=(0.0, 0.0, 0.0))
    parser.add_argument("--zoom", type=float, default=100.0)
    parser.add_argument("--size", type=int, default=3000)
    parser.add_argument(
        "--xlim",
        type=float,
        nargs=2,
        metavar=("MIN", "MAX"),
        help="Internal potential on the X axis (a.u.)",
    )
    parser.add_argument(
        "--ylim",
        type=float,
        nargs=2,
        metavar=("MIN", "MAX"),
        help="External potential on the Y axis (a.u.)",
    )
    for axis in "xy":
        parser.add_argument(
            f"--{axis}tick", type=float, metavar="STEP",
            help=f"{axis.upper()} major tick interval in a.u. (default: automatic)",
        )
    parser.add_argument(
        "--plot-size",
        type=int,
        default=PlotSettings().size,
        metavar="SIDE",
        help="Square plot side in pixels at 600 dpi",
    )
    parser.add_argument(
        "--structure",
        choices=STRUCTURES,
        default="off",
        help="Central molecule from CUBE",
    )
    parser.add_argument(
        "--transparency",
        type=float,
        choices=TRANSPARENCIES,
        default=Settings().transparency,
        help="Surface transparency in percent with --structure",
    )
    parser.add_argument("--no-bar", action="store_true")
    parser.add_argument("--scales", action="store_true")
    parser.add_argument(
        "--only",
        help="e.g. ESPAR.png / ESPint.jvxl / ESPext_scale.png / plot / csv / txt / extrema",
    )
    parser.add_argument(
        "--external", action="store_true", help="Single ESP External JVXL"
    )
    args = parser.parse_args()

    try:
        settings = Settings(
            tuple(args.limits),
            tuple(args.angles),
            args.zoom,
            args.size,
            not args.no_bar,
            args.scales,
            plot=PlotSettings(
                tuple(args.xlim or DEFAULT_AXIS),
                tuple(args.ylim or DEFAULT_AXIS),
                args.plot_size,
                xtick=args.xtick,
                ytick=args.ytick,
            ),
            structure=args.structure,
            transparency=args.transparency,
        )
        if args.first.suffix.lower() == ".jvxl":
            result = read_jvxl(args.first, args.second, 1 if args.external else None)
        elif args.second:
            result = calculate(args.first, args.second)
        elif args.first.suffix.lower() in (".csv", ".txt"):
            result = read_numbers(args.first)
        else:
            parser.error("Specify the surrounding CUBE file as well.")
        print(result.source, result.stats(settings.plot))
        print(
            export(result, args.out, args.name or args.first.stem, settings, args.only)
        )
    except Exception as e:
        parser.exit(1, f"ESPAR: {e}\n")


if __name__ == "__main__":
    sys.exit(main())
