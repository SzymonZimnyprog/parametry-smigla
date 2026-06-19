"""propgen — parametryczny generator śmigieł (parametric propeller generator).

Pakiet do generowania w pełni parametrycznych modeli śmigieł i eksportu do
formatu STEP (oraz STL). Zawiera również moduł doboru liczby łopat
(:mod:`propgen.selector`) oraz bibliotekę gotowych rozwiązań
(:mod:`propgen.presets`).

A package for generating fully parametric propeller models and exporting them
to STEP (and STL). It also ships a blade-count selection engine
(:mod:`propgen.selector`) and a library of ready-made presets
(:mod:`propgen.presets`).

Główne elementy / Main entry points
-----------------------------------
* :class:`propgen.parameters.PropellerSpec` — kompletny opis śmigła.
* :class:`propgen.propeller.Propeller`      — budowa geometrii i eksport.
* :func:`propgen.selector.select_blade_count` — dobór liczby łopat.
* :data:`propgen.presets.PRESETS`           — gotowe rozwiązania.
"""

from __future__ import annotations

__version__ = "1.0.0"

# Lekkie (bezzależnościowe od CAD) moduły importujemy zawsze.
from . import airfoils, distributions  # noqa: F401
from .parameters import (  # noqa: F401
    AirfoilSpec,
    BladeSpec,
    DistributionSpec,
    HubSpec,
    PropellerSpec,
)
from .selector import BladeCountResult, select_blade_count  # noqa: F401

__all__ = [
    "__version__",
    "airfoils",
    "distributions",
    "AirfoilSpec",
    "BladeSpec",
    "DistributionSpec",
    "HubSpec",
    "PropellerSpec",
    "BladeCountResult",
    "select_blade_count",
    "load_propeller",
    "Propeller",
]


def __getattr__(name: str):
    """Leniwe importy dla modułów wymagających CadQuery.

    Dzięki temu sam ``import propgen`` (np. dla selektora) nie wymaga
    zainstalowanego CadQuery — geometria ładuje się dopiero przy użyciu.
    """
    if name in ("Propeller",):
        from .propeller import Propeller

        return Propeller
    if name == "load_propeller":
        from .propeller import load_propeller

        return load_propeller
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
