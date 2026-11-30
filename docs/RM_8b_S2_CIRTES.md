# RM 8b — s2forest cirtes kā EFDA aizstājējs 2025–2026 (2026-11-30)

Iepriekš reģistrēts PLANS 2.28 (commit `c06a18a`), commits veikts **pirms** jebkura 8b aprēķina. Lietotāja lēmums:
1. variants — tikai esošie s2forest v0.2 rezultāti AOI 3 (2022–2024). 0 lejupielāžu, nevienas jaunas s2forest
palaišanas, parametri nemainīti. Viss laptopā (`mezasargs-risk s2cut configs/rm_8b_s2cut.yaml`, 8 min). Skaitļi no
`output/rm8b_s2cut/tables` (nav git). Marķējums: [P] — pārbaudīts; [N] — mana interpretācija. Viens AOI
(5 × 5 km, 2 500 ha) un viens gads (C), tāpēc TI netiek doti un vispārināt uz Latviju nevar.

## 0. Kopsavilkums

1. **B — sakritība skujkoku maskā (a), 2022–2024 kopā, 30 m šūnas:**
   - recall 87,6 % (±1 gads: 93,7 %); 96 % no EFDA ciršu laukiem s2forest atrod vismaz daļēji;
   - precision tikai 54,8 % (±1: 60,1 %), IoU 0,51;
   - s2forest atzīmē par 46 % vairāk ciršu platības nekā EFDA (192 pret 131 ha);
   - zemā precizitāte nāk galvenokārt no poligoniem < 0,5 ha (13,5 %) un no 2022. gada (32 %);
   - s2forest šūnām, ko EFDA neapstiprina, EFDA nav **nekāda** traucējuma (ne 1., ne 2. klases) ±1 gadā (§2.5).
2. **Viss EFDA mežs AOI (b):**
   - 27,1 % no EFDA klases 3 platības ir ārpus s2forest maskas, tātad s2forest to principā neredz;
   - no tā: 16,0 % nav HRL skujkoku, 7,0 % augstas amplitūdas filtrs, 4,1 % ceļu josla;
   - recall (b) tāpēc ir 63,8 % (±1: 69,1 %).
3. **Gada nobīde** [P]:
   - s2forest gads y vislabāk sakrīt ar EFDA gadu y;
   - daļa vasaras beigu atklājumu (augusts–septembris) EFDA ir gadā y+1: 2023. gadā +12,8 pp precision, 2024. gada
     EFDA cirtēm 13,5 % recall no s2forest 2023;
   - pretējā virzienā sakritība ir 0.
4. **C — jutīgums 2024. gadam** (15 058 analīzes šūnas AOI iekšpusē ≥ 500 m no malas, 12 775 vērtētas).
   Šūnu daļa, kas maina B_chm_mono klasi starp tām, kas kādā versijā ir Latvijas augšējos 10 %:
   - **S1** (aizstāts t−1, „2026. gada situācija“): **12,2 %**, maskas variantā 10,3 %;
   - **S2** (aizstāti t−1, t−2, „2027“): **19,1 %**, maskas variantā 16,8 %;
   - gandrīz visas maiņas ir par vienu klasi un **uz augšu** (vairāk ciršu → mazāks `cut_dist_t13`). Spīrmena
     korelācija starp varbūtībām ir 0,99.
5. **D — ieteikums** [N]:
   - 2. variantu nedarīt — tas atkārtotu AOI 3 secinājumus;
   - pirms 3. varianta lēts tests bez S2: vai t−1 cirtes vispār maina prognozes kvalitāti (§5);
   - lapu koku mežam vispirms prasīt LVM cirsmu datus esošajā LVM datu pieprasījumā;
   - visa Latvija ar s2forest ir ~0,5 TB un ~600–1 500 laptopa stundu gadā — laptopam nereāli.

## 1. Dati un šūnas

- s2forest v0.2 (5b): `cut` poligoni no `suspects.gpkg`, visi statusi:
  - 2022: 47 (32,8 ha), 2023: 81 (76,6 ha), 2024: 79 (85,1 ha);
  - 2025: 43 (50,3 ha) tikai ±1 recall pārbaudei.
- Lielākā daļa ir sezonas sākumā (`onset_before_season`, maijs), t. i., ziemas cirtes [P].
- Analizētā maska: `forest_mask.tif` kods 1, 36–42 % AOI platības.
- EFDA v3.0 klase 3 pa gadiem; AOI ir 27 799 šūnas, no tām 26 258 ir EFDA mežs (94 %).
- Centra likums: 3 no 207 poligoniem nedod nevienu 30 m šūnu (visi < 0,5 ha).

![s2forest pret EFDA, AOI 3](rm_figures/rm8b_cirtes_aoi3.png)

## 2. B — sakritība ar EFDA klasi 3

### 2.1 Pa gadiem

Šūnas un daļas; nobīde 0, ja nav norādīts citādi. Ailēs „±1“ trūkst EFDA 2025 (v3.0 beidzas 2024) un s2forest 2021
(—).

| Kopa | Gads | s2forest šūnas | EFDA 3 šūnas | Abas | Precision | Recall | IoU | Prec. pret EFDA y−1 / y+1 | Recall no s2 y−1 / y+1 | Precision ±1 | Recall ±1 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| (a) maska | 2022 | 358 | 139 | 116 | 0,32 | 0,83 | 0,30 | 0 / 0,01 | — / 0 | 0,34 | 0,83 |
| (a) maska | 2023 | 852 | 505 | 489 | 0,57 | 0,97 | 0,56 | 0 / 0,13 | 0,01 / 0 | 0,70 | 0,97 |
| (a) maska | 2024 | 946 | 706 | 577 | 0,61 | 0,82 | 0,54 | 0 / — | 0,13 / 0 | 0,61 | 0,93 |
| (b) viss mežs | 2022 | 358 | 193 | 116 | 0,32 | 0,60 | 0,27 | 0 / 0,01 | — / 0 | 0,34 | 0,60 |
| (b) viss mežs | 2023 | 852 | 743 | 489 | 0,57 | 0,66 | 0,44 | 0 / 0,13 | 0,01 / 0 | 0,70 | 0,66 |
| (b) viss mežs | 2024 | 946 | 917 | 577 | 0,61 | 0,63 | 0,45 | 0 / — | 0,12 / 0 | 0,61 | 0,73 |

### 2.2 Kopā 2022–2024

| Kopa | Precision | Recall | IoU | Precision ±1 | Recall ±1 | IoU, visu gadu apvienojums (bez gada) |
|---|---|---|---|---|---|---|
| **(a) maska** | **0,548** | **0,876** | **0,509** | 0,601 | 0,937 | 0,566 (s2 2 133, EFDA 1 461, abas 1 299 šūnas) |
| (b) viss mežs | 0,548 | 0,638 | 0,418 | 0,601 | 0,691 | 0,483 (EFDA 1 853) |

Precision abās kopās ir vienāda, jo visas s2forest šūnas ir maskā un EFDA mežā (izņemot 1 šūnu 2022).

### 2.3 Pēc izmēra (2022–2024 kopā)

Šūnu līmenī. Precision ir pēc s2forest poligona platības, recall — pēc EFDA klases 3 lauka platības (8-savienoti
komponenti).

| Izmērs | s2 šūnas | Precision | Precision ±1 | EFDA šūnas (a) | Recall (a) | Recall ±1 (a) | EFDA šūnas (b) | Recall (b) | Recall ±1 (b) |
|---|---|---|---|---|---|---|---|---|---|
| < 0,5 ha | 245 | **0,14** | 0,24 | 45 | 0,80 | 0,84 | 64 | 0,56 | 0,59 |
| 0,5–2 ha | 874 | 0,54 | 0,58 | 522 | 0,90 | 0,93 | 744 | 0,63 | 0,66 |
| > 2 ha | 1 037 | 0,65 | 0,71 | 783 | 0,86 | 0,95 | 1 045 | 0,65 | 0,72 |

Objektu līmenī (±1, kopa a):

| Izmērs | s2forest poligoni ar ≥ 1 EFDA 3 šūnu | EFDA lauki ar ≥ 1 s2forest šūnu |
|---|---|---|
| < 0,5 ha | 29 / 105 (28 %) | 11 / 13 |
| 0,5–2 ha | 57 / 70 (81 %) | 54 / 55 |
| > 2 ha | 27 / 29 (93 %) | 29 / 30 |

### 2.4 EFDA cirtes ārpus s2forest maskas (kopa b)

| Gads | EFDA 3 šūnas AOI mežā | maskā (kods 1) | nav HRL skujkoku (0) | augsta amplitūda (5) | ceļa josla (4) | zems NDVI (2) |
|---|---|---|---|---|---|---|
| 2022 | 193 | 139 | 34 | 4 | 16 | 0 |
| 2023 | 743 | 505 | 129 | 78 | 31 | 0 |
| 2024 | 917 | 706 | 134 | 47 | 29 | 1 |
| **kopā** | 1 853 | **72,9 %** | **16,0 %** | **7,0 %** | **4,1 %** | 0,1 % |

AOI 3 ir izvēlēts LVM zemē, un tā mežs ir skujkoku bagāts. Latvijā kopumā skujkoku daļa ir mazāka (RM_5 §5: 10 km
skujkoku šūnās ir 1,48 no 3,88 milj. ha EFDA meža), tāpēc daļa ārpus maskas visticamāk ir lielāka [N].

### 2.5 Papildus (nav reģistrēts PLANS 2.28): kas ir s2forest šūnās, ko EFDA neapstiprina

| Gads | s2forest šūnas (a) | bez EFDA 3 ±1 | no tām EFDA 1./2. klase ±1 | EFDA 3 gados y−6…y−2 | bez jebkāda EFDA traucējuma |
|---|---|---|---|---|---|
| 2022 | 358 | 238 | 0 | 2 | 236 |
| 2023 | 852 | 254 | 0 | 5 | 249 |
| 2024 | 946 | 369 | 0 | 19 | 350 |

Poligonu līmenī (ar EFDA 3 tajā pašā ±1 logā) [P]:
- 2022. gada 12 poligoniem ar statusu `recovered` nav nevienas sakritības;
- 2022. gadā sezonas sākuma poligoniem sakritība ir tikai 27 %, 2023–2024 — 73–78 %.

Interpretācija [N]:
- tās nav dabiski traucējumi, ko EFDA klasificētu citādi;
- tās ir vai nu s2forest viltus cirtes (krājas kopšana, malas, lineāri objekti — attēlā daudzas zilās ir šauras
  joslas), vai cirtes, ko EFDA neatrod (kopšanas cirtes, izlases cirtes);
- bez trešā avota to izšķirt nevar.

## 3. C — jutīgums 2024. gadam

**Šūnas:**
- AOI iekšpuse (centrs ≥ 500 m no malas, 4 × 4 km): 15 058 analīzes šūnas (EFDA mežs ∩ LVM zeme), ≥ 2 000 → C darīts;
- vērtētas (`in_set` = 1, nav 620 tajā pašā šūnā t−1): 12 775.

**Pārbaudes un sliekšņi** [P]:
- pārrēķinātās EFDA pazīmes precīzi sakrīt ar 6b tabulu (`year_rows`) un ar 7b izlases rindām pilota blokā
  (46 277 rindas 2024);
- Latvijas 2024. gada sliekšņi B_chm_mono (svērtā kvantile 7b izlasē): augšējais 1 % p ≥ 0,0732, 5 % p ≥ 0,0321,
  10 % p ≥ 0,0214;
- AOI iekšpusē ar EFDA pazīmēm 41 % vērtēto šūnu ir Latvijas augšējos 10 % (551 / 2 610 / 2 097 / 7 517 šūnas
  klasēs 1–4) — AOI 3 ir augsta riska apgabals.

### 3.1 Pazīmju izmaiņas

| Scenārijs | Veids | `cut_dist_t13`: mainītas | mediāna \|Δ\| mainītajās, m | \|Δ\| > 100 m | mazāks / lielāks | mediāna EFDA → s2, m | `cut_dist_t110`: mainītas | \|Δ\| > 100 m | `edge_s_sw_w_t13` 0→1 / 1→0 |
|---|---|---|---|---|---|---|---|---|---|
| S1 | reālais | 58,5 % | 30 | 12,7 % | 45,6 % / 13,0 % | 192 → 162 | 23,6 % | 1,5 % | 295 / 210 |
| S1 | maska | 45,7 % | 30 | 12,3 % | 45,6 % / 0,15 % | 192 → 153 | 17,9 % | 1,4 % | 279 / 77 |
| S2 | reālais | 72,4 % | 42 | 24,4 % | 56,7 % / 15,7 % | 192 → 150 | 31,5 % | 3,3 % | 504 / 258 |
| S2 | maska | 56,9 % | 66 | 23,0 % | 56,7 % / 0,1 % | 192 → 134 | 23,9 % | 3,0 % | 487 / 102 |

- Reālajā variantā attālumi daļai šūnu **palielinās** (13–16 %): ārpus maskas EFDA cirtes pazūd.
- Lielākajai daļai attālumi **samazinās** (46–57 %): s2forest atzīmē vairāk ciršu.
- `edge_s_sw_w_t13` 7b modelī nozīmīgums ir ≈ 0 (RM_7b §6), tāpēc tā maiņa prognozi praktiski neietekmē.
- `cut_dist_t110` ir jauno perēkļu svarīgākā pazīme (10,4 %), bet tā mainās mazāk, jo aizstāti tikai 1–2 no 10
  gadiem.

### 3.2 B_chm_mono varbūtība un klases

| Scenārijs | Veids | Spīrmena ρ (p) | p mainīts | Klase mainīta (visas) | **Augšējie 10 % kādā versijā: klase mainīta** | Augšējie 10 %: EFDA → s2 | ieiet / iziet |
|---|---|---|---|---|---|---|---|
| S1 | reālais | 0,993 | 49,7 % | 5,2 % | **663 / 5 441 = 12,2 %** | 5 258 → 5 357 | 183 / 84 |
| S1 | maska | 0,994 | 39,7 % | 4,4 % | 558 / 5 439 = 10,3 % | 5 258 → 5 402 | 181 / 37 |
| S2 | reālais | 0,988 | 65,1 % | 8,3 % | **1 058 / 5 537 = 19,1 %** | 5 258 → 5 423 | 279 / 114 |
| S2 | maska | 0,990 | 52,3 % | 7,3 % | 932 / 5 534 = 16,8 % | 5 258 → 5 486 | 276 / 48 |

Klašu pārejas, S1 reālais (rindas EFDA, kolonnas s2forest):

| EFDA \ s2 | 1 | 2 | 3 | 4 |
|---|---|---|---|---|
| 1 | 524 | 27 | 0 | 0 |
| 2 | 111 | 2 432 | 65 | 2 |
| 3 | 1 | 192 | 1 822 | 82 |
| 4 | 0 | 9 | 174 | 7 334 |

S2 reālais: uz augšu 843 šūnas, uz leju 215, par ≥ 2 klasēm 37. Pilnas tabulas — `rm8b_C_transitions.csv`.

Interpretācija [N]:
- s2forest aizstājējs AOI 3 sistemātiski **paaugstina** risku, jo atzīmē vairāk ciršu (S1: 487 šūnas uz augšu,
  176 uz leju; par ≥ 2 klasēm tikai 12);
- maskas variants dod tikai nedaudz mazāk maiņu nekā reālais. Tātad lielākā daļa maiņu nāk no s2forest un EFDA
  nesakritības maskā (papildu s2forest cirtes), nevis no tā, ka trūkst lapu koku ciršu. Tas attiecas uz šo skujkoku
  bagāto AOI; citur var būt otrādi.

**Ko C neparāda:**
- vai prognoze kļūst labāka vai sliktāka — AOI 3 2024. gada pozitīvo ir par maz vērtēšanai, un tas nebija reģistrēts;
- `years_since_dist` un `in_set` palika no EFDA. Īstā 2026. gada lietojumā arī tie nāktu no aizstājēja (PLANS 2.28).

## 4. Atbilde: vai s2forest der kā EFDA aizstājējs 2025–2026 [N]

**Skujkoku mežā — daļēji.**
- Labi: atrod gandrīz visas EFDA cirtes (recall 88–94 %, 96 % lauku), gads sakrīt.
- Slikti: precizitāte 55–60 %. Papildu „cirtes“ nav nekas, ko EFDA redz kā traucējumu, un tās ir pārsvarā mazas
  (< 0,5 ha).
- Pazīmei „attālums līdz cirtei“ recall ir svarīgāks par precizitāti, bet AOI 3 papildu poligoni tomēr paaugstina
  risku 12 % (S1) līdz 19 % (S2) augšējo 10 % šūnu.
- PLANS 2.28 nebija noteikts slieksnis, kas ir „pietiekami“, tāpēc šis ir vērtējums, nevis tests.

**Lapu koku un jauktajā mežā — nē.** v0.2 maska tos neanalizē (AOI 3: 16 % no EFDA ciršu platības nav HRL
skujkoki, vēl 11 % izfiltrē ceļu / amplitūdas filtri).

## 5. D — ieteikumi (tikai novērtējums, nekas nav aprēķināts)

### 5.1 Vai 2. vai 3. variants ir vērts

- **2. variants (10 × 10 km ap AOI 3, ~1 GB, ~1–2,5 h): neiesaku.**
  - Galvenās problēmas ir strukturālas: mazie poligoni, maskas pārklājums, papildu cirtes. Tās lielāks apgabals
    nemainītu.
  - C būtu ar mazāku robežas efektu, bet joprojām bez prognozes kvalitātes vērtējuma.
- **Pirms 3. varianta — lēts tests bez S2 [N].** Visai Latvijai 2024. gadam pārrēķināt cirtes pazīmes ar tukšu t−1
  gadu (EFDA 2023 izņemts) un salīdzināt B_chm_mono metrikas uz 2024. gada LVM etiķetēm (7b testa izlase).
  - Laptopā, 0 lejupielāžu; ~20–40 min pazīmēm (8a pazīmes visai Latvijai: 18 min) + vērtēšana.
  - Ja t−1 cirtes prognozi būtiski nemaina, 2026. gadam s2forest nav vajadzīgs; pietiek ar EFDA ≤ 2024 un tukšu 2025.
  - Vajag jaunu PLANS punktu.
- **3. variants tikai tad, ja tukšais t−1 būtiski pasliktina prognozi:**
  - pilota bloks, **tikai monitoringa gads 2023** (S1, „2026. gada situācija“), viena palaišana: ~3–3,5 GB, ~4–9 h
    (viena nakts);
  - pēc tam tas pats prognozes tests pilota blokā ar trīs versijām: EFDA, s2forest 2023, tukšs 2023;
  - abi sliekšņi (1 GB, 3 h) pārsniegti, tātad vajag tavu atļauju.

### 5.2 Visa Latvija ar s2forest (lineāri pēc AOI 3: ~64 600 km² ≈ 2 600 × AOI 3) [N]

| | Dati (S2 kešs) | Laiks laptopā |
|---|---|---|
| Pirmais monitoringa gads (4 sezonas) | ~0,5 TB (AOI 3: ~50 MB sezonā) | ~1 300–1 500 h (30–34 min uz AOI, ar lejupielādi) |
| Katrs nākamais gads (+1 sezona) | ~0,13 TB | ~600 h (~14 min uz AOI) |

- Laptopam tas nav reāli (25–60 diennaktis nepārtraukti gadā).
- Vajadzētu serveri vai mākoni — par to lemj lietotājs; serveris šobrīd nav atļauts jauniem aprēķiniem.
- Ja aprēķinu ierobežotu tikai ar LVM zemi (analīzes kopa), apjoms būtu mazāks, cik — nav novērtēts.

### 5.3 Lapu koku un jauktā meža cirtes 2025–2026 (iespējas, bez aprēķina) [N]

1. **LVM cirsmu dati** esošajā LVM datu pieprasījumā (ko tu jau kārto).
   - Analīzes kopa ir tikai LVM zeme, tātad LVM pašu cirsmu reģistrs pārklātu tieši vērtētās šūnas, visas sugas,
     ar precīzu gadu.
   - Pirms lietošanas jāsalīdzina ar EFDA 2022–2024 tāpat kā §2.
   - Manuprāt labākā iespēja.
2. **MVR `P_CIRG` / `P_CIRP`** (pēdējās cirtes gads un veids; lauki pārbaudīti RM_5 [P]), 2026-10 kopija.
   - Visas sugas, bet tikai pēdējā cirte nogabalā, platība = nogabals, ne cirsma.
   - PLANS 2.24 paredz MVR tikai kā masku. Lietot to kā ciršu avotu prognozes pazīmēm ir jauns lēmums (apmācībā
     paliktu EFDA). Jāpārbauda pret EFDA 2022–2024.
3. **Atstāt bez datiem** 2025–2026 ārpus skujkoku maskas (vai visur, ja tukšais t−1 tests rāda nelielu ietekmi).
   Kartē atzīmēt kā zināmu robu.
4. **Hibrīds:** s2forest maskā + 1. vai 2. iespēja ārpus maskas (tas atbilst C „maskas“ variantam).
5. **s2forest ar visu mežu** (`forest_mask classes` [1, 2]) — tā vairs nav iesaldētā v0.2. Vajag jaunu opciju un
   jaunu validāciju (lapu koku fenoloģija, amplitūdas filtrs), tāpēc neiesaku 2026. gadam.
6. **Gaidīt nākamo EFDA versiju** — iznākšanas laiks nav zināms [N].

## 6. Ierobežojumi

- Viens 5 × 5 km AOI LVM zemē ar daudz skujkokiem un daudz 620 bojājumu. Rezultāti nav reprezentatīvi Latvijai.
- EFDA nav „patiesība“: nesakritības var būt arī EFDA kļūdas (§2.5).
- Centra likums 30 m režģī samazina šauru un mazu poligonu precizitāti (3 poligoni bez šūnām).
- C sliekšņi ir novērtēti no 7b izlases (svērta kvantile), ne no visām Latvijas šūnām.
- C mēra tikai klašu stabilitāti, ne prognozes kvalitāti.

## 7. Faili

- Kods: `src/mezasargs_risk/s2cut.py`, `mezasargs-risk s2cut` (`cli.py`), `viz.s2cut_maps`; testi
  `tests/test_rm_s2cut.py` (4).
- Konfigurācija: `configs/rm_8b_s2cut.yaml`.
- Tabulas (nav git): `output/rm8b_s2cut/tables/` — `rm8b_B_overlap.csv`, `rm8b_B_pooled.csv`, `rm8b_B_size.csv`,
  `rm8b_B_objects.csv`, `rm8b_B_outside_mask.csv`, `rm8b_B_unmatched_extra.csv`, `rm8b_C_features.csv`,
  `rm8b_C_classes.csv`, `rm8b_C_transitions.csv`, `rm8b_info.json`.
- Attēls: `docs/rm_figures/rm8b_cirtes_aoi3.png`.
