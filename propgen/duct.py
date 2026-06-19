"""Geometria wentylatora kanałowego (EDF): kanał, kierownice (stojan), kadłub.

Trzy elementy budowane tu (wymagają CadQuery/OpenCASCADE):

* :func:`make_duct` — kanał (otulina) jako bryła obrotowa: zaokrąglona warga
  wlotu (bellmouth), sekcja wokół wirnika z luzem końcówki, dysza wylotowa
  o zadanym stosunku pól ``A_wylot/A_wentylatora``.
* :func:`make_center_body` — kadłub centralny (walec + stożek/ogiwa ogonowa),
  do którego mocowane są kierownice; mieści silnik.
* :func:`make_stator_vane` / :func:`make_stator_stage` — kierownice prostujące
  zawirowanie, łączące kadłub z kanałem.

Konwencja osi jak w :mod:`propgen.geometry`: ``Z`` — oś, przepływ od wlotu
(``-Z``) ku wylotowi (``+Z``), płaszczyzna wirnika w ``z = 0``.
"""

from __future__ import annotations

import math
from typing import List, Optional, Sequence, Tuple

import numpy as np

from . import geometry
from .airfoils import make_airfoil

try:
    import cadquery as cq
    from cadquery import Solid, Vector, Wire
    _HAVE_CQ = True
except Exception:  # pragma: no cover
    _HAVE_CQ = False


def _smooth_contour(z_ctrl: Sequence[float], r_ctrl: Sequence[float], n: int) -> Tuple[np.ndarray, np.ndarray]:
    """Gładki kontur ``r(z)`` przez punkty kontrolne (PCHIP jeśli jest scipy)."""
    z_ctrl = np.asarray(z_ctrl, dtype=float)
    r_ctrl = np.asarray(r_ctrl, dtype=float)
    z = np.linspace(z_ctrl[0], z_ctrl[-1], n)
    try:
        from scipy.interpolate import PchipInterpolator

        r = PchipInterpolator(z_ctrl, r_ctrl)(z)
    except Exception:
        r = np.interp(z, z_ctrl, r_ctrl)
    return z, r


# --------------------------------------------------------------------------- #
def make_duct(
    r_fan: float,
    tip_clearance: float,
    wall: float,
    inlet_length: float,
    exit_length: float,
    exit_area_ratio: float = 0.90,
    lip_radius: float = 0.0,
    mouth_extra: float = 0.0,
    center_body_radius_fan: float = 0.0,
    constant_until: float = 0.0,
    n_profile: int = 64,
):
    """Buduje kanał EDF jako bryłę obrotową.

    Parameters
    ----------
    r_fan:
        Wewnętrzny promień kanału w płaszczyźnie wirnika = R_końcówki + luz.
    wall:
        Grubość ścianki.
    inlet_length / exit_length:
        Długość wlotu (przed wirnikiem) i wylotu (za wirnikiem).
    exit_area_ratio:
        Stosunek pola wylotu do pola czynnego wentylatora (dysza zbieżna < 1).
    lip_radius:
        Wysunięcie zaokrąglonej wargi wlotu do przodu.
    mouth_extra:
        O ile gardziel wlotu jest szersza od ``r_fan`` (efekt bellmouth).
    center_body_radius_fan:
        Promień kadłuba w płaszczyźnie wirnika (do obliczenia pola wylotu).
    constant_until:
        Do tego ``z`` (za wirnikiem) kanał pozostaje cylindryczny (pod stojan).
    """
    geometry.require_cadquery()
    r_in = r_fan
    r_cb = center_body_radius_fan
    # promień wewnętrzny wylotu z bilansu pól pierścienia (kadłub zwęża się ~do 0)
    a_fan = max(r_in ** 2 - r_cb ** 2, 1e-6)
    r_exit = math.sqrt(max(exit_area_ratio * a_fan, 1e-6))
    r_exit = min(r_exit, r_in)  # dysza zbieżna

    z0 = -inlet_length
    z_end = exit_length
    z_const = max(constant_until, 0.15 * exit_length)
    r_mouth = r_in + mouth_extra

    # kontur wewnętrzny (front -> tył)
    z_ctrl = [z0, z0 * 0.5, z0 * 0.12, 0.0, z_const, z_end]
    r_ctrl = [r_mouth, r_in + 0.35 * mouth_extra, r_in + 0.04 * mouth_extra,
              r_in, r_in, r_exit]
    zc, rc = _smooth_contour(z_ctrl, r_ctrl, n_profile)
    inner = list(zip(rc.tolist(), zc.tolist()))          # (r, z)
    outer = [(r + wall, z) for (r, z) in inner]          # ścianka o stałej grubości

    # pętla meridionalna: wewn. front->tył, zewn. tył->front, warga zamyka do front
    loop = inner + outer[::-1]
    # zaokrąglona warga wlotu między O_0=(r_mouth+wall, z0) a I_0=(r_mouth, z0)
    lip = lip_radius if lip_radius > 0 else wall * 0.6
    lip_pts = [
        (r_mouth + wall * 0.85, z0 - lip * 0.7),
        (r_mouth + wall * 0.5, z0 - lip),
        (r_mouth + wall * 0.15, z0 - lip * 0.7),
    ]
    loop = loop + lip_pts

    verts = [Vector(float(r), 0.0, float(z)) for (r, z) in loop]
    verts.append(verts[0])
    wire = Wire.makePolygon(verts)
    return Solid.revolve(wire, [], 360.0, Vector(0, 0, 0), Vector(0, 0, 1)), r_exit


# --------------------------------------------------------------------------- #
def make_center_body(
    radius: float,
    z_front: float,
    cyl_end: float,
    tail_tip: float,
    tail_shape: str = "cone",
    motor_bore: float = 0.0,
    nose_tip: Optional[float] = None,
    nose_shape: str = "none",
    n_profile: int = 48,
):
    """Buduje kadłub centralny (stacjonarny) jako bryłę obrotową.

    Walec o promieniu ``radius`` od ``z_front`` do ``cyl_end`` + stożek/ogiwa
    ogonowa do ``tail_tip``.  Opcjonalnie dziób (gdy wirnik nie ma kołpaka).
    """
    geometry.require_cadquery()
    z_ctrl = [z_front, cyl_end]
    r_ctrl = [radius, radius]
    # ogon
    if tail_shape == "ogive":
        zc, rc = _smooth_contour([cyl_end, (cyl_end + tail_tip) / 2, tail_tip],
                                 [radius, radius * 0.55, 0.0], n_profile)
        tail = list(zip(rc.tolist(), zc.tolist()))
    else:  # cone / round
        tail = [(radius, cyl_end), (0.0, tail_tip)]
    # dziób (opcjonalny)
    nose: List[Tuple[float, float]] = []
    if nose_shape and nose_shape != "none" and nose_tip is not None:
        if nose_shape == "ogive":
            zc, rc = _smooth_contour([nose_tip, (nose_tip + z_front) / 2, z_front],
                                     [0.0, radius * 0.55, radius], n_profile)
            nose = list(zip(rc.tolist(), zc.tolist()))
        else:
            nose = [(0.0, nose_tip), (radius, z_front)]

    # profil meridionalny (zamknięty, włącznie z osią r=0)
    front_z = nose[0][1] if nose else z_front
    pts: List[Tuple[float, float]] = [(0.0, front_z)]
    if nose:
        pts += nose
    else:
        pts.append((radius, z_front))
    pts.append((radius, cyl_end))
    pts += tail[1:] if tail and tail[0] == (radius, cyl_end) else tail
    # zamknięcie po osi
    pts.append((0.0, tail[-1][1]))

    verts = [Vector(float(r), 0.0, float(z)) for (r, z) in pts]
    verts.append(verts[0])
    wire = Wire.makePolygon(verts)
    body = Solid.revolve(wire, [], 360.0, Vector(0, 0, 0), Vector(0, 0, 1))
    if motor_bore and motor_bore > 0:
        total = abs(tail_tip - front_z) + 4
        bore = Solid.makeCylinder(motor_bore / 2.0, total)
        bore = bore.translate(Vector(0, 0, front_z - 2))
        body = body.cut(bore)
    return body


# --------------------------------------------------------------------------- #
def make_stator_vane(
    r_inner: float,
    r_outer: float,
    chord: float,
    thickness_ratio: float,
    stagger_deg: float,
    z_center: float,
    airfoil="naca0012",
    lean_deg: float = 0.0,
    n_sections: int = 6,
    section_points: int = 80,
    stack_fraction: float = 0.30,
):
    """Buduje pojedynczą kierownicę (vane) między kadłubem a kanałem.

    Cięciwa jest skierowana głównie osiowo (wzdłuż Z); kąt ``stagger`` (mierzony
    od osi) odchyla profil, by prostować zawirowanie strugi.
    """
    geometry.require_cadquery()
    af = make_airfoil(airfoil)
    # wpuszczenie końców w kadłub i kanał (dla sumy logicznej)
    r0 = r_inner * 0.92
    r1 = r_outer * 1.03
    beta = math.radians(90.0 - stagger_deg)   # 90° => cięciwa osiowa
    M = max(40, section_points)
    wires = []
    for s in np.linspace(0.0, 1.0, max(3, n_sections)):
        r = r0 + (r1 - r0) * s
        coords = geometry.resample_loop(
            af.section(n_points=max(60, M // 2), thickness_ratio=thickness_ratio), M)
        skew = math.tan(math.radians(lean_deg)) * (r - r_inner)
        pts = geometry.place_section(coords, r, chord, beta, rake=z_center,
                                     skew=skew, stack_fraction=stack_fraction)
        wires.append(geometry.section_wire(pts))
    return geometry.loft_blade(wires, ruled=False)


def make_stator_stage(vane, count: int):
    """Powiela kierownicę wokół osi Z na ``count`` pozycji."""
    geometry.require_cadquery()
    return geometry.pattern_blades(vane, count)


def make_mount_flange(inner_radius: float, outer_radius: float, z_center: float,
                      thickness: float, bolt_count: int = 0, bolt_diameter: float = 0.0):
    """Buduje pierścieniowy kołnierz montażowy (z otworami na śruby).

    Pierścień obrotowy od ``inner_radius`` do ``outer_radius``, o grubości
    ``thickness``, wyśrodkowany na ``z_center``; opcjonalne otwory na śruby na
    okręgu w połowie szerokości kołnierza.
    """
    geometry.require_cadquery()
    import cadquery as cq

    ring = (cq.Workplane("XY").workplane(offset=z_center)
            .circle(outer_radius).circle(inner_radius)
            .extrude(thickness, both=True).val())
    if bolt_count and bolt_count > 0 and bolt_diameter > 0:
        bcr = 0.5 * (inner_radius + outer_radius)
        for i in range(bolt_count):
            ang = 2 * math.pi * i / bolt_count
            hole = Solid.makeCylinder(bolt_diameter / 2.0, thickness * 4)
            hole = hole.translate(Vector(bcr * math.cos(ang), bcr * math.sin(ang),
                                         z_center - thickness * 2))
            ring = ring.cut(hole)
    return ring
