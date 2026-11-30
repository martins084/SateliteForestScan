# RM 8c — ciršu pazīmju nozīme: vai 2026./2027. gada kartei vajag svaigus ciršu datus (2026-11-30)

Iepriekš reģistrēts PLANS 2.29 (commit `9f1cfff`), commits veikts **pirms** jebkura 8c aprēķina. Šeit ziņots viss, kas
tur uzskaitīts; nekas nav pievienots vai mainīts pēc rezultātiem. Viss laptopā, 0 lejupielāžu
(`mezasargs-risk cut-importance configs/rm_8c_cirtes.yaml`, 2,4 h: pazīmju pārrēķins 62 min, modeļi un bootstrap
~80 min). Skaitļi no `output/rm8c_cirtes/tables` (nav git). Formāts: vērtība [95 % TI], klasteru bootstrap pa 20 km
blokiem, 999 atkārtojumi; **trekns** = TI neietver 0. Marķējums: [P] — pārbaudīts; [N] — mana interpretācija.

## 0. Kopsavilkums

1. **Lēmuma slieksnis (PLANS 2.29) NAV sasniegts.** Variantā (c) (bez EFDA t−1 un t−2, „2027. gada karte“) jauno
   perēkļu trāpījumi augšējos 10 % ir:
   - 2023: **−1,45 [−2,25…−0,76] pp** — zudums ir reāls (TI neietver 0), bet mazāks par 2 pp;
   - 2024: −0,49 [−1,19…+0,19] pp.

   Slieksnis prasa < −2 pp **un** TI bez 0 vismaz vienā gadā; tas neizpildās nevienā. Tātad **2027. gada karti var
   veidot bez svaigiem ciršu datiem.**
2. **Robežgadījums** [N]. 2023. gada TI apakšējā robeža (−2,25 pp) ir zem sliekšņa, tātad zudumu, kas lielāks par
   2 pp, izslēgt nevar. Lēmums ir pēc iepriekš noteiktā likuma, ne „droši nav ietekmes“.
3. **2026. gada karte (b), bez EFDA t−1:**
   - 2023: −1,18 [−1,85…−0,63] pp;
   - 2024: −0,10 [−0,71…+0,49] pp.
4. **Visas ciršu pazīmes kopā (d)** ir vērtas ~2 pp augšējos 10 %:
   - 2023: −2,38 [−3,22…−1,65] pp;
   - 2024: −1,99 [−2,87…−1,07] pp.

   Lielāko daļu vērtības tātad dod ciršu vēsture (`cut_dist_t110`, 10 gadi), nevis pēdējie 1–2 gadi.
5. **Pārbaudes** [P]:
   - pārrēķinātās pazīmes (a) precīzi sakrīt ar 7b izlasi visās 5,83 milj. rindās;
   - (a) metrikas precīzi atkārto 7b B_chm_mono (2023 un 2024);
   - `years_since_dist` (b) un (c) nemainās (izlasē visām rindām ≥ 6 gadi).
6. **Kas paliek atvērts kartei** (§4): `in_set` (bez traucējuma pēdējos 5 gados) nav simulēts. Bez svaigiem datiem
   2025.–2026. gada cirtes kartē būtu vērtētas kā mežs. Tā ir maskas problēma, ne ranžēšanas problēma.

## 1. Dati un varianti

- 7b izlase (galvenās etiķetes, `same_t1` = 0), B_chm_mono ar 7b hiperparametriem, sēklu un monotoniem
  ierobežojumiem; CHMv2 no 2020.
- Paplašināmais logs: apmācība uz gadiem < t.

| Testa gads | Apmācības rindas | apmācības pozitīvās | Testa rindas | testa pozitīvās | no tām jaunie perēkļi | Bloki |
|---|---|---|---|---|---|---|
| 2023 | 1 651 050 | 128 395 | 2 262 215 | 205 294 | 167 507 | 205 |
| 2024 | 3 913 265 | 333 689 | 1 526 326 | 138 317 | 64 867 | 205 |

**Varianti.** Katrai rindai gadā s — gan apmācībā, gan testā — ir tas pats informācijas trūkums.
- **(a)** pilns (kā 7b).
- **(b)** EFDA gads s−1 izņemts pilnībā (visas klases).
- **(c)** EFDA gadi s−1 un s−2 izņemti.
- **(d)** bez četrām pazīmēm `cut_dist_t13`, `cut_dist_t110`, `edge_s_sw_w_t13`, `years_since_dist`. Atlikušās
  12 pazīmes: spiediens (6), HRL (2), `picea_p`, CHMv2 (3).

### 1.1 Cik mainās pazīmes (testa gadu galvenās etiķetes)

| Variants | Gads | `cut_dist_t13` mainīta | \|Δ\| > 100 m | mediāna, m (a → variants) | `cut_dist_t110` mainīta | `edge_s_sw_w_t13` = 1, % (a → variants) |
|---|---|---|---|---|---|---|
| (b) | 2023 | 34,2 % | 27,1 % | 313 → 424 | 9,8 % | 4,1 → 2,7 |
| (b) | 2024 | 38,5 % | 30,2 % | 295 → 408 | 11,5 % | 4,3 → 2,8 |
| (c) | 2023 | 69,0 % | 61,8 % | 313 → 738 | 20,4 % | 4,1 → 1,3 |
| (c) | 2024 | 66,1 % | 58,1 % | 295 → 631 | 20,5 % | 4,3 → 1,5 |

Visi gadi 2013–2024 ir `rm8c_feature_change.csv`; apmācības gados mainās līdzīgi (b: 26–38 %, c: 61–71 %).

## 2. Metrikas

![8c ciršu pazīmju nozīme](rm_figures/rm8c_cirsu_nozime.png)

### 2.1 Pāri pret pilno modeli (a) — jaunie perēkļi (galvenā kopa)

| Gads | Variants | Δ PR-AUC / poz. daļa | Δ augšējie 10 %, pp | Δ augšējie 5 %, pp |
|---|---|---|---|---|
| 2023 | (b) bez t−1 | **−0,13 [−0,19…−0,07]** | **−1,18 [−1,85…−0,63]** | **−0,93 [−1,36…−0,47]** |
| 2023 | **(c) bez t−1, t−2** | **−0,18 [−0,25…−0,12]** | **−1,45 [−2,25…−0,76]** | **−0,93 [−1,50…−0,41]** |
| 2023 | (d) bez ciršu pazīmēm | **−0,24 [−0,32…−0,18]** | **−2,38 [−3,22…−1,65]** | **−1,46 [−2,17…−0,85]** |
| 2024 | (b) bez t−1 | +0,09 [−0,04…+0,26] | −0,10 [−0,71…+0,49] | +0,03 [−0,49…+0,51] |
| 2024 | **(c) bez t−1, t−2** | +0,01 [−0,15…+0,19] | −0,49 [−1,19…+0,19] | −0,31 [−0,96…+0,30] |
| 2024 | (d) bez ciršu pazīmēm | −0,06 [−0,23…+0,19] | **−1,99 [−2,87…−1,07]** | **−1,07 [−1,92…−0,26]** |

### 2.2 Pāri — visas šūnas

| Gads | Variants | Δ PR-AUC / poz. daļa | Δ augšējie 10 %, pp |
|---|---|---|---|
| 2023 | (b) | **−0,11 [−0,17…−0,06]** | **−0,97 [−1,47…−0,53]** |
| 2023 | (c) | **−0,17 [−0,24…−0,11]** | **−1,09 [−1,70…−0,53]** |
| 2023 | (d) | **−0,20 [−0,26…−0,15]** | **−1,65 [−2,38…−1,04]** |
| 2024 | (b) | +0,06 [−0,00…+0,16] | −0,21 [−0,61…+0,16] |
| 2024 | (c) | −0,00 [−0,07…+0,06] | −0,46 [−1,01…+0,02] |
| 2024 | (d) | **−0,07 [−0,14…−0,00]** | **−0,81 [−1,47…−0,17]** |

### 2.3 Absolūtās vērtības (jaunie perēkļi)

| Gads | Variants | PR-AUC / poz. daļa | Augšējie 10 %, % | Augšējie 5 %, % |
|---|---|---|---|---|
| 2023 | (a) | 2,97 [2,71…3,23] | 32,6 [30,3…34,8] | 19,7 |
| 2023 | (b) | 2,84 | 31,4 | 18,8 |
| 2023 | (c) | 2,79 | 31,2 | 18,8 |
| 2023 | (d) | 2,72 | 30,2 | 18,3 |
| 2024 | (a) | 3,97 [3,53…4,55] | 39,1 [36,3…42,0] | 24,9 |
| 2024 | (b) | 4,05 | 39,0 | 24,9 |
| 2024 | (c) | 3,97 | 38,6 | 24,6 |
| 2024 | (d) | 3,91 | 37,1 | 23,8 |

Visas metrikas ar TI ir `rm8c_metrics.csv`.

## 3. Secinājums pēc sliekšņa

**Ciršu dati 2027. gada kartei nav vajadzīgi** (PLANS 2.29 likums: (c)−(a) < −2 pp un TI bez 0 vismaz vienā gadā —
neizpildās ne 2023, ne 2024). Tā pati mēraukla (b) variantam (2026. gada karte) arī neizpildās.

Interpretācija [N]:
- Svaigo ciršu (pēdējie 1–2 gadi) vērtība ir 0–1,5 pp augšējos 10 % un atšķiras pa gadiem: 2023 zudums ir reāls,
  2024 tā praktiski nav. Divi gadi neļauj pateikt, kurš ir tipisks.
- Ciršu pazīmju kopējā vērtība (~2 pp) nāk galvenokārt no ilgākas vēstures. To EFDA ≤ 2024 nodrošina vēl vairākus
  gadus: 2027. gadā `cut_dist_t110` aptver 2017–2026, no tiem 8 gadi ir EFDA.
- Tātad s2forest pilota palaišana **šim mērķim** nav vajadzīga.

## 4. Kas paliek atvērts (tikai iespējas, bez aprēķina)

**Maska `in_set` nav simulēta** (PLANS 2.29).
- 8c izlase un vērtētās šūnas ir no pilnā EFDA. Kartē 2026./2027. gadam šūnas, kas nocirstas 2025.–2026. gadā,
  nebūtu izslēgtas un saņemtu riska klasi kā mežs.
- Tas neietekmē ranžēšanas vērtējumu augstāk, bet ietekmē kartes lietojamību: augsta riska klase uz izcirtuma [N].
- Iespējas maskai (svaigas cirtes tikai **izslēdz** no kartes; ne pazīme, ne apmācība):
  1. **LVM cirsmu dati** esošajā LVM datu pieprasījumā. Pārklāj tieši analīzes kopu (LVM zeme), visas sugas.
     Manuprāt labākā iespēja.
  2. **MVR `P_CIRG` tikai kā maska prognozē.** Pēc tava lēmuma apmācībā to nelieto (noplūde, 2.24). Lietojot tikai
     izslēgšanai kartē, noplūdes nav, jo modelis to neredz [N]. Jāpārbauda pret EFDA 2022–2024 tāpat kā 8b.
  3. **s2forest:** jau esošie AOI rezultāti neko nemaina. Pilota bloka palaišana tikai maskai būtu pārāk dārga, jo
     8b rādīja 27 % EFDA ciršu ārpus s2forest maskas.
  4. **Atstāt bez maskas** un kartē atzīmēt, ka 2025.–2026. gada izcirtumi nav izslēgti.

## 5. Ierobežojumi

- Divi testa gadi; 2023 un 2024 atšķiras (2023 zudums reāls, 2024 nē).
- Simulēts tikai „EFDA gads trūkst“. Reālajā 2026./2027. gadā trūktu arī 2025.–2026. gada traucējumu (ne tikai ciršu),
  un `in_set` maska būtu nepilna (§4).
- Izlase un hiperparametri ir no 7b. (b)–(d) nav atsevišķi optimizēti (ar nodomu, PLANS 2.29).
- Slieksnis ir lietotāja iepriekš noteikts. Rezultāts ir tuvu tam 2023. gadā (§0.2).

## 6. Faili

- Kods:
  - `features.efda_cut_features`, `features_io.efda_cut_rows`;
  - `mezasargs-risk cut-importance` (`cli.py`), `viz.cut_importance`;
  - tests `tests/test_rm_s2cut.py::test_efda_cut_features_match_and_drop`.
- Konfigurācija: `configs/rm_8c_cirtes.yaml`.
- Izvade (nav git): `output/rm8c_cirtes/feats_8c.nc` (pārrēķinātās pazīmes, 58 MB) un tabulas `rm8c_metrics.csv`,
  `rm8c_paired.csv`, `rm8c_sizes.csv`, `rm8c_feature_change.csv`, `rm8c_info.json`.
- Attēls: `docs/rm_figures/rm8c_cirsu_nozime.png`.
