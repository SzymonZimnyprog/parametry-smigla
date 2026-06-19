"""Silnik geometrii — budowa bryły śmigła w CadQuery (OpenCASCADE) i eksport STEP.

Łopata powstaje przez **loftowanie** (przeciąganie) przekrojów profilowych
ułożonych wzdłuż promienia: każdy przekrój jest skalowany (cięciwa), obracany o
kąt nastawienia ``β`` (skok) oraz przesuwany osiowo (rake) i obwodowo (skew).
Przekroje są „wpuszczane” w piastę, aby operacja sumy logicznej dała jedną bryłę.

Układ współrzędnych:

* ``Z`` — oś obrotu (ciąg wzdłuż +Z),
* łopata bazowa wychodzi wzdłuż ``+Y`` (promieniowo),
* przekrój na promieniu ``r`` leży w okolicy ``(skew, r, rake)``.

Wymaga pakietu :mod:`cadquery`.  Pozostałe moduły (selektor, profile, rozkłady)
działają bez CadQuery.
"""

from __future__ import annotations

import math
from typing import List, Optional, Sequence, Tuple

import numpy as np

try:
    import cadquery as cq
    from cadquery import Solid, Vector, Wire
    _HAVE_CQ = True
except Exception as exc:  # pragma: no cover
    _HAVE_CQ = False
    _CQ_ERR = exc


def require_cadquery() -> None:
    if not _HAVE_CQ:  # pragma: no cover
        raise ImportError(
            "Ten moduł wymaga pakietu 'cadquery'. Zainstaluj: pip install cadquery\n"
            f"(pierwotny błąd importu: {_CQ_ERR})"
        )


# --------------------------------------------------------------------------- #
# Przekrój → punkty 3D                                                        #
# --------------------------------------------------------------------------- #
def resample_loop(coords: np.ndarray, n: int) -> np.ndarray:
    """Próbkuje zamkniętą pętlę profilu do ``n`` punktów równomiernie po łuku.

    Zapewnia zgodną liczbę i kolejność punktów we wszystkich przekrojach, co
    jest kluczowe dla poprawnego (niesplątanego) loftu.
    """
    pts = np.asarray(coords, dtype=float)
    if not np.allclose(pts[0], pts[-1]):
        pts = np.vstack([pts, pts[0]])
    seg = np.hypot(np.diff(pts[:, 0]), np.diff(pts[:, 1]))
    d = np.concatenate([[0.0], np.cumsum(seg)])
    total = d[-1]
    if total <= 0:
        return np.repeat(pts[:1], n, axis=0)
    # n punktów na [0, total) — bez powtórzenia ostatniego (domknie makePolygon)
    targets = np.linspace(0.0, total, n, endpoint=False)
    x = np.interp(targets, d, pts[:, 0])
    y = np.interp(targets, d, pts[:, 1])
    return np.column_stack([x, y])


def place_section(
    coords2d: np.ndarray,
    radius: float,
    chord: float,
    beta: float,
    rake: float = 0.0,
    skew: float = 0.0,
    stack_fraction: float = 0.30,
    hand_sign: float = 1.0,
) -> np.ndarray:
    """Przekształca znormalizowany profil 2D w punkty 3D danego przekroju łopaty.

    Parameters
    ----------
    coords2d:
        Profil ``(M, 2)``: kolumna 0 = pozycja wzdłuż cięciwy ``∈[0,1]`` (LE→TE),
        kolumna 1 = grubość (oba w ułamkach cięciwy).
    radius:
        Promień przekroju [mm].
    chord:
        Cięciwa [mm].
    beta:
        Kąt nastawienia (skok) [rad] — kąt cięciwy do płaszczyzny obrotu.
    rake, skew:
        Przesunięcie osiowe (Z) i obwodowe (X) [mm].
    stack_fraction:
        Położenie linii sztaplowania wzdłuż cięciwy (0 = LE, 1 = TE).
    hand_sign:
        +1 prawoskrętne, −1 lewoskrętne (lustro w X).
    """
    xc = coords2d[:, 0]
    yc = coords2d[:, 1]
    a = (xc - stack_fraction) * chord          # wzdłuż cięciwy [mm]
    b = yc * chord                             # grubość [mm]
    cb, sb = math.cos(beta), math.sin(beta)
    # ê_chord = (cosβ, 0, sinβ); ê_thick = (-sinβ, 0, cosβ)
    X = (a * cb - b * sb + skew) * hand_sign
    Y = np.full_like(xc, radius)
    Z = a * sb + b * cb + rake
    return np.column_stack([X, Y, Z])


def section_wire(points3d: np.ndarray) -> "Wire":
    """Tworzy zamknięty kontur (Wire) z punktów 3D przekroju."""
    require_cadquery()
    verts = [Vector(float(p[0]), float(p[1]), float(p[2])) for p in points3d]
    verts.append(verts[0])  # domknięcie
    return Wire.makePolygon(verts)


# --------------------------------------------------------------------------- #
# Loft łopaty                                                                 #
# --------------------------------------------------------------------------- #
def loft_blade(wires: Sequence["Wire"], ruled: bool = False) -> "Solid":
    """Loftuje listę przekrojów (od nasady do końca) w jedną bryłę łopaty."""
    require_cadquery()
    if len(wires) < 2:
        raise ValueError("Potrzeba co najmniej 2 przekrojów do loftu.")
    return Solid.makeLoft(list(wires), ruled=ruled)


# --------------------------------------------------------------------------- #
# Piasta                                                                      #
# --------------------------------------------------------------------------- #
def make_hub(
    diameter: float,
    length: float,
    bore_diameter: float = 0.0,
    bore_type: str = "plain",
    bore_front_diameter: float = 0.0,
    bore_back_diameter: float = 0.0,
    key_width: float = 0.0,
    key_depth: float = 0.0,
    bolt_circle_diameter: float = 0.0,
    bolt_count: int = 0,
    bolt_diameter: float = 0.0,
    spinner: bool = False,
    spinner_height: float = 0.0,
    chamfer: float = 0.0,
):
    """Buduje bryłę piasty (z otworem wału, śrubami, opcjonalnym kołpakiem).

    Piasta jest wyśrodkowana w ``z = 0`` i rozciąga się na ``[-L/2, +L/2]``.
    """
    require_cadquery()
    R = diameter / 2.0
    hub = cq.Workplane("XY").circle(R).extrude(length, both=True)

    if chamfer > 0:
        try:
            hub = hub.edges("|Z").chamfer(min(chamfer, R * 0.4))
        except Exception:
            pass

    # kołpak / stożek z przodu (+Z)
    if spinner:
        h = spinner_height if spinner_height > 0 else 1.2 * R
        cone = Solid.makeCone(R, max(R * 0.06, 0.5), h)
        cone = cone.translate(Vector(0, 0, length))
        hub = hub.union(cq.Workplane(obj=cone))

    solid = hub.val()

    # otwór wału
    if bore_diameter and bore_diameter > 0:
        total_len = length * 2 + (spinner_height if spinner else 0) + 4
        if bore_type == "tapered" and bore_front_diameter and bore_back_diameter:
            rf = bore_front_diameter / 2.0
            rb = bore_back_diameter / 2.0
            bore = Solid.makeCone(rb, rf, total_len)
            bore = bore.translate(Vector(0, 0, -length - 2))
        else:
            bore = Solid.makeCylinder(bore_diameter / 2.0, total_len)
            bore = bore.translate(Vector(0, 0, -total_len / 2.0))
        solid = solid.cut(bore)
        # rowek wpustowy (keyway)
        if bore_type == "keyed" and key_width > 0 and key_depth > 0:
            kr = bore_diameter / 2.0
            key = cq.Workplane("XY").center(0, kr + key_depth / 2.0 - key_depth).rect(
                key_width, key_depth
            ).extrude(total_len, both=True).val()
            # umieść rowek na ściance otworu (od strony +Y)
            key = key.translate(Vector(0, kr - key_depth / 2.0, 0))
            solid = solid.cut(key)

    # otwory na śruby (bolt circle)
    if bolt_count and bolt_count > 0 and bolt_diameter > 0 and bolt_circle_diameter > 0:
        bcr = bolt_circle_diameter / 2.0
        total_len = length * 2 + 4
        for i in range(bolt_count):
            ang = 2 * math.pi * i / bolt_count
            x, y = bcr * math.cos(ang), bcr * math.sin(ang)
            hole = Solid.makeCylinder(bolt_diameter / 2.0, total_len)
            hole = hole.translate(Vector(x, y, -total_len / 2.0))
            solid = solid.cut(hole)

    return solid


# --------------------------------------------------------------------------- #
# Montaż: powielenie łopat + suma z piastą                                    #
# --------------------------------------------------------------------------- #
def pattern_blades(blade: "Solid", num_blades: int) -> List["Solid"]:
    """Powiela łopatę wokół osi Z na ``num_blades`` pozycji."""
    require_cadquery()
    out = []
    for i in range(num_blades):
        ang = 360.0 * i / num_blades
        b = blade.rotate(Vector(0, 0, 0), Vector(0, 0, 1), ang)
        out.append(b)
    return out


def assemble(
    blades: Sequence["Solid"],
    hub,
    union: bool = True,
    fillet: float = 0.0,
) -> Tuple[object, bool]:
    """Łączy łopaty z piastą.

    Zwraca ``(kształt, czy_pojedyncza_bryła)``.  Przy ``union=True`` próbuje
    wykonać sumę logiczną (jedna bryła); w razie niepowodzenia zwraca złożenie
    (compound) wielu brył — także poprawne w STEP.
    """
    require_cadquery()
    if not union:
        comp = cq.Compound.makeCompound(list(blades) + [hub])
        return comp, False
    try:
        result = hub
        for b in blades:
            result = result.fuse(b)
        # spróbuj uprościć (scalić współpłaszczyznowe ściany)
        try:
            result = result.clean()
        except Exception:
            pass
        if fillet and fillet > 0:
            try:
                result = result.fillet(fillet, _blade_root_edges(result))
            except Exception:
                pass  # zaokrąglenie bywa zawodne dla złożonych przejść
        return result, True
    except Exception:
        comp = cq.Compound.makeCompound(list(blades) + [hub])
        return comp, False


def _blade_root_edges(shape):  # pragma: no cover - heurystyka
    """Próba wskazania krawędzi przejścia łopata–piasta do zaokrąglenia."""
    return []


# --------------------------------------------------------------------------- #
# Eksport                                                                     #
# --------------------------------------------------------------------------- #
#: obsługiwane formaty eksportu: rozszerzenie -> exportType CadQuery
EXPORT_FORMATS = {
    "step": "STEP", "stp": "STEP", "stl": "STL", "3mf": "3MF", "amf": "AMF",
    "brep": "BREP", "vrml": "VRML", "wrl": "VRML",
}

MESH_FORMATS = {"STL", "3MF", "AMF", "VRML"}


def export_shape(shape, path: str, fmt: str = "auto",
                 tolerance: float = 0.05, angular: float = 0.25) -> str:
    """Eksportuje kształt CAD do pliku (STEP/STL/3MF/AMF/glTF/BREP/VRML)."""
    require_cadquery()
    import os

    import cadquery as cq

    base, ext = os.path.splitext(path)
    key = (fmt or "auto").lower()
    if key == "auto":
        key = ext.lower().lstrip(".")
    if key not in EXPORT_FORMATS:
        raise ValueError(
            f"Nieobsługiwany format: {fmt!r}. Dostępne: {', '.join(sorted(EXPORT_FORMATS))}"
        )
    export_type = EXPORT_FORMATS[key]
    if not ext:
        path = base + "." + key
    if export_type in MESH_FORMATS:
        cq.exporters.export(shape, path, exportType=export_type,
                            tolerance=tolerance, angularTolerance=angular)
    else:
        cq.exporters.export(shape, path, exportType=export_type)
    return path
