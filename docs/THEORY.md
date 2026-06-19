# Teoria: dobór liczby łopat i konwencje geometrii

Dokument opisuje podstawy inżynierskie zaszyte w `propgen`. Model jest celowo
przejrzysty i służy **doborowi wstępnemu** — nie zastępuje analizy BEM/CFD,
metody Hamilton Standard ani badań kawitacyjnych.

---

## 1. Konwencje geometryczne

Układ współrzędnych generatora:

* `Z` — oś obrotu śmigła (ciąg wzdłuż `+Z`),
* łopata bazowa wychodzi wzdłuż `+Y` (kierunek promieniowy),
* płaszczyzna obrotu to `X–Y`.

**Kąt nastawienia (skok) `β`** to kąt między cięciwą przekroju a płaszczyzną
obrotu. Przekrój na promieniu `r` budujemy z profilu 2D `(x_c, y_c)`
(znormalizowanego do cięciwy) wg:

```
ê_chord = (cos β, 0, sin β)        # kierunek cięciwy
ê_thick = (−sin β, 0, cos β)       # kierunek grubości (prostopadły)
punkt3D = r·ŷ + a·ê_chord + b·ê_thick + skew·x̂ + rake·ẑ
gdzie a = (x_c − stack)·c,  b = y_c·c
```

* `stack` (`stack_fraction`) — położenie **linii sztaplowania** wzdłuż cięciwy
  (0 = krawędź natarcia, 1 = krawędź spływu). Wokół tej linii obracamy przekrój.
* `rake` — przesunięcie **osiowe** (wzdłuż `Z`); pochyla łopatę do przodu/tyłu.
* `skew` — przesunięcie **obwodowe** (wzdłuż lokalnego `X`); daje obrys
  szablasty (scimitar/sweep), korzystny akustycznie.
* `hand` — prawo/lewoskrętność (lustro w `X`).

**Skok geometryczny `P`** (droga na obrót) wiąże się z `β`:

```
β(r) = arctan( P / (2π r) )        # stały skok geometryczny
P_lokalny(r) = 2π r · tan β(r)
```

Łopata powstaje przez **loftowanie** (gładkie przeciąganie powierzchni) przez
ciąg przekrojów od nasady do końca. Przekroje są dodatkowo „wpuszczane" w piastę
(kilka przekrojów o promieniu mniejszym od promienia piasty), aby suma logiczna
z piastą dała jedną szczelną bryłę.

---

## 2. Profile lotnicze (airfoils)

* **NACA 4-cyfrowy** (`MPTT`): rozkład grubości
  `y_t = 5t(0.2969√x − 0.1260x − 0.3516x² + 0.2843x³ − a₄x⁴)`
  (`a₄ = 0.1036` dla domkniętej krawędzi spływu), linia ugięcia parametryzowana
  przez `m`, `p`. Profil = linia szkieletowa ± grubość prostopadle.
* **NACA 5-cyfrowy** (standardowy, nierefleksyjny) — z tablicą `(m, k₁)` dla
  serii 210/220/230/240/250.
* **Clark-Y** — klasyczny profil śmigłowy (płaski spód) wczytywany z dołączonej
  tabeli `.dat` (przybliżenie); `t/c ≈ 0.10–0.12`.
* **Własny `.dat`** — format Selig lub Lednicer, automatyczna normalizacja i
  resampling po długości łuku.

Docelową grubość względną `t/c` w danym przekroju uzyskujemy skalując grubość
profilu względem jego linii szkieletowej, dzięki czemu jeden profil obsługuje
cały rozkład grubości łopaty (grubo u nasady, cienko na końcu).

---

## 3. Współczynniki przepływowe

Dla `n` w obrotach na sekundę, średnicy `D`, gęstości `ρ`:

| Wielkość | Wzór |
|---|---|
| Współczynnik postępu | `J = V / (n·D)` |
| Współczynnik mocy | `C_P = P / (ρ n³ D⁵)` |
| Współczynnik ciągu | `C_T = T / (ρ n² D⁴)` |
| Prędkość końcówki | `V_tip = ω·R = (2π n)·R` |
| Śrubowa pręd. końcówki | `V_tip,h = √(V_tip² + V²)` |
| Liczba Macha końcówki | `Ma = V_tip,h / a` |

**Teoria strumieniowa (actuator disk)** — postój/zawis:

```
T = (FM · P · √(2 ρ A))^{2/3}          # ciąg z mocy (FM = figure of merit)
v_i = √( T / (2 ρ A) )                  # prędkość indukowana
P_ideal = T^{3/2} / √(2 ρ A)            # idealna moc indukowana
```

gdzie `A = πR²` to pole tarczy. Sprawność idealna w locie: `η = V / (V + v_i)`.

---

## 4. Dlaczego „współczynnik mocy na łopatę" `C_P/B`?

Liczba łopat to przede wszystkim sposób na **przyjęcie mocy** przy ograniczonej
średnicy (limit Macha/kawitacji/prześwitu) i ustalonych obrotach. Gdy pojedyncza
(lub dwu-) łopata musiałaby mieć nierealnie szeroką cięciwę, dokłada się łopaty.

`C_P = P/(ρ n³ D⁵)` zależy **tylko** od mocy, obrotów i średnicy, więc jest
odporną miarą „ile mocy trzeba przyjąć". Dzieląc przez liczbę łopat dostajemy
obciążenie pojedynczej łopaty `C_P/B`. Kalibracja na realnych konstrukcjach:

| Konstrukcja | `C_P` | `C_P/B` |
|---|---|---|
| Cessna 172 (110 kW, 2700 rpm, Ø1.9 m, 2 łopaty) | ≈ 0.040 | ≈ 0.020 |
| Rotax 912 (75 kW, 2400 rpm, Ø1.7 m, 3 łopaty) | ≈ 0.067 | ≈ 0.022 |
| Dron FPV (mała Ø, wysokie obroty) | 0.05–0.10 | 0.03–0.05 |
| Śmigło zaburtowe (37 kW, 2500 rpm, Ø0.33 m, 3 łopaty) | ≈ 0.13 | ≈ 0.043 |

Stąd skalibrowane **pasma `C_P/B`** (lo / target / hi / max) per zastosowanie
(w `selector.APPLICATIONS`). Powyżej `hi` rośnie kara za sprawność (zbliżanie do
przeciągnięcia), powyżej `max` wariant jest niewykonalny; poniżej `lo` — nadmiar
pola i straty tarcia.

Pomocniczo raportowane:
* **Wypełnienie (solidity)** `σ = B·c̄ / (πR)` — udział pola łopat.
* **Współczynnik aktywności** `AF = (10⁵/16)∫(c/D)(r/R)³ d(r/R)` — miara
  „szerokości" łopaty; całkowite `TAF = B·AF`.

---

## 5. Ograniczenia: Mach końcówki i kawitacja

* **Powietrze:** śrubowa liczba Macha końcówki powinna pozostać poniżej limitu
  (np. ~0.85–0.90 dla śmigieł lotniczych, mniej dla cichych dronów). Przy braku
  zadanej średnicy generator dobiera ją z `V_tip,max = Ma_lim·a` (z odjęciem
  prędkości lotu).
* **Woda:** **liczba kawitacji**
  `σ_c = (p_atm + ρ g h − p_v) / (½ ρ V_tip²)`.
  Gdy `σ_c` spada poniżej ~1.2, rośnie ryzyko kawitacji — należy zwiększyć pole
  łopat (więcej/szersze łopaty), co selektor sygnalizuje ostrzeżeniem.

---

## 6. Turbiny wiatrowe — wyróżnik szybkobieżności (TSR)

Dla turbin (pobór energii) liczba łopat wynika z **wyróżnika szybkobieżności**
`λ = ω R / V_wiatr`, nie z `C_P/B`. Zależność (Glauert/praktyka):

| `λ` (TSR) | Optymalna liczba łopat |
|---|---|
| 1 | 8–24 (wolnobieżne, duży moment — np. pompy wodne) |
| 2 | 6–12 |
| 3 | 3–6 |
| 4 | 3–4 |
| 5–8 | 2–3 (turbiny energetyczne; **3 = standard**) |
| > 8 | 1–2 |

3 łopaty to standard energetyczny: dobry współczynnik mocy `C_p` (blisko granicy
Betza 0.593), gładkość żyroskopowa i akceptowalny koszt. 2 — tańsze, głośniejsze;
wiele łopat — wysoki moment rozruchowy przy niskiej `λ`.

---

## 7. Model oceny i priorytety

Dla każdej liczby łopat `B` w dozwolonym zakresie liczone są indeksy 0..1:

* **sprawność** — bazowo wysoka, malejąca przy `C_P/B` poza pasmem oraz lekko z
  liczbą łopat (interferencja),
* **hałas** — rośnie z liczbą Macha końcówki i przeciążeniem; maleje z liczbą
  łopat (niższy poziom przy danej mocy),
* **drgania/gładkość** — maleją z liczbą łopat (1–2 najgorsze),
* **koszt/masa** — rośnie z liczbą łopat,
* **wykorzystanie mocy/ciągu** — najlepsze, gdy `C_P/B` blisko wartości docelowej.

Wynik to średnia ważona z wagami zależnymi od priorytetu
(`balanced`/`efficiency`/`quiet`/`smooth`/`low_cost`/`thrust`). Rekomendacja
jest dociągana do typowej liczby łopat danego zastosowania, jeśli różnica wyniku
jest znikoma.

---

## 8. Analiza osiągów — metoda elementu łopaty (BEM)

Po zaprojektowaniu geometrii liczymy jej osiągi metodą **Blade Element
Momentum**: łopatę dzielimy na pierścieniowe elementy, dla każdego godzimy siły
z elementu profilu z bilansem pędu (osiowego i obwodowego).

**Charakterystyki profilu (polar).**  Prosty model:
`Cl = Clα·(α − α₀)` z miękkim nasyceniem do `Cl_max` (przeciągnięcie),
`Cd = Cd₀ + k·(Cl − Cl_opt)²`.  Kąt zerowego nośnego `α₀` szacujemy z krzywizny
profilu (cienka teoria), a `Cd₀` z grubości i liczby Reynoldsa.

**Iteracja BEM** (w locie, `V > 0`), z czynnikami indukcji osiowej `a` i
obwodowej `a'`:

```
φ = atan2( V(1+a), Ωr(1−a') )          # kąt napływu
α = β − φ                               # kąt natarcia
Cn = Cl cosφ − Cd sinφ ;  Ct = Cl sinφ + Cd cosφ
a  = 1 / ( 4F sin²φ /(σ'·Cn) − 1 )
a' = 1 / ( 4F sinφcosφ/(σ'·Ct) + 1 )
```

gdzie `σ' = B·c/(2πr)` to lokalne wypełnienie, a `F` — czynnik strat
końcówki/nasady Prandtla.  Po zbieżności całkujemy ciąg i moment po promieniu,
otrzymując `T`, `Q`, `P = ΩQ` oraz współczynniki `C_T`, `C_P` i sprawność
`η = J·C_T/C_P`.  Zawis/postój (`V = 0`) liczony jest osobno przez prędkość
indukowaną (`dT = 4πr ρ v_i² F dr`).

> Model jest „pierwszym przybliżeniem"; najmniej wiarygodny w okolicy `J → 0`
> (przejście zawis↔lot) i przy silnym przeciągnięciu. Spójny z generatorem CAD
> (te same rozkłady `c(r)`, `β(r)`).

---

## 9. Wentylator kanałowy (EDF)

### 9.1. Ciąg i zysk kanału

W postoju, z dyszą o polu wylotu `A_e`, z bilansu masy i energii:

```
P = ½ ρ A_e V_e³ / η_d      ⇒   V_e = (2 η_d P / (ρ A_e))^{1/3}
T = ṁ V_e = ρ A_e V_e²
```

gdzie `η_d` to sprawność wentylatora/kanału (domyślnie ~0.65 — wartość
inżynierska; rzeczywiste EDF mają istotne straty i nie są optymalizowane na
postój).  W przeciwieństwie do śmigła otwartego (którego strumień kurczy się do
~½ pola tarczy) kanał z dyszą daje **zysk ciągu** na postoju, w przybliżeniu:

```
T_kanał / T_otwarte ≈ (2 A_e / A_tarczy)^{1/3}      (typowo ~1.1–1.3)
```

**Dysza zbieżna** (`exit_area_ratio = A_e/A_went < 1`) zwiększa `V_e` (lepiej do
lotu z prędkością), kosztem niższego ciągu statycznego.

### 9.2. Dobór liczby kierownic — teoria Tylera–Sofrina

Interakcja wirnik (B łopat) – stojan (V kierownic) generuje przy harmonicznych
częstotliwości łopatkowej (BPF) **wirujące mody obwodowe** rzędu:

```
m = h·B − k·V          (h — harmoniczna, k — liczba całkowita)
```

Zasady doboru V:

* **Unikaj `V = B`** → powstaje mod `m = 0` (fala płaska), który zawsze
  propaguje i jest bardzo głośny.
* **Preferuj `gcd(B, V) = 1`** (względnie pierwsze) — wspólny dzielnik `g`
  sprawia, że wszystkie mody są wielokrotnościami `g`, co je wzmacnia.
* **Dąż do odcięcia (cut-off)** tonu BPF: mod nie propaguje w kanale, gdy jego
  rząd przewyższa próg zależny od częstotliwości i prędkości obrotowej:

  ```
  |m_min| > B · Ma_końcówki         ⇒  ton BPF odcięty (zanikający)
  ```

  Im niższa `Ma_końcówki`, tym łatwiej o odcięcie (stąd mniej kierownic
  wystarcza przy wolniejszych wentylatorach).

`propgen` ocenia kandydatów (hałas/odcięcie + koszt-masa) i rekomenduje liczbę
kierownic; zwykle `V` względnie pierwsze, w zakresie ~`B+1 … 2B`.

### 9.3. Konwencje geometrii EDF

* **Kanał** — bryła obrotowa: zaokrąglona warga wlotu (bellmouth), sekcja
  cylindryczna wokół wirnika (z luzem końcówki ~0.5–1% R) i dysza wylotowa.
* **Kierownice** — loftowane jak małe łopaty, cięciwa głównie osiowa, z kątem
  `stagger` prostującym strugę; łączą kadłub z kanałem (funkcja konstrukcyjna).
* **Kadłub centralny** — kołpak (na wirniku) + walec + stożek/ogiwa ogonowa
  (stacjonarna, mocuje stojan i mieści silnik).

---

## 10. Literatura / dalsze materiały

* Glauert H., *The Elements of Aerofoil and Airscrew Theory*.
* McCormick B. W., *Aerodynamics, Aeronautics and Flight Mechanics*.
* Hamilton Standard, *Generalized Method of Propeller Performance Estimation*
  (Activity Factor, integrated design `C_l`).
* Abbott & von Doenhoff, *Theory of Wing Sections* (profile NACA).
* Carlton J., *Marine Propellers and Propulsion* (kawitacja, śmigła wodne).
* Manwell, McGowan & Rogers, *Wind Energy Explained* (TSR, liczba łopat).
* Tyler J. M. & Sofrin T. G., *Axial Flow Compressor Noise Studies*, SAE 1962
  (mody interakcji wirnik–stojan, dobór liczby kierownic).

> Wszystkie wartości progowe w kodzie (`selector.APPLICATIONS`) to wielkości
> orientacyjne, łatwe do dostosowania pod konkretną rodzinę konstrukcji.
