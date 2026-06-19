"""Interfejs wiersza poleceń (CLI) dla propgen.

Przykłady::

    python -m propgen presets
    python -m propgen select --application marine --power 37 --rpm 2500 --diameter 0.33
    python -m propgen recommend --preset ul_aircraft --priority quiet
    python -m propgen generate --preset marine_outboard --out smiglo.step --report
    python -m propgen generate --preset ul_aircraft --auto-blades --priority efficiency --out ul.step
    python -m propgen generate --config moj_projekt.yaml --format both --plot
    python -m propgen dump --preset wind_turbine_2m --out wind.yaml
    python -m propgen airfoil --naca 2412 --out 2412.dat --plot 2412.png
"""

from __future__ import annotations

import argparse
import sys
from typing import List, Optional


def _add_overrides(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--blades", type=int, help="wymuś liczbę łopat")
    parser.add_argument("--diameter", type=float, help="nadpisz średnicę (w jednostkach specyfikacji)")
    parser.add_argument("--pitch", type=float, help="nadpisz skok geometryczny")
    parser.add_argument("--hand", choices=["right", "left"], help="skrętność")
    parser.add_argument("--units", choices=["mm", "cm", "m", "in"], help="jednostki długości")
    parser.add_argument("--n-sections", type=int, help="liczba przekrojów (rozdzielczość)")
    parser.add_argument("--section-points", type=int, help="punkty na przekrój")


def _apply_overrides(spec, args) -> None:
    if args.blades is not None:
        spec.num_blades = args.blades
    if args.diameter is not None:
        spec.diameter = args.diameter
    if args.hand:
        spec.hand = args.hand
    if args.units:
        spec.units = args.units
    if args.pitch is not None:
        from .parameters import PitchSpec
        spec.blade.pitch = PitchSpec(mode="geometric", pitch=args.pitch)
    if args.n_sections is not None:
        spec.blade.n_sections = args.n_sections
    if args.section_points is not None:
        spec.blade.section_points = args.section_points


# --------------------------------------------------------------------------- #
def cmd_presets(args) -> int:
    from .presets import describe_presets

    print(describe_presets())
    return 0


def cmd_select(args) -> int:
    from .selector import select_blade_count

    res = select_blade_count(
        application=args.application,
        power_kw=args.power,
        rpm=args.rpm,
        diameter_m=args.diameter,
        max_diameter_m=args.max_diameter,
        forward_speed_ms=args.speed,
        thrust_n=args.thrust,
        priority=args.priority,
        tsr=args.tsr,
        wind_speed_ms=args.wind_speed,
        altitude_m=args.altitude,
        blade_min=args.blade_min,
        blade_max=args.blade_max,
    )
    print(res.summary())
    print()
    print(res.table())
    return 0


def cmd_recommend(args) -> int:
    from .presets import recommend_blades

    res = recommend_blades(args.preset, priority=args.priority)
    print(res.summary())
    print()
    print(res.table())
    return 0


def cmd_dump(args) -> int:
    from .presets import build_spec

    spec = build_spec(args.preset)
    if args.out:
        spec.save(args.out)
        print(f"Zapisano specyfikację: {args.out}")
    else:
        print(spec.to_yaml())
    return 0


def cmd_airfoil(args) -> int:
    import numpy as np

    from .airfoils import make_airfoil

    if args.naca:
        af = make_airfoil(f"naca{args.naca}")
    elif args.name:
        af = make_airfoil(args.name)
    else:
        print("Podaj --naca KOD lub --name NAZWA", file=sys.stderr)
        return 2
    coords = af.section(n_points=args.points, thickness_ratio=args.thickness)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as fh:
            fh.write(f"{af.name}\n")
            for x, y in coords:
                fh.write(f"{x:.6f}  {y:.6f}\n")
        print(f"Zapisano profil: {args.out} ({len(coords)} pkt)")
    if args.plot:
        try:
            import matplotlib
            matplotlib.use("Agg")
            import matplotlib.pyplot as plt
            plt.figure(figsize=(8, 3))
            plt.plot(coords[:, 0], coords[:, 1], "-")
            plt.axis("equal"); plt.grid(True, alpha=0.3); plt.title(af.name)
            plt.savefig(args.plot, dpi=120)
            print(f"Zapisano wykres: {args.plot}")
        except Exception as e:  # pragma: no cover
            print(f"Nie udało się narysować: {e}", file=sys.stderr)
    return 0


def cmd_generate(args) -> int:
    from .parameters import PropellerSpec
    from .presets import build_spec
    from .propeller import Propeller

    if args.preset:
        spec = build_spec(args.preset, auto_blades=args.auto_blades, priority=args.priority)
    elif args.config:
        spec = PropellerSpec.load(args.config)
        if args.auto_blades:
            print("Uwaga: --auto-blades działa tylko z --preset.", file=sys.stderr)
    else:
        print("Podaj --preset NAZWA lub --config PLIK", file=sys.stderr)
        return 2

    _apply_overrides(spec, args)

    issues = spec.validate()
    warns = [i for i in issues if not ("musi" in i or "niemożliwa" in i)]
    for w in warns:
        print(f"  ostrzeżenie: {w}", file=sys.stderr)

    # specyfikacja EDF → zbuduj wentylator kanałowy
    if spec.is_edf():
        from .edf import EDF

        edf = EDF(spec)
        print(f"Buduję EDF: {spec.name}  ({spec.num_blades} łopat, Ø{spec.diameter_mm:.0f} mm) ...")
        edf.build(union_stationary=not args.no_union, verbose=args.verbose)
        out = args.out or f"{spec.name}.step"
        for p in edf.export(out, fmt=args.format):
            print(f"  zapisano: {p}")
        if args.report:
            print()
            print(edf.report())
        if args.save_config:
            spec.save(args.save_config)
            print(f"  zapis specyfikacji: {args.save_config}")
        return 0

    prop = Propeller(spec)
    print(f"Buduję: {spec.name}  ({spec.num_blades} łopat, Ø{spec.diameter_mm:.0f} mm) ...")
    prop.build(union=not args.no_union, verbose=args.verbose)

    out = args.out or f"{spec.name}.step"
    paths = prop.export(out, fmt=args.format)
    for p in paths:
        print(f"  zapisano: {p}")

    if args.report:
        print()
        print(prop.report())
    if args.plot:
        png = prop.plot_blade(args.plot if isinstance(args.plot, str) else "")
        if png:
            print(f"  wykres łopaty: {png}")
    if args.save_config:
        spec.save(args.save_config)
        print(f"  zapis specyfikacji: {args.save_config}")
    return 0


def cmd_analyze(args) -> int:
    from .bem import BladeElementModel, plot_curve
    from . import aero
    from .parameters import PropellerSpec
    from .presets import build_spec

    if args.preset:
        spec = build_spec(args.preset)
    elif args.config:
        spec = PropellerSpec.load(args.config)
    else:
        print("Podaj --preset NAZWA lub --config PLIK", file=sys.stderr)
        return 2
    _apply_overrides(spec, args)

    fluid = aero.get_fluid(args.fluid) if args.fluid else aero.air_isa()
    model = BladeElementModel(spec, n_stations=args.stations)
    rpm = args.rpm

    if args.speed is not None:
        pt = model.analyze(rpm, args.speed, fluid)
        print(f"Analiza BEM: {spec.name} @ {rpm:.0f} rpm, V={args.speed:.1f} m/s")
        print(f"  Ciąg      : {pt.thrust:.2f} N ({pt.thrust/9.81:.2f} kgf)")
        print(f"  Moment    : {pt.torque:.3f} N·m")
        print(f"  Moc       : {pt.power:.1f} W")
        print(f"  J / C_T / C_P : {pt.J:.3f} / {pt.ct:.4f} / {pt.cp:.4f}")
        print(f"  Sprawność η: {pt.efficiency:.3f}")
        return 0

    curve = model.sweep(rpm, j_max=args.j_max, n_points=args.points, fluid=fluid)
    print(f"Charakterystyka BEM: {spec.name} @ {rpm:.0f} rpm")
    print(curve.table())
    be = curve.best_efficiency()
    if be:
        print(f"\n  η_max = {be.efficiency:.3f} przy J = {be.J:.2f} "
              f"(V = {be.V:.1f} m/s, T = {be.thrust:.1f} N)")
    print(f"  Ciąg statyczny (J=0): {curve.points[0].thrust:.1f} N "
          f"({curve.points[0].thrust/9.81:.2f} kgf)")
    if args.plot:
        png = plot_curve(curve, args.plot if isinstance(args.plot, str) else "",
                         title=f"{spec.name} @ {rpm:.0f} rpm")
        if png:
            print(f"  wykres: {png}")
    return 0


def cmd_stator(args) -> int:
    from . import aero
    from .selector import select_stator_count

    tip_mach = args.tip_mach
    if tip_mach is None and args.rpm and args.diameter:
        tip_mach = aero.tip_mach(args.rpm, args.diameter, aero.air_isa())
    res = select_stator_count(
        rotor_blades=args.blades, tip_mach=tip_mach, priority=args.priority,
        vane_min=args.vane_min, vane_max=args.vane_max,
    )
    print(res.summary())
    print()
    print(res.table())
    return 0


def cmd_edf(args) -> int:
    from .edf import EDF
    from .parameters import PropellerSpec
    from .presets import build_spec

    if args.preset:
        spec = build_spec(args.preset, auto_blades=args.auto_blades, priority=args.priority)
    elif args.config:
        spec = PropellerSpec.load(args.config)
    else:
        print("Podaj --preset NAZWA lub --config PLIK", file=sys.stderr)
        return 2

    _apply_overrides(spec, args)
    # zapewnij elementy EDF (gdy preset jest „samym wirnikiem")
    from .parameters import CenterBodySpec, DuctSpec, StatorSpec

    if spec.duct is None:
        spec.duct = DuctSpec()
    if spec.stator is None:
        spec.stator = StatorSpec()
    if spec.center_body is None:
        spec.center_body = CenterBodySpec()
    if args.stators is not None:
        spec.stator.count = args.stators
    if args.exit_ratio is not None:
        spec.duct.exit_area_ratio = args.exit_ratio

    edf = EDF(spec)
    print(f"Buduję EDF: {spec.name}  ({spec.num_blades} łopat, Ø{spec.diameter_mm:.0f} mm) ...")
    edf.build(union_stationary=not args.no_union, verbose=args.verbose)
    out = args.out or f"{spec.name}.step"
    for p in edf.export(out, fmt=args.format):
        print(f"  zapisano: {p}")
    if args.report:
        print()
        print(edf.report())
    if args.save_config:
        spec.save(args.save_config)
        print(f"  zapis specyfikacji: {args.save_config}")
    return 0


# --------------------------------------------------------------------------- #
def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="propgen",
        description="Parametryczny generator śmigieł STEP + dobór liczby łopat.",
    )
    sub = p.add_subparsers(dest="command", required=True)

    # presets
    sp = sub.add_parser("presets", help="lista gotowych rozwiązań")
    sp.set_defaults(func=cmd_presets)

    # select
    sp = sub.add_parser("select", help="dobór liczby łopat dla zadanych warunków")
    sp.add_argument("--application", "-a", default="generic",
                    help="aircraft|turboprop|uav|marine|wind|fan|ducted|hovercraft|pump|generic")
    sp.add_argument("--power", type=float, help="moc [kW]")
    sp.add_argument("--rpm", type=float, help="obroty [obr/min]")
    sp.add_argument("--diameter", type=float, help="średnica [m]")
    sp.add_argument("--max-diameter", type=float, help="maks. średnica [m]")
    sp.add_argument("--speed", type=float, default=0.0, help="prędkość lotu/postępu [m/s]")
    sp.add_argument("--thrust", type=float, help="znany ciąg [N]")
    sp.add_argument("--priority", default="balanced",
                    help="balanced|efficiency|quiet|smooth|low_cost|thrust")
    sp.add_argument("--tsr", type=float, help="wyróżnik szybkobieżności (turbiny)")
    sp.add_argument("--wind-speed", type=float, help="prędkość wiatru [m/s] (turbiny)")
    sp.add_argument("--altitude", type=float, default=0.0, help="wysokość [m] (gęstość ISA)")
    sp.add_argument("--blade-min", type=int)
    sp.add_argument("--blade-max", type=int)
    sp.set_defaults(func=cmd_select)

    # recommend (dla presetu)
    sp = sub.add_parser("recommend", help="dobór liczby łopat dla presetu")
    sp.add_argument("--preset", "-p", required=True)
    sp.add_argument("--priority", default="balanced")
    sp.set_defaults(func=cmd_recommend)

    # dump
    sp = sub.add_parser("dump", help="zrzut specyfikacji presetu (YAML)")
    sp.add_argument("--preset", "-p", required=True)
    sp.add_argument("--out", "-o", help="plik wyjściowy .yaml/.json")
    sp.set_defaults(func=cmd_dump)

    # airfoil
    sp = sub.add_parser("airfoil", help="eksport/rysunek profilu")
    sp.add_argument("--naca", help="kod NACA, np. 2412 lub 23012")
    sp.add_argument("--name", help="nazwa wbudowanego profilu, np. clark_y")
    sp.add_argument("--thickness", type=float, help="docelowe t/c")
    sp.add_argument("--points", type=int, default=120)
    sp.add_argument("--out", "-o", help="plik .dat")
    sp.add_argument("--plot", help="plik PNG wykresu")
    sp.set_defaults(func=cmd_airfoil)

    # generate
    sp = sub.add_parser("generate", help="generuj geometrię i eksportuj STEP/STL")
    src = sp.add_argument_group("źródło")
    src.add_argument("--preset", "-p", help="nazwa presetu")
    src.add_argument("--config", "-c", help="plik specyfikacji YAML/JSON")
    sp.add_argument("--out", "-o", help="plik wyjściowy (domyślnie <nazwa>.step)")
    sp.add_argument("--format", "-f", default="auto",
                    choices=["auto", "step", "stl", "both", "3mf", "amf", "brep", "vrml"],
                    help="format eksportu")
    sp.add_argument("--auto-blades", action="store_true",
                    help="dobierz liczbę łopat selektorem (tylko --preset)")
    sp.add_argument("--priority", default="balanced", help="priorytet doboru łopat")
    sp.add_argument("--no-union", action="store_true",
                    help="nie scalaj w jedną bryłę (zwróć złożenie)")
    sp.add_argument("--report", action="store_true", help="wypisz raport geometrii")
    sp.add_argument("--plot", nargs="?", const=True, help="zapisz wykres łopaty (PNG)")
    sp.add_argument("--save-config", help="zapisz użytą specyfikację do pliku")
    sp.add_argument("--verbose", "-v", action="store_true")
    _add_overrides(sp)
    sp.set_defaults(func=cmd_generate)

    # analyze (charakterystyka BEM)
    sp = sub.add_parser("analyze", help="analiza osiągów (BEM): ciąg/moc/sprawność")
    src = sp.add_argument_group("źródło")
    src.add_argument("--preset", "-p", help="nazwa presetu")
    src.add_argument("--config", "-c", help="plik specyfikacji YAML/JSON")
    sp.add_argument("--rpm", type=float, required=True, help="obroty [obr/min]")
    sp.add_argument("--speed", type=float, help="prędkość lotu [m/s] (pojedynczy punkt)")
    sp.add_argument("--j-max", type=float, default=1.2, help="maks. J w charakterystyce")
    sp.add_argument("--points", type=int, default=13, help="liczba punktów charakterystyki")
    sp.add_argument("--stations", type=int, default=24, help="liczba przekrojów BEM")
    sp.add_argument("--fluid", help="air|water|seawater (domyślnie air)")
    sp.add_argument("--plot", nargs="?", const=True, help="zapisz wykres charakterystyki (PNG)")
    _add_overrides(sp)
    sp.set_defaults(func=cmd_analyze)

    # stator (dobór liczby kierownic EDF)
    sp = sub.add_parser("stator", help="dobór liczby kierownic stojana (EDF)")
    sp.add_argument("--blades", "-b", type=int, required=True, help="liczba łopat wirnika")
    sp.add_argument("--tip-mach", type=float, help="liczba Macha końcówki")
    sp.add_argument("--rpm", type=float, help="obroty (do wyliczenia Ma końcówki)")
    sp.add_argument("--diameter", type=float, help="średnica [m] (do Ma końcówki)")
    sp.add_argument("--priority", default="balanced",
                    help="balanced|quiet|smooth|low_cost")
    sp.add_argument("--vane-min", type=int)
    sp.add_argument("--vane-max", type=int)
    sp.set_defaults(func=cmd_stator)

    # edf (kompletny wentylator kanałowy)
    sp = sub.add_parser("edf", help="generuj kompletny wentylator kanałowy (EDF)")
    src = sp.add_argument_group("źródło")
    src.add_argument("--preset", "-p", help="nazwa presetu (np. edf_70mm_full)")
    src.add_argument("--config", "-c", help="plik specyfikacji YAML/JSON")
    sp.add_argument("--out", "-o", help="plik wyjściowy (domyślnie <nazwa>.step)")
    sp.add_argument("--format", "-f", default="auto",
                    choices=["auto", "step", "stl", "both", "3mf", "amf", "brep", "vrml"],
                    help="format eksportu")
    sp.add_argument("--auto-blades", action="store_true",
                    help="dobierz liczbę łopat wirnika selektorem")
    sp.add_argument("--priority", default="balanced", help="priorytet doboru")
    sp.add_argument("--stators", type=int, help="wymuś liczbę kierownic (0/brak = auto)")
    sp.add_argument("--exit-ratio", type=float, help="stosunek pól dyszy A_wylot/A_went.")
    sp.add_argument("--no-union", action="store_true",
                    help="nie scalaj części nieruchomej w jedną bryłę")
    sp.add_argument("--report", action="store_true", help="wypisz raport EDF")
    sp.add_argument("--save-config", help="zapisz użytą specyfikację do pliku")
    sp.add_argument("--verbose", "-v", action="store_true")
    _add_overrides(sp)
    sp.set_defaults(func=cmd_edf)

    return p


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except (KeyError, ValueError, FileNotFoundError, ImportError) as e:
        print(f"Błąd: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
