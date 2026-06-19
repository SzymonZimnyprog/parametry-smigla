"""Generowanie raportów tekstowych: geometria, aerodynamika, dobór łopat."""

from __future__ import annotations

import math
from typing import Optional


def geometry_report(prop) -> str:
    """Raport geometryczny zbudowanego śmigła (:class:`propgen.Propeller`)."""
    s = prop.spec
    st = prop.stats
    lines = []
    lines.append("=" * 64)
    lines.append(f" ŚMIGŁO: {s.name}")
    lines.append("=" * 64)
    lines.append(f"  Liczba łopat        : {s.num_blades}")
    lines.append(f"  Skrętność (hand)    : {s.hand}")
    lines.append(f"  Średnica            : {st.get('diameter_mm', 0):.1f} mm "
                 f"({st.get('diameter_mm', 0)/25.4:.2f} in)")
    lines.append(f"  Promień             : {st.get('radius_mm', 0):.1f} mm")
    lines.append(f"  Promień nasady      : {st.get('root_radius_mm', 0):.1f} mm")
    lines.append(f"  Pole tarczy         : {st.get('disk_area_mm2', 0)/1e6:.4f} m²")
    lines.append("-" * 64)
    lines.append("  PIASTA")
    lines.append(f"    Średnica          : {st.get('hub_diameter_mm', 0):.1f} mm")
    lines.append(f"    Długość           : {st.get('hub_length_mm', 0):.1f} mm")
    if s.hub.bore_diameter:
        lines.append(f"    Otwór wału        : Ø{s.hub.bore_diameter * s.scale_mm:.1f} mm "
                     f"({s.hub.bore_type})")
    if s.hub.bolt_count:
        lines.append(f"    Śruby             : {s.hub.bolt_count} × Ø"
                     f"{s.hub.bolt_diameter * s.scale_mm:.1f} mm na okręgu Ø"
                     f"{s.hub.bolt_circle_diameter * s.scale_mm:.1f} mm")
    if s.hub.spinner:
        lines.append("    Kołpak (spinner)  : tak")
    lines.append("-" * 64)
    lines.append("  ŁOPATA")
    lines.append(f"    Cięciwa u nasady  : {st.get('chord_root_mm', 0):.1f} mm")
    lines.append(f"    Cięciwa maks.     : {st.get('chord_max_mm', 0):.1f} mm")
    lines.append(f"    β nasada / koniec : {st.get('beta_root_deg', 0):.1f}° / "
                 f"{st.get('beta_tip_deg', 0):.1f}°")
    if "pitch_at_075R_mm" in st:
        p = st["pitch_at_075R_mm"]
        lines.append(f"    Skok @0.75R       : {p:.1f} mm ({p/25.4:.2f} in)")
    af = s.blade.airfoil
    kind = getattr(af, "kind", str(af))
    if isinstance(kind, str) and kind.startswith("naca"):
        af_name = f"NACA {getattr(af, 'code', '')}"
    else:
        af_name = kind
    if getattr(s.blade, "airfoil_tip", None):
        tip_kind = getattr(s.blade.airfoil_tip, "kind", "")
        tip_code = getattr(s.blade.airfoil_tip, "code", "")
        af_name += f"  →  {('NACA ' + tip_code) if str(tip_kind).startswith('naca') else tip_kind} (koniec)"
    lines.append(f"    Profil            : {af_name}")
    lines.append("-" * 64)
    if "volume_cm3" in st:
        lines.append("  MASA (orientacyjnie wg objętości bryły)")
        lines.append(f"    Objętość          : {st['volume_cm3']:.1f} cm³")
        for mat in ("aluminium", "carbon", "nylon", "drewno"):
            key = f"mass_{mat}_g"
            if key in st:
                lines.append(f"    {mat:<16}: {st[key]:.0f} g")
        lines.append("-" * 64)
    valid = prop.is_valid()
    kind = "jedna bryła" if prop.single_solid else "złożenie (compound)"
    lines.append(f"  Geometria CAD       : {kind}, poprawna: {'TAK' if valid else 'nie/?'}")
    lines.append("=" * 64)
    return "\n".join(lines)


def selection_report(result) -> str:
    """Raport doboru liczby łopat (:class:`propgen.selector.BladeCountResult`)."""
    return result.summary() + "\n\n" + result.table()


def design_report(prop, selection=None, operating=None) -> str:
    """Łączony raport: dobór łopat + geometria (+ aero punktu pracy)."""
    parts = []
    if selection is not None:
        parts.append("### DOBÓR LICZBY ŁOPAT ###")
        parts.append(selection_report(selection))
        parts.append("")
    parts.append("### GEOMETRIA ###")
    parts.append(geometry_report(prop))
    return "\n".join(parts)
