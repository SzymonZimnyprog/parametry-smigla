# propgen — parametryczny generator śmigieł STEP

**Kompleksowe narzędzie do generowania w pełni parametrycznych modeli śmigieł
(plików STEP/STL) oraz doboru liczby łopat** dla wielu zastosowań: lotnictwa,
dronów/UAV, śmigieł wodnych, turbin wiatrowych, wentylatorów osiowych i
kanałowych (EDF).

> _Parametric propeller STEP generator with a comprehensive blade-count
> selection engine. Polish-first documentation; the code/API is bilingual._

---

## Co potrafi (najważniejsze)

* 🌀 **Generuje bryłę STEP** (B-rep, OpenCASCADE/CadQuery) przez loftowanie
  przekrojów profilowych — gotową do CAD/CAM/druku 3D. Eksport także do **STL**.
* 🧮 **Dobiera liczbę łopat** na podstawie fizyki (współczynnik mocy na łopatę
  `C_P/B`, obciążenie tarczy, prędkość/Mach końcówki, kawitacja, a dla turbin —
  wyróżnik szybkobieżności TSR) **oraz** heurystyk branżowych i priorytetów
  (sprawność / cisza / gładkość / koszt / ciąg).
* 📦 **Gotowe rozwiązania (presety)**: dron FPV, udźwigowy multirotor, model
  RC, śmigło UL/Rotax, paramotor, śmigło zaburtowe, turbina wiatrowa, wentylator
  HVAC, EDF 70 mm — każdy z punktem pracy i automatycznym doborem łopat.
* 🔧 **Pełna parametryzacja**: dowolny profil (NACA 4/5-cyfrowy, Clark-Y, pliki
  `.dat`), rozkłady cięciwy / skoku / grubości / rake / skew (stałe, liniowe,
  wielomianowe, eliptyczne, spline), mieszanie profili nasada→koniec, piasta z
  otworem wału (gładki/stożkowy/z rowkiem wpustowym), śrubami i kołpakiem.
* 🖥️ **CLI + API Python + pliki YAML/JSON** — wygodne „pliki parametrów".
* 📊 Raporty geometrii i masy, wykresy obrysu/rozkładów (matplotlib).

---

## Instalacja

```bash
git clone https://github.com/szymonzimnyprog/parametry-smigla
cd parametry-smigla
pip install -r requirements.txt        # cadquery, numpy, pyyaml, scipy, matplotlib
# albo jako pakiet z poleceniem `propgen`:
pip install -e ".[full]"
```

Wymagania: Python ≥ 3.9. Generowanie geometrii wymaga `cadquery` (ciągnie
OpenCASCADE). Sam **dobór liczby łopat** i obliczenia działają już z `numpy`
(bez CadQuery).

---

## Szybki start

### 1) Dobór liczby łopat (z poziomu CLI)

```bash
# Śmigło wodne: 37 kW, 2500 rpm, Ø0.33 m, 8 m/s
python -m propgen select --application marine --power 37 --rpm 2500 \
       --diameter 0.33 --speed 8

# Samolot UL z priorytetem sprawności (średnica dobrana automatycznie)
python -m propgen select -a aircraft --power 75 --rpm 2700 --priority efficiency

# Turbina wiatrowa wg wyróżnika szybkobieżności
python -m propgen select -a wind --tsr 7
```

Wynik to **rekomendacja + ranking** kandydatów z ocenami cząstkowymi:

```
>>> Rekomendacja: 3 łopat(y)
Przy 3 łopatach obciążenie mocą na łopatę C_P/B=0.0425 mieści się w korzystnym
pasmie 0.020–0.060. ...

 B       σ    C_P/B  spraw.   hałas  drgania   koszt   wynik   ok
-----------------------------------------------------------------
 3   0.232   0.0425    0.88    0.44     0.45    0.36   0.730  tak *
 4   0.309   0.0319    0.87    0.40     0.38    0.48   0.700  tak
 ...
```

### 2) Generowanie STEP z gotowego rozwiązania

```bash
python -m propgen presets                       # lista presetów
python -m propgen recommend -p ul_aircraft      # ile łopat dla tego presetu?

# zbuduj z automatycznym doborem liczby łopat i zapisem raportu
python -m propgen generate -p marine_outboard --auto-blades --out smiglo.step --report

# wymuś 4 łopaty, eksportuj STEP+STL, narysuj obrys łopaty
python -m propgen generate -p ul_aircraft --blades 4 --format both --plot
```

### 3) Z pliku parametrów (YAML)

```bash
python -m propgen dump -p wind_turbine_2m --out moj.yaml   # zrzut do edycji
# ...edytuj moj.yaml...
python -m propgen generate --config moj.yaml --out turbina.step
```

### 4) Z poziomu Pythona

```python
from propgen import Propeller, PropellerSpec, select_blade_count

# (a) dobór liczby łopat
rec = select_blade_count("uav", power_kw=1.0, rpm=6000, diameter_m=0.4, priority="quiet")
print(rec.recommended, "łopat")

# (b) budowa i eksport
spec = PropellerSpec.from_dict({
    "name": "moje_smiglo", "num_blades": rec.recommended, "units": "mm",
    "diameter": 400.0,
    "blade": {"airfoil": {"kind": "clark_y"},
              "pitch": {"mode": "geometric", "pitch": 200.0},
              "chord": {"kind": "elliptical", "scale": 60, "halfwidth": 0.62}},
    "hub": {"diameter": 70, "length": 30, "bore_diameter": 8},
})
Propeller(spec).build().export_step("moje_smiglo.step")
```

---

## Gotowe rozwiązania (presety)

| Preset | Łopaty | Średnica | Zastosowanie | Opis |
|---|---|---|---|---|
| `drone_5045` | 2 | 5″ | dron/UAV | wyścigowe FPV 5×4.5 |
| `drone_heavy_1855` | 2 | 18″ | dron/UAV | udźwigowy, low-RPM, cichy |
| `rc_aircraft_11x7` | 2 | 11″ | model | aeromodelarskie 11×7 |
| `ul_aircraft` | 3 | 1.7 m | samolot | UL/Rotax 912, kołpak + śruby |
| `paramotor_125` | 2 | 1.25 m | samolot | paramotor/PPG (pchający) |
| `marine_outboard` | 3 | 330 mm | śmigło wodne | silnik zaburtowy ~13″ |
| `wind_turbine_2m` | 3 | 2.0 m | turbina | mała HAWT energetyczna |
| `hvac_fan_600` | 5 | 600 mm | wentylator | osiowy HVAC, rowek wpustowy |
| `edf_70mm` | 7 | 70 mm | EDF | wirnik kanałowy wysokoobrotowy |

Każdy preset można nadpisać (np. `--blades`, `--diameter`, `--pitch`) lub poddać
automatycznemu doborowi liczby łopat (`--auto-blades --priority ...`).

---

## Parametry śmigła (referencja)

Specyfikację opisuje `PropellerSpec` (plik YAML/JSON). Najważniejsze pola:

```yaml
name: moje_smiglo
num_blades: 3
diameter: 1700.0          # w jednostkach `units`
units: mm                 # mm | cm | m | in
hand: right               # right (CW od przodu) | left

blade:
  airfoil: {kind: clark_y}            # profil nasady
  airfoil_tip: {kind: naca4, code: "2408"}   # opcjonalny profil końca (blending)
  chord:        # cięciwa wzdłuż s∈[0,1] (nasada→koniec), w jednostkach długości
    kind: spline
    points: [[0.0, 90], [0.35, 150], [0.7, 130], [1.0, 45]]
  pitch:        # skok: geometryczny (stały) ALBO bezpośredni rozkład kąta β
    mode: geometric        # geometric | beta
    pitch: 1100.0          # długość skoku (mode=geometric)
    # beta_dist: {kind: spline, points: [[0,28],[1,3]]}   # (mode=beta), β w [°]
  thickness:    # grubość względna t/c wzdłuż promienia (bezwymiarowa)
    kind: linear
    root: 0.20
    tip: 0.08
  rake:  0.0    # przesunięcie osiowe (axial) [długość] — może być rozkładem
  skew:  0.0    # przesunięcie obwodowe (sierp/sweep) [długość]
  n_sections: 26          # liczba przekrojów do loftu (rozdzielczość)
  section_points: 130     # punkty na przekrój
  stack_fraction: 0.30    # położenie linii sztaplowania (0=LE, 1=TE)
  tip_chord_frac: 0.08    # zaokrąglenie/zwężenie końcówki

hub:
  diameter: 130           # 0 => auto (frakcja średnicy)
  length: 70              # 0 => auto
  bore_diameter: 0        # otwór wału; 0 => brak
  bore_type: plain        # plain | tapered | keyed
  # tapered: bore_front_diameter / bore_back_diameter
  # keyed:   key_width / key_depth (rowek wpustowy)
  bolt_circle_diameter: 75
  bolt_count: 6
  bolt_diameter: 8
  spinner: true           # kołpak/stożek
  spinner_height: 140
  fillet: 0.0             # zaokrąglenie przejścia łopata–piasta (opcjonalne)
```

**Rodzaje rozkładów** (`kind`): `constant`, `linear` (`root`/`tip`),
`polynomial` (`coeffs`), `elliptical` (`scale`/`center`/`halfwidth`),
`parabolic`, `spline` i `table` (`points: [[s, v], ...]`). Liczba zamiast
słownika = wartość stała.

---

## Jak działa dobór liczby łopat

Selektor odpowiada na pytanie „ile łopat?" łącząc trzy warstwy (szczegóły w
[`docs/THEORY.md`](docs/THEORY.md)):

1. **Fizyka.** Głównym kryterium jest **współczynnik mocy na łopatę**
   `C_P/B`, gdzie `C_P = P / (ρ n³ D⁵)`. Każde zastosowanie ma skalibrowane
   (na bazie realnych konstrukcji) pasmo dobrego `C_P/B`: zbyt wysokie →
   łopaty przeciążone (ryzyko przeciągnięcia, trzeba dodać łopaty); zbyt niskie
   → nadmiar pola i straty tarcia. Dodatkowo liczone są: prędkość i liczba
   Macha końcówki, obciążenie tarczy, ciąg statyczny (teoria strumieniowa) oraz
   **liczba kawitacji** dla śmigieł wodnych. Dla **turbin wiatrowych** stosowany
   jest osobny model oparty na **wyróżniku szybkobieżności λ (TSR)**.
2. **Heurystyki branżowe.** Typowe zakresy liczby łopat (np. samolot 2–3,
   turbina HAWT 3, EDF 5–11).
3. **Priorytety.** Wagi `balanced` / `efficiency` / `quiet` / `smooth` /
   `low_cost` / `thrust` zmieniają ranking.

> ⚠️ Model ma charakter **inżynierskiego doboru wstępnego** („pierwsze
> przybliżenie"). Nie zastępuje analizy BEM/CFD ani badań kawitacyjnych.

---

## Struktura projektu

```
propgen/
  airfoils.py       profile: NACA 4/5, Clark-Y, .dat, fabryka
  distributions.py  rozkłady cięciwy/skoku/grubości/rake/skew + skok↔β
  parameters.py     model danych (dataclasses) + YAML/JSON + jednostki
  aero.py           teoria dysku, C_P/C_T, Mach końcówki, kawitacja, AF
  selector.py       DOBÓR LICZBY ŁOPAT (rdzeń)
  presets.py        gotowe rozwiązania + integracja z doborem
  geometry.py       loft przekrojów, piasta, montaż, eksport (CadQuery)
  propeller.py      klasa Propeller: budowa + eksport + raport + wykresy
  report.py         raporty tekstowe
  cli.py            interfejs wiersza poleceń
presets/            gotowe specyfikacje (YAML)
examples/           przykłady użycia (01–05)
tests/              testy (pytest)
docs/THEORY.md      teoria doboru łopat i konwencje geometrii
```

---

## Uwagi i ograniczenia

* Eksport STEP daje bryłę B-rep; przy dużej liczbie łopat suma logiczna trwa
  dłużej (np. 7 łopat ~kilkanaście sekund). W razie niepowodzenia sumy zwracane
  jest poprawne **złożenie** (compound) wielu brył — opcja `--no-union`.
* Profil Clark-Y jest przybliżeniem tabelarycznym; dla precyzji podaj własny
  plik `.dat` (`{kind: dat, path: ...}`).
* Wartości w selektorze (pasma `C_P/B`, limity Macha, kawitacji) to
  inżynierskie wartości orientacyjne — patrz `docs/THEORY.md`.

## Licencja

MIT — patrz [`LICENSE`](LICENSE).
