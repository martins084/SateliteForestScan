# RM 8a — 2025. gada riska kartes prototips (2026-11-14)

Iepriekš reģistrēts PLANS 2.27 (commit `8f51ff4`), commits veikts **pirms** jebkura 8a aprēķina. Šeit ziņots viss,
kas tur uzskaitīts; nekas nav pievienots vai mainīts pēc 2025. gada rezultātiem. Viens labojums pirms palaišanas:
procentiļu vienādajām vērtībām lieto zemāko rangu (§3; tests atrada, ka augstākais rangs uzpūstu augšējo klasi).

Visi aprēķini laptopā. Skaitļi no `output/rm8a_karte/tables` (nav git). Formāts: vērtība [95 % TI], klasteru bootstrap
pa 20 km blokiem, 999 atkārtojumi; **trekns** = TI neietver 0. Marķējums: [P] — pārbaudīts; [N] — mana interpretācija.

## 0. Kopsavilkums

1. **A — LVM dati.** Pašreizējā versija ir pieejama **tikai kā kartes attēls** LVM GEO WMS servisā (slānis
   `damage`), un tajā ir reģistrācijas pēc 2025-04-27, arī 2026. gadā. Faila nav (404), WFS nav, atribūtu
   vaicājumi bloķēti, tāpēc poligonu skaitu pa gadiem dabūt nevar un nekas nav lejupielādēts. Lauki un kodi sakrīt
   ar Wayback kopiju (§1).
2. **2025. gada vērtējums** (nepilns gads — LVM 620 reģistrācijas līdz 2025-04-27):
   - **visās šūnās** B_chm_mono ir labāks par LR visās metrikās: PR-AUC / pozitīvo daļa +1,69, augšējie 10 % +6,9 pp;
   - **jaunajos perēkļos** (galvenā kopa) aina ir jaukta: B_chm_mono trāpa vairāk augšējos 10 % platības
     (54,9 % pret 48,2 %, +6,6 pp, TI neietver 0), bet tā PR-AUC / pozitīvo daļa ir **būtiski zemāka** nekā LR
     (7,46 pret 11,94; −4,49 [−7,93…−2,10]). Augšējos 5 % tie statistiski neatšķiras (+0,6 [−3,4…4,5] pp).
   - Tas atšķiras no 7c gada 2024 (tur B_chm − LR jaunajos perēkļos +1,06 PR-AUC). Iemesls nav zināms; viens
     kandidāts ir tas, ka 2025. gada janvāra–aprīļa reģistrācijas nav tipisks gads (§2.3) [N].
3. **Karte 2025:** 15,7 milj. vērtētu šūnu (1,41 milj. ha); augšējie 10 % = 141 000 ha. Augšējās 10 % platības
   ietver 55 % no 2025. gada vērtētajām pozitīvajām šūnām. Augšējā 1 % klasē nonāk tikai 30 no 20 479 vērtētajām
   jauno perēkļu pozitīvajām šūnām — šī klase ir gandrīz tikai pie esošajiem perēkļiem (§3).
4. **37,5 %** no visām 2025. gada pozitīvajām šūnām ir šūnās, kur jau 2024. gadā bija 620 poligons. Galvenais
   modelis tās nevērtē (atkārtotās reģistrācijas noteikums), kartē tās ir atsevišķa klase.
5. **MVR nogabali:** no 3,06 milj. MVR nogabaliem maskā (mežaudze, egle ≥ 4/10, vecums ≥ 40) ir 303 876; uz LVM analīzes šūnām 134 978 nogabali, 195 955 ha. GeoPackage ar vidējo risku (§4).
6. **2027. gada kartei** galvenie trūkumi ir dati, ne kods: pilni LVM 620 dati 2025–2026 un EFDA cirtes 2025–2026
   (§5).

## 1. A — LVM bojājumu dati

**Īsā atbilde [P]:** jā, ir, bet **tikai kā kartes attēls**. LVM GEO GeoServer WMS slānī `damage` ir reģistrācijas
pēc 2025-04-27, arī 2026. gadā. Lejupielādējama faila nav, un atribūtus (gads, apakštips, poligoni) no servisa
nolasīt nevar. Neko nelejupielādēju; Wayback kopija nav mainīta.

**Kas pārbaudīts:**

| Vieta | Rezultāts |
|---|---|
| data.gov.lv „AS „Latvijas valsts meži” mežkopības ģeotelpiskie dati“ | metadati atjaunināti 2024-11-14; resursa saite tā pati: `lvmgeo.lvm.lv/PublicData/SHP/LVM_BOJAJUMI.zip`. Licence CC0 1.0 [P] |
| `lvmgeo.lvm.lv/PublicData/SHP/LVM_BOJAJUMI.zip`, `/PublicData/` | HTTP 404 (kā 5a, 2026-10-23) |
| Internet Archive | CDX: tikai viena `LVM_BOJAJUMI.zip` kopija, 2025-05-03 (tā pati, ko lietojam). Plašāks CDX vaicājums šodien neizdevās — „Temporarily Offline“ |
| `www.lvmgeo.lv/dati` → „Brīvpieejas WMS/WFS servisi“ | **jauns kopš 5a**: WMS, WMTS un vektordatu WMS (`geoserver.lvmgeo.lv/wmsvector…`). Lapā: „ikvienam interesentam piedāvā izmantot brīvpieejas WMS un WFS servisus“ |
| Vektoru WMS, slānis `damage` „Bojājumu teritorijas (LVM)“ | GetCapabilities: EPSG:3059, `queryable` = 1, rāda tikai līdz mērogam 1:100 100; `Fees` / `AccessConstraints` = NONE. Licence nav nosaukta [N: CC0 attiecas uz data.gov.lv failu, ne uz šo servisu] |
| WFS tajā pašā adresē | HTTP 400 „Invalid value for parameter: service“ |
| GetFeatureInfo (atribūti punktā) | HTTP 400 „Invalid value for parameter: REQUEST“ — vārteja to bloķē. Neapgāju |
| GetLegendGraphic | krāsas pēc `damagesubtype` ar tiem pašiem kodiem kā Wayback `DAMAGESUBT` (100, 200, …, 620, …, 3001…) |
| GetMap ar `CQL_FILTER` | darbojas ar `damagesubtype` un `disturbanceyear`; `distrbyear` → kļūda |

**Lauki [P / N]:** servisa `damagesubtype` un `disturbanceyear` atbilst Wayback `DAMAGESUBT` un `DISTRBYEAR`
(shapefile lauku nosaukumi ir saīsināti līdz 10 zīmēm). Kodi leģendā sakrīt. Citus laukus no servisa redzēt nevar.

**Vai ir reģistrācijas pēc 2025-05? [P]** Viens 10 km logs (LKS-92 530–540 km × 280–290 km), 620 slānis pa gadiem,
renderēts 10 m pikseļos, salīdzināts ar Wayback poligoniem tajā pašā režģī:

| Gads | Dzīvais WMS, px | Wayback, px | Abos | Wayback poligoni logā |
|---|---|---|---|---|
| 2023 | 6 935 | 4 914 | 3 018 | 52 |
| 2024 | 9 190 | 10 083 | 4 443 | 49 |
| 2025 | 12 264 | 5 456 | 3 363 | 42 |
| 2026 | 9 237 | 188 | 111 | 1 |
| ≥ 2027 | 222 | – | – | – |

- 2026. gada slānis dzīvajā servisā ir ~50 reizes lielāks nekā Wayback kopijā; 2025. gada — ~2 reizes. Tātad
  pēc 2025-04-27 ir pievienotas reģistrācijas.
- Pikseļi nav platība: pat 2023. gadā, kur datiem jābūt vienādiem, sakrīt tikai daļa pikseļu, jo serviss zīmē
  ar savu stilu (kontūras / švīkas). Salīdzinājums ir tikai kvalitatīvs [N].
- **620 poligonu skaitu pa gadiem 2024–2026 no servisa dabūt nevar.** Wayback kopijā (līdz 2025-04-27): 2024 —
  11 113, 2025 — 5 248, 2026 — 39 (2026. gads reģistrēts pirms 2025-04-27 — visticamāk ievades kļūdas [N]).

**Lejupielāde:** nav veikta, jo faila nav. Iespējas (lēmums tavs):
1. lūgt LVM GEO (`lvmgeo@lvm.lv`) `LVM_BOJAJUMI` failu vai WFS piekļuvi — vienīgais veids iegūt poligonus ar
   atribūtiem;
2. „nolasīt“ WMS attēlus: GetMap ar filtru `damagesubtype = '620' AND disturbanceyear = Y` pa ~10 km logiem
   (Latvijai ~1 200 attēlu gadā) un vektorizēt. Rezultāts būtu aptuvens (stils, 10 m pikseļi), bez poligonu
   robežām un reģistrācijas datuma. Tā būtu servisa masveida lietošana, nevis datu lejupielāde; bez tavas atļaujas
   to nedaru.

## 2. 2025. gada prognoze un vērtējums

### 2.1 Dati un modelis

- **Apmācība:** 7b izlase, gadi 2013–2024, galvenās etiķetes (šūnas ar 620 poligonu tajā pašā šūnā t−1 ārā):
  5 439 591 rinda, 472 006 pozitīvās. B_chm_mono — 16 pazīmes (spiediens 6, audze 7, CHMv2 3), HGB parametri un
  monotonie ierobežojumi kā 7b; LR kā 7b. Apmācība 77 s. [P]
- **2025. gada pazīmes** visām 17 101 809 analīzes šūnām (205 bloki), ar to pašu kodu kā 6b
  (`mezasargs-risk features-year configs/rm_8a_karte.yaml`, 18 min laptopā). [P]
  - Noplūdes sargs: `max_offset` = −1 visos blokos (nevienā pazīmē nav 2025. gada ievaddatu).
  - Reproducējamība: tas pats kods gadam 2024 vienā blokā (37 119 šūnas) dod 6b servera tabulu ar precizitāti
    1e−4 visās modeļa kolonnās.
  - CHMv2 pievienots kā 7b; attēli ≤ 2019 < 2025, noteikums izpildīts visām šūnām (7c).
- **2025. gada etiķetes:** LVM 620 ar `DISTRBYEAR` = 2025 Wayback kopijā (līdz 2025-04-27): 91 899 pozitīvas
  šūnas, no tām 87 094 analīzes kopā (`in_set`). [P]

### 2.2 Metrikas (`mezasargs-risk forecast`)

Testa izlase 2025 pēc 7b likuma: 586 470 rindas, 52 599 pozitīvās, no tām 20 479 jaunajos perēkļos. [P]

| Kopa | Modelis | Pozitīvo daļa, % | PR-AUC / poz. daļa | Augšējie 5 %, % | Augšējie 10 %, % | Lift 10 % |
|---|---|---|---|---|---|---|
| **jaunie perēkļi** | LR | 0,18 | 11,94 [9,05…16,03] | 39,2 [34,1…44,2] | 48,2 [42,8…53,9] | 4,83 |
| **jaunie perēkļi** | B_chm_mono | 0,18 | 7,46 [6,23…8,81] | 39,8 [35,5…43,9] | 54,9 [49,8…59,6] | 5,49 |
| visas šūnas | LR | 0,34 | 4,97 [4,32…5,70] | 32,3 [28,9…35,9] | 48,2 [44,2…52,2] | 4,82 |
| visas šūnas | B_chm_mono | 0,34 | 6,66 [5,80…7,66] | 37,1 [34,0…40,2] | 55,1 [51,7…58,3] | 5,51 |

**B_chm_mono − LR** (tie paši bootstrap atkārtojumi):

| Kopa | PR-AUC / poz. daļa | Augšējie 5 %, pp | Augšējie 10 %, pp |
|---|---|---|---|
| **jaunie perēkļi** | **−4,49 [−7,93…−2,10]** | +0,6 [−3,4…4,5] | **+6,6 [3,0…9,8]** |
| visas šūnas | **+1,69 [1,27…2,23]** | **+4,8 [2,8…6,5]** | **+6,9 [4,6…9,1]** |

### 2.3 Interpretācija [N]

- **Nepilns gads.** Etiķetes ir tikai janvāra–aprīļa reģistrācijas. Mizgraužu bojājumus ziemā un pavasarī reģistrē
  pēc iepriekšējās sezonas, tātad tie lielākoties ir 2024. gada vasaras uzbrukumi, kas reģistrēti 2025. gadā. Pilnais
  2025. gads var izskatīties citādi.
- **Jaunie perēkļi: kāpēc LR PR-AUC ir augstāks** (aprakstoši, nav reģistrēts). Jauno perēkļu šūnu augšējais 1 % pēc
  LR satur 21,8 % no jauno perēkļu pozitīvajām, pēc B_chm_mono — 14,3 %. Vidējais attālums līdz 2024. gada
  perēkļiem šiem augšējiem 1 % abiem ir ~700 m, tātad atšķirību nerada vienkārši tuvums. LR ranžē pēc diviem
  attālumiem (t−1 un t−2..t−3); iespējams, ka 2025. gada agrās reģistrācijas vairāk saistītas ar vecākiem
  perēkļiem, bet tas nav pārbaudīts.
- **Ko tas nozīmē kartei:** platības izvēlei (augšējie 10 %) B_chm_mono joprojām ir labāks par LR gan visās šūnās,
  gan jaunajos perēkļos. Visstingrākajai prioritizācijai jaunajos perēkļos (augšējie 1–5 %) priekšrocības nav.

## 3. Karte 2025

`mezasargs-risk forecast` (GeoTIFF, šūnu tabula) un `forecast-figures` (PNG). Faili `output/rm8a_karte/map`
un `figures`, nav git.

- **GeoTIFF** `risks_2025_B_chm_mono.tif`: EPSG:3035, EFDA 30 m režģis, 14 754 × 8 860 px, 43 MB (deflate).
  1. kanāls — klase; 2. kanāls — procentile × 100 (65535 = nav vērtēta). Sliekšņi ierakstīti faila tagos.
- **Procentile** = vērtētās šūnas rangs pēc B_chm_mono varbūtības starp visām 15 665 557 vērtētajām šūnām
  (vienādām vērtībām zemākais rangs). Visas šūnas ir 30 m, tātad procentile ir platības daļa.
- Varbūtības sliekšņi: top1: p ≥ 0,1264, top5: p ≥ 0,0486, top10: p ≥ 0,0313. Tās ir modeļa varbūtības uz izlases svariem (negatīvie ar svaru N / n), tātad
  kalibrētas uz 7b izlasi, nevis tieši „bojājuma iespēja“ [N].

| Klase | Šūnas | ha | 2025 pozitīvās šūnas | % no visām 2025 pozitīvajām | no tām jaunie perēkļi |
|---|---|---|---|---|---|
| 1 — augšējie 1 % | 156 657 | 14 099 | 6 315 | 6,9 | 30 |
| 2 — 1–5 % | 626 622 | 56 396 | 13 303 | 14,5 | 2 534 |
| 3 — 5–10 % | 783 278 | 70 495 | 9 416 | 10,2 | 3 613 |
| 4 — pārējās vērtētās | 14 099 000 | 1 268 910 | 23 565 | 25,6 | 14 302 |
| 5 — 620 poligons šajā šūnā 2024 (nevērtē) | 236 394 | 21 275 | 34 495 | 37,5 | 0 |
| 6 — EFDA traucējums 2020–2024 (nevērtē) | 1 199 858 | 107 987 | 4 805 | 5,2 | 1 275 |
| **kopā** | 17 101 809 | 1 539 163 | 91 899 | 100 | 21 754 |

- **Augšējie 10 % (klases 1–3, 141 000 ha)** ietver 29 034 no 52 599 vērtētajām 2025. gada pozitīvajām šūnām
  (55 %). [P]
- **Augšējais 1 % (14 100 ha)** ietver 6 315 pozitīvās, bet tikai **30** jauno perēkļu pozitīvās — tā ir zona tieši
  ap esošajiem perēkļiem (≤ 500 m). Jaunie perēkļi parādās klasēs 2–4. [P]
- **Klase 5** (620 poligons šajā šūnā 2024) aizņem 1,4 % platības, bet tajā ir 37,5 % no visām 2025. gada
  pozitīvajām šūnām. Kartē tā jārāda kā „esošs perēklis“, nevis kā zems risks. [P]

![Latvija, riska klases 2025](rm_figures/rm8a_karte_2025.png)

Pārskata kartē katrs 90 m pikselis rāda augstāko klasi no 3 × 3 šūnām, tāpēc augšējās klases izskatās nedaudz
plašākas nekā GeoTIFF.

**Tuvplāns.** Bloks izvēlēts pēc iepriekš noteikta likuma — visvairāk 2025. gada pozitīvo jauno perēkļu šūnu: bloks 95,
LKS-92 730–750 km × 275–295 km (Vidzeme), 666 šādas šūnas, 65 LVM 620 poligoni ar gadu 2025.

![Tuvplāns ar 2025. gada reģistrācijām](rm_figures/rm8a_tuvplans_2025.png)

Tuvplānā redzams [N]:
- lielākā 2025. gada reģistrāciju grupa (augšā pa vidu) atrodas joslā ar klasēm 2–3 un EFDA traucējumiem (pelēks); daļa poligonu krīt uz pelēkām šūnām, kuras modelis nevērtē (`in_set` = 0);
- augšējā 1 % klase (tumši sarkans) ir tikai tieši blakus 2024. gada perēkļiem (violets), kā tabulā;
- lielas platības ar zemu risku (bēšs) šajā blokā 2025. gada reģistrācijas nesaņēma.

## 4. MVR nogabali (maska)

`mezasargs-risk forecast-mvr configs/rm_8a_karte.yaml`. Pašreizējais MVR (data.gov.lv, CC0, 2026-10) — **tikai
maska**, ne pazīme (PLANS 2.24). Maskas sliekšņi ir mani [N]: mežaudze (`ZKAT` = 10), egle (`s10–s14` ∈ {3, 15})
sastāvā ≥ 4/10, valdošās sugas vecums `A10` ≥ 40 gadi. Šūna pieder nogabalam pēc centra. Arhīvi lasīti pa vienai
nodaļai ar Windows `tar.exe`; izpakotais pēc katras nodaļas izdzēsts.

| Virsmežniecība | Nodaļas | Nogabali MVR | Maskā | Maskā uz LVM zemes | ar vērtētām šūnām | Maskas platība uz LVM zemes, ha |
|---|---|---|---|---|---|---|
| austrumu | 5 | 570 975 | 48 013 | 17 907 | 17 469 | 27 077 |
| centra | 5 | 513 776 | 50 633 | 24 374 | 23 507 | 36 046 |
| dienvidu | 5 | 553 644 | 44 822 | 19 013 | 18 640 | 28 841 |
| kurzemes | 5 | 645 334 | 69 735 | 45 223 | 43 837 | 63 332 |
| vidzemes | 6 | 779 680 | 90 673 | 28 461 | 27 622 | 40 659 |
| **kopā** | 26 | 3 063 409 | 303 876 | 134 978 | 131 075 | 195 955 |

GeoPackage `output/rm8a_karte/map/nogabali_2025.gpkg` (EPSG:3059, 58 MB, nav git), slānis `nogabali`:
`kadastrs`, `kvart`, `nog`, `anog`, `nodala`, `a10`, `egle_k` (egles desmitdaļas), `n_cells` (analīzes šūnas),
`n_scored` (vērtētās), `p_mean`, `pct_mean`, `share_top10`, `n_focus_t1` (klase 5), `n_disturbed` (klase 6),
`pos_2025_cells` (aprakstoši), `klase` (pēc `pct_mean` ar tiem pašiem sliekšņiem; 0 = nav vērtētu šūnu).

![Nogabalu vidējā procentile tuvplānā](rm_figures/rm8a_nogabali_2025.png)

- Maskas atruna: MVR ir pēc 2025.–2026. gada sanitārajām cirtēm, tāpēc nogabali, kas nocirsti bojājuma dēļ,
  maskā var trūkt. Tas ietekmē tikai attēlojumu, ne §2 vērtējumu.
- Nogabala vidējā procentile izlīdzina: mazs augsta riska laukums lielā nogabalā var palikt zemā klasē. Tāpēc
  līdzās ir `share_top10`. [N]

## 5. D — kas vajadzīgs 2027. gada kartei (tikai plāns, nekas nav aprēķināts)

Prognozei gadam t = 2027 visām pazīmēm jābūt no datiem ≤ 2026.

| Pazīme / dati | Vajadzīgie gadi | Stāvoklis | Kas jādara |
|---|---|---|---|
| LVM 620 spiediens (`p620_*_t1`, `_t23`) | 2026; 2024–2025 (pilni gadi) | atvērtā kopija beidzas 2025-04-27; jaunāki dati tikai WMS attēlā (§1) | **pilns `LVM_BOJAJUMI`** (~30 MB) no LVM GEO pēc pieprasījuma; WMS attēlu vektorizācija tikai ar tavu atļauju |
| Etiķetes pārapmācībai un 2025.–2026. gada vērtējumam | 2025, 2026 (pilni) | kā augstāk | tas pats fails |
| EFDA cirtes un traucējumi (`cut_dist_t13`, `cut_dist_t110`, `edge_s_sw_w_t13`, `years_since_dist`, `in_set`) | 2017–2026 (vismaz 2025–2026) | EFDA v3.0.0 (2026-09-13) ir jaunākā un beidzas ar **2024** [P: Zenodo] | gaidīt nākamo EFDA versiju (laiks nav zināms [N]) vai aizstāt 2025–2026 ar citu avotu: MVR `P_CIRG` / `P_CIRP` (pēdējās cirtes gads un veids, 2026-10 kopija) vai savu S2 traucējumu karti. Abi jāpārbauda pret EFDA gados, kur abi ir |
| Picea p, HRL 2018, CHMv2 | statiski | ir | nekas; bet CHM attēli (≤ 2019) 2027. gadā būs 8–21 gadu veci |
| MVR maska | 2026–2027 | 2026-10 kopija ir | pēc vajadzības atjaunot (~650 MB, 5 arhīvi) |

**Apjoms un laiks (laptopā, pēc 8a mērījumiem):**
- `features-year` 2027: ~20 min; `forecast`: ~25 min (ar 999 bootstrap, ja ir etiķetes); `forecast-mvr`: ~20 min.
- Pirms tam: jauni dati (LVM fails, EFDA aizstājējs). EFDA aizstājēja kods un tā salīdzinājums ar EFDA — ~1–2
  sesijas [N].
- Modelis jāpārapmāca ar pilniem 2025.–2026. gada datiem un jāatkārto 7b stila out-of-time pārbaude gadam 2025
  (pilns gads), pirms kartei uzticas.
- **Laiks gadā:** 2026. gada reģistrācijas būs pilnas tikai pēc gada beigām. 2027. gada karte agrākais
  2027. gada janvārī–februārī, pirms mizgraužu izlidošanas (aprīlis–maijs) [N].

## 6. Ierobežojumi

- 2025. gada vērtējums ir uz nepilna gada (janvāris–aprīlis) un nav salīdzināms ar 7b pilnajiem gadiem.
- B_chm ierobežojumi no PLANS 2.27: CHM attēli 15,6 % šūnu ir no 2016. gada vai agrāk; ieguvuma pieaugums pa
  gadiem nav izskaidrots; CHM noveco.
- Varbūtības nav kalibrētas uz Latvijas izplatību (izlases svari) — kartē lieto tikai rangu.
- Tuvplāns ir viens bloks, kas izvēlēts pēc reģistrāciju skaita, tātad tipisks aktīvam reģionam, ne Latvijai.
- Pārskata kartes 90 m attēlojums nedaudz pārspīlē augšējās klases.
