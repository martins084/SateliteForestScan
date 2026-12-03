# RM 9a — CHM ablācija: vai B_chm_mono ieguvums ir CHM vai laikmeta indikators (2026-12-03)

Iepriekš reģistrēts PLANS 2.30 (commit `911a6ce`), commits veikts **pirms** jebkura 9a aprēķina. Šeit ziņots viss, kas
tur uzskaitīts; nekas nav pievienots vai mainīts pēc rezultātiem. Viss laptopā, 0 lejupielāžu
(`mezasargs-risk chm-ablation configs/rm_9a_chm.yaml`, 2,9 h). Skaitļi no `output/rm9a_chm/tables` (nav git).
Formāts: vērtība [95 % TI], klasteru bootstrap pa 20 km blokiem, 999 atkārtojumi; **trekns** = TI neietver 0.
Marķējums: [P] — pārbaudīts; [N] — mana interpretācija.

Iemesls — ārējā review (2026-12-01). 7b B_chm_mono CHM pazīmes pirms 2020 ir NaN, un HGB var NaN izmantot kā
„gads ≥ 2020“ indikatoru. Tātad daļa ieguvuma pret B_mono varētu būt laikmeta, nevis CHM.

## 0. Kopsavilkums

1. **Lēmuma likums (PLANS 2.30) izpildās: CHM ieguvums ir īsts, B_chm_mono paliek galvenais.**
   - Jauno perēkļu trāpījumi augšējos 10 %, B_chm − B, TI apakšējā robeža > 0:
     - (ii) apmācība tikai ≥ 2020 — 2021, 2023, 2024 (3 no 4);
     - (iii) CHM arī pirms 2020 — 2021, 2023, 2024 (3 no 4).
   - 2022. gadā abos variantos ieguvums ir pozitīvs (+1,3 / +1,4 pp), bet TI skar 0.
   - Ar PR-AUC / pozitīvo daļa likums izpildās visos 4 gados abos variantos — tas pats secinājums.
2. **Laikmeta indikators viens pats (i) gandrīz neko nedod**: B+era − B jauno perēkļu trāpījumos augšējos 10 %:
   - 2021 −0,02, 2022 −0,03, 2024 +0,18 pp (TI ietver 0);
   - **izņēmums 2023: +1,68 [1,04…2,45] pp.**

   CHM virs laikmeta (B_chm − B+era) ir reāls visos 4 gados: +3,3 / +1,9 / +3,4 / +6,4 pp.
3. **7b skaitļi 2023. gadā pārspīlē CHM ieguvumu** [N]. Jauno perēkļu B_chm − B augšējos 10 %:
   - 7b: +5,08 pp;
   - (ii): +2,81 pp, (iii): +2,01 pp, CHM virs laikmeta: +3,40 pp.

   Tātad ~2–3 pp no 7b 2023. gada ieguvuma ir laikmets. Pārspīlē nevis B_chm_mono (tā absolūtā vērtība 32,6 %
   sakrīt ar (ii) 32,7 %), bet **bāze B_mono**. B_mono jauc abus laikmetus un 2023. gadā ir vājāka (27,5 %) nekā
   B+era (29,2 %) vai B apmācīts ≥ 2020 (29,9 %).

   Pārējos gados 7b un ablācijas skaitļi ir tuvi (2024: 7b +6,59, (ii) +5,95, (iii) +5,68 pp).
4. **Reproducējamība** [P]: B_mono un B_chm_mono metrikas un 7b pāra starpība ar TI sakrīt ar `rm7b_*_bchm.csv`.
   Maksimālā absolūtā starpība ir 5 × 10⁻⁷ (noapaļošana).
5. **Ko pārskatīt** [N]:
   - Pēc likuma RM_7b / 7c / 8a / 8c secinājumi paliek.
   - RM_7b §8 (un tur, kur citēts) jāpieraksta, ka 2023. gada B_chm − B_mono ieguvums ~2–3 pp ir laikmeta efekts.
   - Absolūtās B_chm_mono metrikas nav jāmaina.

## 1. Dati un modeļi

- 7b izlase (`sample_7b.nc`), galvenās etiķetes (`same_t1` = 0), svari `w`, 205 bloki.
- HGB hiperparametri, sēkla un monotonie ierobežojumi kā 7b (`MONO7B`, tikai spiediena pazīmēm; `era` bez ierobežojuma).
- CHMv2 30 m agregāti kā 7b.

| Modelis | Pazīmes | Apmācība |
|---|---|---|
| B_mono (7b) | spiediens 6 + audze 7 | gadi < t |
| B_chm_mono (7b) | B + CHM 3, CHM = NaN gadiem < 2020 | gadi < t |
| (i) B_era_mono | B + `era` (gads ≥ 2020) | gadi < t |
| (ii) B_mono_20 | B | 2020 ≤ gads < t |
| (ii) B_chm_mono_20 | B + CHM 3 | 2020 ≤ gads < t |
| (iii) B_chm_imp_mono | B + CHM 3 visiem gadiem (šūnas vērtība) | gadi < t |

| Testa gads | Apmācības rindas (pozitīvās) | no tām ≥ 2020 (pozitīvās) | Testa rindas | testa pozitīvās | no tām jaunie perēkļi |
|---|---|---|---|---|---|
| 2021 | 922 286 (64 387) | 214 034 (18 101) | 295 834 | 25 561 | 22 074 |
| 2022 | 1 218 120 (89 948) | 509 868 (43 662) | 432 930 | 38 447 | 32 588 |
| 2023 | 1 651 050 (128 395) | 942 798 (82 109) | 2 262 215 | 205 294 | 167 507 |
| 2024 | 3 913 265 (333 689) | 3 205 013 (287 403) | 1 526 326 | 138 317 | 64 867 |

**(iii) — CHM „no nākotnes“ apmācībā** (aprakstoši, PLANS 2.30) [P]:
- apmācības rindas ar CHM, kur attēla gads ≥ rindas gads: 495 644 visos testa gados (visas pirms 2020);
- daļa no apmācības rindām ar CHM: 54 % (2021), 41 % (2022), 30 % (2023), 13 % (2024);
- testa rindās 0 — attēls vienmēr agrāks par testa gadu, tātad testa metrikas ir godīgas;
- šūnas ar nezināmu attēla datumu: 0.

## 2. Pāri — jaunie perēkļi (galvenā kopa)

Trāpījumi augšējos 10 % platības, pp:

| Pāris | 2021 | 2022 | 2023 | 2024 |
|---|---|---|---|---|
| 7b: B_chm − B (CHM NaN < 2020) | **+3,29 [1,70…4,87]** | **+1,85 [0,07…3,61]** | **+5,08 [3,88…6,46]** | **+6,59 [5,36…7,73]** |
| (i) B+era − B | −0,02 [−0,81…0,85] | −0,03 [−0,91…0,83] | **+1,68 [1,04…2,45]** | +0,18 [−0,31…0,73] |
| (i) B_chm − B+era | **+3,31 [2,10…4,49]** | **+1,89 [0,41…3,35]** | **+3,40 [2,54…4,32]** | **+6,40 [5,28…7,48]** |
| **(ii) B_chm − B, apmācība ≥ 2020** | **+3,98 [2,48…5,43]** | +1,30 [−0,57…2,97] | **+2,81 [2,22…3,36]** | **+5,95 [4,72…7,04]** |
| **(iii) B_chm − B, CHM arī < 2020** | **+2,85 [1,27…4,43]** | +1,36 [−0,11…2,75] | **+2,01 [1,48…2,53]** | **+5,68 [4,63…6,73]** |

PR-AUC / pozitīvo daļa:

| Pāris | 2021 | 2022 | 2023 | 2024 |
|---|---|---|---|---|
| 7b: B_chm − B | **+0,35 [0,13…0,55]** | **+0,34 [0,19…0,47]** | **+0,61 [0,49…0,74]** | **+0,88 [0,67…1,10]** |
| (i) B+era − B | +0,07 [−0,07…0,16] | +0,04 [−0,06…0,12] | **+0,20 [0,15…0,25]** | +0,08 [−0,01…0,21] |
| (i) B_chm − B+era | **+0,29 [0,14…0,45]** | **+0,30 [0,18…0,41]** | **+0,41 [0,31…0,52]** | **+0,79 [0,57…1,02]** |
| (ii) | **+0,49 [0,28…0,72]** | **+0,19 [0,01…0,35]** | **+0,34 [0,27…0,40]** | **+0,90 [0,70…1,14]** |
| (iii) | **+0,51 [0,29…0,75]** | **+0,24 [0,10…0,35]** | **+0,30 [0,23…0,37]** | **+0,95 [0,73…1,24]** |

Augšējie 5 % (līdzās), pp:
- (ii): +2,71 / +0,58 / +1,77 / +4,17;
- (iii): +2,81 / +0,87 / +1,29 / +4,05.

Abos variantos TI neietver 0 visos gados, izņemot 2022.

![9a](rm_figures/rm9a_chm_ablacija.png)

## 3. Pāri — visas šūnas

Trāpījumi augšējos 10 %, pp:

| Pāris | 2021 | 2022 | 2023 | 2024 |
|---|---|---|---|---|
| 7b | **+2,84** | **+1,99** | **+3,57** | **+6,65** |
| (i) B+era − B | +0,03 | −0,13 | +0,43 [−0,01…1,08] | +0,08 |
| (i) B_chm − B+era | **+2,82** | **+2,12** | **+3,14** | **+6,57** |
| (ii) | **+3,70** | +1,81 [−0,03…3,65] | **+2,67** | **+5,68** |
| (iii) | **+2,84** | **+1,78** | **+1,79** | **+6,41** |

Visas TI ir `rm9a_paired.csv`.

## 4. Absolūtās vērtības — jaunie perēkļi, trāpījumi augšējos 10 %

| Modelis | 2021 | 2022 | 2023 | 2024 |
|---|---|---|---|---|
| B_mono | 31,2 % | 28,0 % | 27,5 % | 32,5 % |
| B_era_mono | 31,2 % | 28,0 % | 29,2 % | 32,7 % |
| B_mono_20 | 30,8 % | 30,6 % | 29,9 % | 33,1 % |
| **B_chm_mono (7b)** | 34,5 % | 29,9 % | 32,6 % | 39,1 % |
| B_chm_mono_20 | 34,8 % | 31,9 % | 32,7 % | 39,1 % |
| B_chm_imp_mono | 34,0 % | 29,4 % | 29,5 % | 38,2 % |

[N] Visi trīs CHM modeļi ir tuvu viens otram, izņemot (iii) 2023. gadā (−3,1 pp pret 7b). Varbūtējs iemesls ir
„nākotnes“ CHM apmācības rindās (§1).
- B_chm_mono un B_chm_mono_20 katrā gadā pārspēj visus trīs modeļus bez CHM.
- B_chm_imp_mono 2022. un 2023. gadā ir nedaudz zem B_mono_20 (−1,2 / −0,3 pp).

## 5. Secinājums pēc likuma

**CHM ieguvums ir īsts** (PLANS 2.30: (ii) un (iii) jauno perēkļu trāpījumos augšējos 10 % TI apakšējā robeža > 0
vismaz 3 no 4 gadiem — abiem 2021, 2023, 2024). **B_chm_mono paliek galvenais modelis**; RM_7b / 7c / 8a / 8c
secinājumus pārskatīt nevajag.

Interpretācija [N]:
- Review aizdomas daļēji apstiprinās tikai 2023. gadā. Tur `era` viens pats dod +1,7 pp, un 7b pāris B_chm − B_mono
  (+5,1 pp) ir ~2–3 pp lielāks nekā tīrie varianti. Iemesls ir vājāka bāze B_mono, ne pārspīlēts B_chm_mono.
- 2023 ir gads ar lielāko pozitīvo skaitu (205 tūkst.) un straujāko izplatības lēcienu. Iespējams, tieši tur
  „jaunais laikmets“ atšķiras visvairāk.
- Kartei (prognozes gadi ≥ 2025) `era` visām šūnām būtu 1, un CHM vērtība ir zināma. Tātad NaN pirms 2020 kartes
  prognozi tieši neietekmē — tas ietekmē tikai to, ko modelis iemācās no 2013–2019.

## 6. Ko varētu darīt (tikai iespējas, bez aprēķina; lēmums tavs)

1. **Neko nemainīt** (likums): B_chm_mono kā 7b. RM_7b §8 pievienot piezīmi par 2023. gada laikmeta daļu.
2. **Galvenajam modelim pāriet uz B_chm_mono_20** (apmācība tikai ≥ 2020). Absolūtās metrikas ir tādas pašas vai
   labākas (2022 +2,0 pp, pārējie ±0,3 pp), modelis ir vienkāršāk izskaidrojams („tikai jaunā laikmeta dati“), un
   NaN-laikmeta jautājums pazūd pavisam. Mīnuss — mazāka apmācības kopa (2021. gadam tikai 2020).
3. **(iii) kā galveno neiesaku** [N]: 2023. gadā tas ir vājākais CHM modelis, iespējams, „nākotnes“ CHM dēļ.

## 7. Ierobežojumi

- Četri testa gadi; 2022. gadā (ii) un (iii) TI skar 0, tātad lēmums balstās uz 3 gadiem.
- Hiperparametri ir no 7b, nav pielāgoti variantiem (ar nodomu, PLANS 2.30).
- (iii) apmācībā daļai rindu CHM ir no vēlāka attēla (§1); testa metrikas tas neietekmē.
- Laikmeta efekts (i) ir modelēts tikai kā viena binārā pazīme.

## 8. Faili

- Kods:
  - `models.VARIANTS9A`, `models.PAIRS9A`, `models.chm_rule`;
  - `mezasargs-risk chm-ablation` (`cli.py`), `viz.chm_ablation`;
  - tests `tests/test_rm_chm_ablation.py`.
- Konfigurācija: `configs/rm_9a_chm.yaml`.
- Izvade (nav git): `output/rm9a_chm/tables/rm9a_metrics.csv`, `rm9a_paired.csv`, `rm9a_sizes.csv`, `rm9a_info.json`.
- Attēls: `docs/rm_figures/rm9a_chm_ablacija.png`.
- Blakus pārbaude (PLANS 2.30): `rm7b_regions.csv` satur visus 6 gadus (2019–2024, katrā 20 rindas) [P]. Kļūda
  `--resume` ir latenta un rezultātus neietekmēja; labojums — 9. posma D daļā.
