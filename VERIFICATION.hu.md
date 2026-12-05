# Ellenőrzési jegyzet (verification notes)

Amit a generált kód vagy a modell helyett magam, függetlenül ellenőriztem. Minden ellenőrzés újrafuttatható:
`notebooks/walkthrough.ipynb` (offline) vagy az alábbi parancsok. English version: [VERIFICATION.md](VERIFICATION.md).

| # | Ellenőrzés | Módszer | Eredmény |
|---|---|---|---|
| V1 | SMA50, 2025-08-28 | tiszta Python-újraszámolás (pandas nélkül), `scripts/check_indicators.py`; Excel-recept lent | 169,948000 = pipeline (abs. eltérés < 1e-9) |
| V2 | RSI14 (Wilder), 2025-08-28 | ugyanígy, független ciklussal | 57,579100 = pipeline (abs. eltérés < 1e-9) |
| V3 | Cégazonosság | SEC submissions: név/CIK/ticker a konfigurációval; Yahoo `symbol` | NVIDIA CORP, CIK 0001045810, NVDA ✓ |
| V4 | Időbélyegek / point-in-time | elfogadási idő vs. filing dátum; nyári időszámítás-helyes zárás; a tesztek jövőbeli és zárás utáni bejelentéseket injektálnak | a 2025-08-27 20:22 UTC-kor elfogadott earnings 8-K aznap záráskor (20:00 UTC) láthatatlan, másnap látható ✓; a döntési pillanatban végződő ablakokra visszaadott 5500 GDELT-cikkből 301 `seendate`-je a pillanat utáni volt → eldobva ✓ |
| V5 | Kimeneti formátum | JSON-schema kényszerített dekódolás + szemantikus validátor (ticker, dátum, enum, tartomány, ID-k) | a két szöveges variáns mind a 132 lépés-kimenete (22 dátum × 3 lépés × 2) érvényes; 6 kísérlet elutasítva (nem szó szerinti idézet), egy újrapróbálás javította; 0 db R7. Az azonos kérések a cache-ből jönnek (az llm_full technikai promptja megegyezik az llm_no_text-ével) |
| V6 | Hivatkozások és idézetek | a `scripts/check_rationales.py` minden naplózott idézetet újra összevet a hivatkozott dokumentummal | llm_full 169/169, llm_masked 170/170 idézet szó szerint megtalálható ✓ |
| V7 | Számok az indoklásokban | minden indoklás minden számát megkerestem a modell tényleges bemenetében (pontosan vagy kerekítve) | 538 szám (llm_full): 531 megvan; a 7 maradékot kézzel átnéztem → mind származtatott érték vagy a modell előrejelzése, egyik sem kitalált (lásd lent) |
| V8 | Áradat | nyers vs. adjusted egyeztetés (a tényező csak osztaléknapon változik), split-folytonosság (10:1, 2024-06-10), OHLC-határok, rések | sikeres; egy valódi +31,5%-os nap (2026-11-23) megjelölve. Második szolgáltató nincs (a Stooq blokkolja a szkripteket) — korlát |
| V9 | Maszkolás (look-ahead ablation) | regex-keresés minden maszkolt promptban: név, ticker, CIK, CEO/CFO, székhely, terméknevek | a 67 maszkolt hívásból 0 tartalmazza bármelyiket ✓ (az audit a 2. futásban szivárgást talált → javítva, lásd DEVLOG §7) |
| V10 | Reprodukálhatóság | mind a 22 `llm_full` döntés újraszámolása letiltott hálózattal (cache-visszajátszás) | 22/22 azonos (notebook §7) |
| V11 | Előzetes rögzítés | `git log -- outputs/decision_dates.json`, `prompts/`, kockázati paraméterek | a dátumok és a promptok az első commit óta (még minden LLM-hívás előtt) változatlanok ✓ |
| V12 | Tesztek | `python -m pytest -q` | 64 sikeres |

## V1–V2: Excel-recept (adat: `outputs/indicator_check.csv`)
* `SMA50 = ÁTLAG(az utolsó 50 záróár)` 2025-08-28-ig.
* RSI14 (Wilder): változás = zárás − előző zárás; nyereség = MAX(változás;0), veszteség = MAX(−változás;0);
  az első átlagos nyereség/veszteség az első 14 változás ÁTLAGA; utána `átlag = (előző_átlag*13 + aktuális)/14`;
  `RSI = 100 − 100/(1 + átl_nyereség/átl_veszteség)`.

## V7: a bemenetben szó szerint nem szereplő számok kézi átnézése (llm_full)
| Dátum | Szám az indoklásban | Értékelés |
|---|---|---|
| 2025-10-24 | „kb. 1,5–3%-os elmozdulás” | a modell saját előrejelzése (értelmezés), nem tény |
| 2026-02-26 | „~14,5% negyedéves növekedés” | származtatott: 78,0 / 68,1 − 1 = 14,5% ✓ |
| 2026-05-08 | „50” | hamis találat („50-day”) |
| 2026-06-05 | „~4,4% napon belüli visszaesés” | származtatott: 205,10 / 214,53 − 1 = −4,4% ✓ |
| 2026-07-02 | „1,5–2,5% ötnapos elmozdulás” | a modell saját előrejelzése (értelmezés) |
| 2026-08-27 | „a konfidencia 0,6” | a modell saját konfidenciaértéke |
| (maszkolt) 2025-11-20 | „~14% negyedéves”, „0,6” | származtatott 65,0 / 57,0 − 1 = 14,0% ✓; saját konfidencia |

## Forrástény vs. modellinterpretáció
* **Ellenőrzött forrástények**: a kinyert tények (`claim` + szó szerinti `quote` + `evidence_id`), amelyeket a kód
  futás közben és utólag a naplóból is ellenőriz (V6); az árak és az indikátorok (V1–V2, V8).
* **Modellinterpretáció**: az irány-/nagyságrend-címkék, a technikai értelmezés, az indoklás, a konfidencia és a
  döntés. Szó szerint naplózzuk őket, de sosem kezeljük tényként.

## Fejlesztési oldali ellenőrzés
Az AI által generált kód javításai, amelyeket ezek az ellenőrzések tártak fel (időbélyeg-szivárgás a fix UTC-óra
miatt, rossz exhibit-választás, GDELT-lefedettség, maszkolási szivárgás, 8-K-szöveg duplikáció, cache-hiány,
címkézetlen baseline-sorok), a `DEVLOG.md`-ben vannak felsorolva.
