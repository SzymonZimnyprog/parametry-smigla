"""Model danych śmigła — parametryczny opis (dataclasses) + serializacja.

Cały opis śmigła mieści się w :class:`PropellerSpec`, który składa się z
:class:`BladeSpec` (łopata) i :class:`HubSpec` (piasta).  Specyfikację można
zapisać/odczytać z YAML lub JSON, co czyni z niej wygodny „plik parametrów”.

Jednostki długości: ``units = "mm"`` lub ``"in"``.  Wewnętrznie generator
geometrii przelicza wszystko na milimetry (STEP zwykle w mm).

The whole propeller is described by :class:`PropellerSpec`, composed of a
:class:`BladeSpec` and a :class:`HubSpec`, serialisable to YAML/JSON.
"""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional, Union

from .distributions import Distribution, PitchModel

Number = Union[int, float]
DistLike = Union[Number, Dict[str, Any], Distribution]

_UNIT_TO_MM = {"mm": 1.0, "millimeter": 1.0, "cm": 10.0, "m": 1000.0, "in": 25.4, "inch": 25.4}


def unit_scale_mm(units: str) -> float:
    u = (units or "mm").lower()
    if u not in _UNIT_TO_MM:
        raise ValueError(f"Nieznana jednostka długości: {units!r}")
    return _UNIT_TO_MM[u]


def as_distribution(x: DistLike) -> Distribution:
    """Zamienia liczbę / słownik / Distribution na obiekt :class:`Distribution`."""
    return Distribution.from_dict(x)


# --------------------------------------------------------------------------- #
@dataclass
class AirfoilSpec:
    """Opis profilu sekcji. Zgodny z :func:`propgen.airfoils.make_airfoil`."""

    kind: str = "naca4"          # naca4 | naca5 | clark_y | e63 | flat | ellipse | dat
    code: str = "2412"           # kod NACA (dla naca4/naca5)
    t: float = 0.12              # grubość bazowa (dla flat/ellipse/naca4 bez code)
    path: str = ""               # ścieżka do .dat (kind=dat)
    name: str = ""

    @classmethod
    def from_dict(cls, d) -> "AirfoilSpec":
        if isinstance(d, AirfoilSpec):
            return d
        if isinstance(d, str):
            s = d.strip().lower()
            if s.endswith(".dat"):
                return cls(kind="dat", path=d, name=os.path.basename(d))
            if s.startswith("naca"):
                digits = s.replace("naca", "")
                return cls(kind="naca5" if len(digits) == 5 else "naca4", code=digits)
            return cls(kind=s)
        return cls(**{k: v for k, v in dict(d).items() if k in cls.__dataclass_fields__})


# --------------------------------------------------------------------------- #
@dataclass
class PitchSpec:
    """Opis skoku/kąta łopaty (serializowalny odpowiednik :class:`PitchModel`)."""

    mode: str = "geometric"                 # geometric | beta
    pitch: float = 0.0                      # skok geometryczny (jednostki długości)
    pitch_dist: Optional[DistLike] = None   # rozkład skoku wzdłuż promienia
    beta_dist: Optional[DistLike] = None    # rozkład kąta β [deg] (mode=beta)

    def to_model(self, length_scale: float = 1.0) -> PitchModel:
        pd = None
        if self.pitch_dist is not None:
            pd = _scaled_distribution(as_distribution(self.pitch_dist), length_scale)
        bd = as_distribution(self.beta_dist) if self.beta_dist is not None else None
        return PitchModel(
            mode=self.mode,
            pitch=self.pitch * length_scale,
            pitch_dist=pd,
            beta_dist=bd,
        )

    @classmethod
    def from_dict(cls, d) -> "PitchSpec":
        if isinstance(d, PitchSpec):
            return d
        if isinstance(d, (int, float)):
            return cls(mode="geometric", pitch=float(d))
        return cls(**{k: v for k, v in dict(d).items() if k in cls.__dataclass_fields__})


def _scaled_distribution(dist: Distribution, scale: float) -> Distribution:
    """Zwraca rozkład długości przeskalowany o ``scale`` (np. cale→mm)."""
    if scale == 1.0:
        return dist
    d = dist.to_dict()
    for key in ("value", "root", "tip", "scale", "peak"):
        if key in d and d[key] is not None:
            d[key] = d[key] * scale
    if d.get("coeffs"):
        d["coeffs"] = [c * scale for c in d["coeffs"]]
    if d.get("points"):
        d["points"] = [(s, v * scale) for (s, v) in d["points"]]
    for key in ("clamp_min", "clamp_max"):
        if d.get(key) is not None:
            d[key] = d[key] * scale
    return Distribution.from_dict(d)


# --------------------------------------------------------------------------- #
@dataclass
class BladeSpec:
    """Geometria pojedynczej łopaty."""

    # profile: jeden, albo różne u nasady i na końcu (blending wzdłuż promienia)
    airfoil: Union[AirfoilSpec, Dict, str] = field(default_factory=AirfoilSpec)
    airfoil_tip: Optional[Union[AirfoilSpec, Dict, str]] = None

    # rozkłady wzdłuż znormalizowanego promienia s∈[0,1]
    chord: DistLike = 0.0          # cięciwa (jednostki długości); 0 => auto
    pitch: Union[PitchSpec, Dict, Number] = field(default_factory=PitchSpec)
    thickness: DistLike = field(default_factory=lambda: {"kind": "linear", "root": 0.20, "tip": 0.08})
    rake: DistLike = 0.0           # przesunięcie osiowe (axial) [długość]
    skew: DistLike = 0.0           # przesunięcie obwodowe (tangential) [długość]

    # geometria nasady/końca
    root_radius: Optional[float] = None   # promień początku łopaty; None => auto
    n_sections: int = 24                   # liczba przekrojów do loftowania
    section_points: int = 120              # punkty na przekrój
    stack_fraction: float = 0.30           # położenie linii sztaplowania (od LE)
    tip_chord_frac: float = 0.08           # ułamek cięciwy referencyjnej na końcu
    root_blend: float = 1.25               # ile razy promień nasady wchodzi w piastę
    auto_chord_fraction: float = 0.16      # auto-cięciwa = frac * R (gdy chord=0)

    def resolve_chord(self, tip_radius_mm: float, length_scale: float) -> Distribution:
        ch = as_distribution(self.chord)
        if ch.kind == "constant" and abs(ch.value) < 1e-12:
            # auto: eliptyczny obrys o rozsądnej cięciwie maksymalnej
            c_max = self.auto_chord_fraction * tip_radius_mm
            return Distribution("elliptical", scale=c_max, center=0.5, halfwidth=0.62, clamp_min=0.0)
        return _scaled_distribution(ch, length_scale)

    def pitch_model(self, length_scale: float) -> PitchModel:
        return PitchSpec.from_dict(self.pitch).to_model(length_scale)


# --------------------------------------------------------------------------- #
@dataclass
class HubSpec:
    """Geometria piasty / głowicy."""

    diameter: float = 0.0          # średnica piasty; 0 => auto (z. funkcji R)
    length: float = 0.0            # długość/grubość piasty (osiowo); 0 => auto
    bore_diameter: float = 0.0     # średnica otworu wału; 0 => brak / auto
    bore_type: str = "plain"       # plain | tapered | keyed
    bore_front_diameter: float = 0.0   # dla tapered
    bore_back_diameter: float = 0.0    # dla tapered
    key_width: float = 0.0         # dla keyed (rowek wpustowy)
    key_depth: float = 0.0
    bolt_circle_diameter: float = 0.0  # okrąg podziałowy śrub
    bolt_count: int = 0
    bolt_diameter: float = 0.0
    spinner: bool = False          # kołpak/stożek z przodu
    spinner_height: float = 0.0    # wysokość kołpaka; 0 => auto
    fillet: float = 0.0            # promień zaokrąglenia łopata-piasta
    auto_diameter_fraction: float = 0.18   # auto: D_hub = frac * D_prop
    auto_length_fraction: float = 0.55     # auto: L_hub = frac * D_hub


# --------------------------------------------------------------------------- #
# Elementy wentylatora kanałowego (EDF)                                       #
# --------------------------------------------------------------------------- #
@dataclass
class DuctSpec:
    """Kanał (otulina) wentylatora kanałowego — bryła obrotowa.

    Definiuje wlot z zaokrągloną wargą (bellmouth), sekcję wokół wirnika z
    luzem końcówki oraz dyszę wylotową o zadanym stosunku pól.
    """

    tip_clearance: float = 0.0        # luz końcówka–kanał; 0 => auto (~0.5% R)
    wall_thickness: float = 0.0       # grubość ścianki; 0 => auto
    inlet_length: float = 0.0         # długość wlotu (przed płaszczyzną wirnika); 0 => auto
    inlet_lip_radius: float = 0.0     # promień zaokrąglenia wargi wlotu; 0 => auto
    inlet_mouth_extra: float = 0.0    # o ile gardziel wlotu jest szersza; 0 => auto
    exit_length: float = 0.0          # długość części wylotowej (za wirnikiem); 0 => auto
    exit_area_ratio: float = 0.90     # A_wylot / A_wentylatora (dysza zbieżna <1)
    n_profile: int = 64               # gładkość konturu obrotu
    # kołnierz montażowy (do mocowania jednostki EDF w kadłubie/gondoli)
    mount_flange: bool = False
    flange_width: float = 0.0         # wysunięcie promieniowe poza ściankę; 0 => auto
    flange_thickness: float = 0.0     # grubość kołnierza (osiowo); 0 => auto
    flange_z: float = 0.0             # położenie osiowe; 0 => przy wylocie
    mount_bolt_count: int = 0
    mount_bolt_diameter: float = 0.0
    auto_clearance_frac: float = 0.006
    auto_wall_frac: float = 0.06      # grubość ścianki = frac * R
    auto_inlet_frac: float = 0.45     # długość wlotu = frac * R
    auto_exit_frac: float = 0.75      # długość wylotu = frac * R


@dataclass
class StatorSpec:
    """Stojan/kierownice (Outlet Guide Vanes) — prostują zawirowanie za wirnikiem.

    Łączą kadłub centralny z kanałem (funkcja konstrukcyjna) i odzyskują energię
    zawirowania (funkcja aerodynamiczna).
    """

    count: int = 0                    # liczba kierownic; 0 => dobór automatyczny
    airfoil: Union[AirfoilSpec, Dict, str] = field(
        default_factory=lambda: AirfoilSpec(kind="naca4", code="0012"))
    chord: DistLike = 0.0             # cięciwa [długość]; 0 => auto
    thickness: DistLike = 0.10        # grubość względna t/c
    stagger: DistLike = 25.0          # kąt skręcenia/deswirl [°] (od osi)
    axial_offset: float = 0.0         # położenie za wirnikiem [długość]; 0 => auto
    lean: float = 0.0                 # pochylenie obwodowe [°]
    n_sections: int = 6
    section_points: int = 80
    stack_fraction: float = 0.30
    auto_chord_frac: float = 0.45     # cięciwa = frac * (R - R_centerbody)
    auto_offset_frac: float = 0.6     # offset = frac * R


@dataclass
class CenterBodySpec:
    """Kadłub centralny (fairing) — kołpak dziobowy + walec + stożek ogonowy.

    Mieści silnik i stanowi wewnętrzny obrys kanału przepływowego.
    """

    radius: float = 0.0               # promień; 0 => z piasty wirnika
    nose_length: float = 0.0          # długość kołpaka dziobowego; 0 => auto
    nose_shape: str = "ogive"         # ogive | cone | round | none
    tail_length: float = 0.0          # długość stożka ogonowego; 0 => auto
    tail_shape: str = "cone"          # cone | ogive | round | none
    motor_bore: float = 0.0           # opcjonalny otwór montażowy silnika
    auto_radius_frac: float = 0.28    # promień = frac * R
    auto_nose_frac: float = 1.4       # długość = frac * R_cb
    auto_tail_frac: float = 2.6       # długość = frac * R_cb


# --------------------------------------------------------------------------- #
@dataclass
class PropellerSpec:
    """Kompletny, parametryczny opis śmigła."""

    name: str = "propeller"
    num_blades: int = 2
    diameter: float = 254.0        # średnica całkowita (w jednostkach `units`)
    units: str = "mm"
    hand: str = "right"            # right (CW od przodu) | left
    blade: BladeSpec = field(default_factory=BladeSpec)
    hub: HubSpec = field(default_factory=HubSpec)
    # opcjonalne elementy EDF (gdy ustawione, budowany jest wentylator kanałowy)
    duct: Optional[DuctSpec] = None
    stator: Optional[StatorSpec] = None
    center_body: Optional[CenterBodySpec] = None
    meta: Dict[str, Any] = field(default_factory=dict)

    # ---------------- pochodne / przelicz. ---------------- #
    @property
    def scale_mm(self) -> float:
        return unit_scale_mm(self.units)

    @property
    def radius_mm(self) -> float:
        return 0.5 * self.diameter * self.scale_mm

    @property
    def diameter_mm(self) -> float:
        return self.diameter * self.scale_mm

    def hub_diameter_mm(self) -> float:
        if self.hub.diameter > 0:
            return self.hub.diameter * self.scale_mm
        return self.hub.auto_diameter_fraction * self.diameter_mm

    def hub_length_mm(self) -> float:
        if self.hub.length > 0:
            return self.hub.length * self.scale_mm
        return self.hub.auto_length_fraction * self.hub_diameter_mm()

    def root_radius_mm(self) -> float:
        if self.blade.root_radius is not None:
            return self.blade.root_radius * self.scale_mm
        return 0.5 * self.hub_diameter_mm()

    def is_edf(self) -> bool:
        """Czy specyfikacja opisuje wentylator kanałowy (ma zdefiniowany kanał)."""
        return self.duct is not None

    def center_body_radius_mm(self) -> float:
        cb = self.center_body
        if cb is not None and cb.radius > 0:
            return cb.radius * self.scale_mm
        return 0.5 * self.hub_diameter_mm()

    # ---------------- walidacja ---------------- #
    def validate(self) -> List[str]:
        """Zwraca listę ostrzeżeń/błędów (pusta => OK)."""
        issues: List[str] = []
        if self.num_blades < 1:
            issues.append("num_blades musi być >= 1")
        if self.num_blades > 12:
            issues.append("num_blades > 12 — nietypowo dużo (sprawdź zamysł)")
        if self.diameter <= 0:
            issues.append("diameter musi być > 0")
        if self.hand not in ("right", "left", "cw", "ccw"):
            issues.append("hand: oczekiwano right/left")
        if self.root_radius_mm() >= self.radius_mm:
            issues.append("promień nasady >= promień końca (geometria niemożliwa)")
        if self.hub_diameter_mm() <= 0:
            issues.append("średnica piasty <= 0")
        bore = self.hub.bore_diameter * self.scale_mm
        if bore > 0 and bore >= self.hub_diameter_mm():
            issues.append("otwór wału >= średnica piasty")
        if self.blade.n_sections < 3:
            issues.append("n_sections musi być >= 3 dla loftowania")
        return issues

    # ---------------- serializacja ---------------- #
    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        return d

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "PropellerSpec":
        d = dict(d)
        blade = d.get("blade", {})
        hub = d.get("hub", {})
        if isinstance(blade, dict):
            b = BladeSpec(**{k: v for k, v in blade.items() if k in BladeSpec.__dataclass_fields__})
            if "airfoil" in blade:
                b.airfoil = AirfoilSpec.from_dict(blade["airfoil"])
            if blade.get("airfoil_tip") is not None:
                b.airfoil_tip = AirfoilSpec.from_dict(blade["airfoil_tip"])
            if "pitch" in blade:
                b.pitch = PitchSpec.from_dict(blade["pitch"])
            blade = b
        if isinstance(hub, dict):
            hub = HubSpec(**{k: v for k, v in hub.items() if k in HubSpec.__dataclass_fields__})

        # opcjonalne elementy EDF
        duct = d.get("duct")
        if isinstance(duct, dict):
            duct = DuctSpec(**{k: v for k, v in duct.items() if k in DuctSpec.__dataclass_fields__})
        stator = d.get("stator")
        if isinstance(stator, dict):
            st = StatorSpec(**{k: v for k, v in stator.items() if k in StatorSpec.__dataclass_fields__})
            if "airfoil" in stator:
                st.airfoil = AirfoilSpec.from_dict(stator["airfoil"])
            stator = st
        cbody = d.get("center_body")
        if isinstance(cbody, dict):
            cbody = CenterBodySpec(
                **{k: v for k, v in cbody.items() if k in CenterBodySpec.__dataclass_fields__})

        known = {k: v for k, v in d.items() if k in cls.__dataclass_fields__}
        known["blade"] = blade
        known["hub"] = hub
        known["duct"] = duct
        known["stator"] = stator
        known["center_body"] = cbody
        return cls(**known)

    def to_yaml(self) -> str:
        import yaml

        return yaml.safe_dump(self.to_dict(), sort_keys=False, allow_unicode=True)

    def save(self, path: str) -> None:
        ext = os.path.splitext(path)[1].lower()
        with open(path, "w", encoding="utf-8") as fh:
            if ext in (".yaml", ".yml"):
                fh.write(self.to_yaml())
            elif ext == ".json":
                json.dump(self.to_dict(), fh, indent=2, ensure_ascii=False)
            else:
                raise ValueError(f"Nieobsługiwane rozszerzenie: {ext}")

    @classmethod
    def load(cls, path: str) -> "PropellerSpec":
        ext = os.path.splitext(path)[1].lower()
        with open(path, "r", encoding="utf-8") as fh:
            if ext in (".yaml", ".yml"):
                import yaml

                data = yaml.safe_load(fh)
            elif ext == ".json":
                data = json.load(fh)
            else:
                raise ValueError(f"Nieobsługiwane rozszerzenie: {ext}")
        return cls.from_dict(data)


# alias dla wygody / convenience aliases
DistributionSpec = Distribution
