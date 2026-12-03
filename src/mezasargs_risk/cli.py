"""mezasargs-risk CLI. Stage 5: `labels` (EFDA input checks + v2.1.1 cross-check) and
`describe` (descriptive analysis, tables + figures)."""

from __future__ import annotations

import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import rasterio
import typer

from .config import RiskConfig, load_config

app = typer.Typer(add_completion=False, no_args_is_help=True)
ConfigArg = typer.Argument(..., exists=True, dir_okay=False, help="YAML config")


def _commit() -> str:
    try:
        return subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True,
                              cwd=Path(__file__).parent).stdout.strip()
    except OSError:
        return ""


def _metadata(cfg: RiskConfig, step: str, extra: dict) -> None:
    p = cfg.run_dir / "run_metadata.json"
    meta = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    e = cfg.efda
    meta[step] = {"time_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                  "code_commit": _commit(),
                  "efda": {k: {"version": v.version, "doi": v.doi, "archive": v.archive}
                           for k, v in (("main", e.main), ("crosscheck", e.crosscheck)) if v},
                  "boundaries": str(cfg.boundaries.path), **extra}
    p.write_text(json.dumps(meta, indent=1, ensure_ascii=False, default=str), encoding="utf-8")


def _country(cfg: RiskConfig, version):
    from .efda import country_regions, layer, region_raster

    regions = country_regions(cfg.boundaries)
    with rasterio.open(layer(version, "agent")) as s:
        reg = region_raster(regions, s)
    return regions, reg


@app.command()
def labels(config: Path = ConfigArg):
    """EFDA extent check (both versions), annual agent counts per region, v3.0 vs v2.1.1."""
    from .efda import annual_counts, check_extent, crosscheck, grid_offset, layer

    cfg = load_config(config)
    tdir = cfg.run_dir / "tables"
    tdir.mkdir(parents=True, exist_ok=True)
    regions, reg = _country(cfg, cfg.efda.main)
    checks = {}
    for name, v in (("main", cfg.efda.main), ("crosscheck", cfg.efda.crosscheck)):
        if v is None:
            continue
        ch = check_extent(layer(v, "forest"), regions, cfg.boundaries)
        typer.echo(f"EFDA {v.version} ({v.archive}): {ch.message()}")
        checks[name] = ch.__dict__
        if not ch.ok:
            raise typer.Exit(code=2)
    counts = annual_counts(cfg.efda.main, reg, len(regions))
    if cfg.efda.crosscheck:
        _, reg2 = _country(cfg, cfg.efda.crosscheck)
        counts = pd.concat([counts, annual_counts(cfg.efda.crosscheck, reg2, len(regions))])
        with rasterio.open(layer(cfg.efda.main, "agent")) as a, \
                rasterio.open(layer(cfg.efda.crosscheck, "agent")) as b:
            ro, co, resid = grid_offset(a, b)
        typer.echo(f"Grid offset v3.0 -> v2.1.1: rows {ro}, cols {co}, residual shift {resid:.1f} m")
        cc = crosscheck(cfg.efda.main, cfg.efda.crosscheck, reg > 0)
        cc.to_csv(tdir / "efda_crosscheck_v30_v211.csv", index=False)
        checks["grid_offset"] = {"rows": ro, "cols": co, "residual_m": resid}
    names = {0: "outside"} | {i + 1: r for i, r in enumerate(regions["NAME_LATN"])}
    counts["region_name"] = counts["region"].map(names)
    counts.to_csv(tdir / "efda_annual_counts.csv", index=False)
    with rasterio.open(layer(cfg.efda.main, "forest")) as s:
        f = s.read(1) == 1
    forest = pd.DataFrame({"region": range(len(regions) + 1),
                           "forest_px": np.bincount(reg[f], minlength=len(regions) + 1)})
    forest["region_name"] = forest["region"].map(names)
    forest.to_csv(tdir / "efda_forest_px_by_region.csv", index=False)
    _metadata(cfg, "labels", {"extent_checks": checks})
    typer.echo(f"Tables: {tdir}")


@app.command()
def describe(config: Path = ConfigArg):
    """Descriptive analysis: patches, grid map, conifer cells, official statistics, Kalsnava."""
    from . import describe as d
    from . import viz

    cfg = load_config(config)
    tdir, fdir = cfg.run_dir / "tables", cfg.run_dir / "figures"
    fdir.mkdir(parents=True, exist_ok=True)
    regions, reg = _country(cfg, cfg.efda.main)
    country = reg > 0
    patches = d.annual_patches(cfg, country)
    patches.to_csv(tdir / "efda_patches_by_year.csv", index=False)
    grid, forest_cells = d.grid_counts(cfg, country)
    grid.to_csv(tdir / "efda_grid_counts.csv", index=False)
    forest_cells.to_csv(tdir / "efda_grid_forest.csv", index=False)
    conifer = d.conifer_share(cfg, regions, grid.attrs)
    conifer.to_csv(tdir / "hrl_dlt_conifer_share_by_cell.csv", index=False)
    stats = {}
    if cfg.stats.meb012:
        stats["meb012"] = d.read_csp(cfg.stats.meb012, 2)
    if cfg.stats.mez012:
        stats["mez012"] = d.read_csp(cfg.stats.mez012, 3)
    counts = pd.read_csv(tdir / "efda_annual_counts.csv")
    cross = tdir / "efda_crosscheck_v30_v211.csv"
    cross = pd.read_csv(cross) if cross.exists() else None
    kal = None
    if cfg.kalsnava:
        kal = d.kalsnava(cfg)
        kal[0].to_csv(tdir / "kalsnava_efda_by_year.csv", index=False)
        kal[1].to_csv(tdir / f"kalsnava_s2cuts_{cfg.kalsnava.year}_efda_history.csv", index=False)
    out = viz.all_figures(cfg, fdir, regions, counts, cross, patches, grid, forest_cells, conifer,
                          stats, kal)
    for k, v in out.items():
        typer.echo(f"{k}: {v}")
    _metadata(cfg, "describe", {"dlt_cache": conifer.attrs.get("path"),
                                "stats": {k: str(v) for k, v in cfg.stats if v}})


@app.command("harvest-check")
def harvest_check(config: Path = ConfigArg):
    """EFDA class 3 vs official cut area (CSP MEZ012) and v2.1.1 pixels confirmed by v3.0 per year
    (is the v2.1.1 2023 jump an end-of-series artefact?)."""
    from . import describe as d
    from . import viz
    from .efda import followup

    cfg = load_config(config)
    tdir, fdir = cfg.run_dir / "tables", cfg.run_dir / "figures"
    fdir.mkdir(parents=True, exist_ok=True)
    versions = [cfg.efda.main.version, cfg.efda.crosscheck.version]
    counts = pd.read_csv(tdir / "efda_annual_counts.csv")
    df = d.harvest_official(d.read_csp(cfg.stats.mez012_types, 3), counts, versions)
    df.to_csv(tdir / "efda_c3_vs_csp_mez012.csv")
    _, reg = _country(cfg, cfg.efda.main)
    follow = followup(cfg.efda.main, cfg.efda.crosscheck, reg > 0)
    follow.to_csv(tdir / "efda_v211_confirmed_by_v30.csv", index=False)
    typer.echo(viz.harvest_official_fig(df, follow, versions, fdir / "rm5_cirtes_pret_csp.png"))
    _metadata(cfg, "harvest_check", {"mez012_types": str(cfg.stats.mez012_types)})


@app.command("lvm-aoi")
def lvm_aoi(config: Path = ConfigArg):
    """Stage 5b a): AOI candidates for the s2forest blind validation on LVM land (only proposed;
    the user chooses, nothing is run)."""
    import geopandas as gpd

    from . import lvm
    from . import viz
    from .efda import country_regions

    cfg = load_config(config)
    c = cfg.lvm
    if c is None:
        raise typer.BadParameter("config has no `lvm` section")
    a = c.aoi
    tdir, fdir, adir = cfg.run_dir / "tables", cfg.run_dir / "figures", cfg.run_dir / "aoi"
    for d in (tdir, fdir, adir):
        d.mkdir(parents=True, exist_ok=True)
    g, land = lvm.load_damage(c), lvm.load_land(c)
    regions = country_regions(cfg.boundaries)
    kal = gpd.read_file(cfg.kalsnava.aoi).to_crs(3059)
    cells = lvm.target_cells(g, c, regions, kal.union_all().centroid, years=a.years, top=a.top_cells)
    dlt = cfg.cache_dir / "rm" / f"hrl_dlt2018_{cfg.boundaries.country}_{int(cfg.conifer.dlt_res_m)}m.tif"
    t = lvm.aoi_check(cells, g, land, dlt, c)
    t.to_csv(tdir / "lvm_5b_aoi_candidates.csv", index=False)
    typer.echo(t.to_string(index=False))
    cand = {}
    for r in t.head(a.n_candidates).itertuples():
        lvm.aoi_geojson(r.x0, r.y0, g.crs, adir / f"aoi_kandidats_{r.rank}.geojson",
                        f"5b AOI candidate {r.rank} (LKS-92 cell {r.x0},{r.y0})")
        cell = gpd.read_file(adir / f"aoi_kandidats_{r.rank}.geojson").to_crs(g.crs)
        area = cell.union_all()
        yrs = g[~g["empty"] & g["year"].between(*a.years) & g.intersects(area)]
        cand[r.rank] = {"cell": cell, "land": land[land.intersects(area)].clip(area),
                        "pest": yrs[yrs["subtype"] == c.stem_pest].clip(area),
                        "other": yrs[yrs["subtype"] != c.stem_pest].clip(area)}
    p = viz.lvm_aoi_candidates(regions.to_crs(g.crs), t, cand, kal, fdir / "rm5b_aoi_kandidati.png")
    typer.echo(f"figure: {p}")
    _metadata(cfg, "lvm_aoi", {"lvm": {"damage": str(c.damage), "snapshot": str(c.damage_snapshot),
                                       "land_units": str(c.land_units)},
                               "dlt": str(dlt), "criteria": a.model_dump()})


@app.command("lvm-validate")
def lvm_validate(config: Path = ConfigArg):
    """Stage 5b b)-c): s2forest (frozen v0.2, runs listed in lvm.s2forest) vs LVM damage polygons
    on the validation AOI: detection per object, precision, lag, mask cover, placebo."""
    from . import s2val
    from . import viz

    cfg = load_config(config)
    c = cfg.lvm
    if c is None or c.validation is None:
        raise typer.BadParameter("config has no `lvm.validation` section")
    tdir, fdir = cfg.run_dir / "tables", cfg.run_dir / "figures"
    tdir.mkdir(parents=True, exist_ok=True)
    fdir.mkdir(parents=True, exist_ok=True)
    aoi, d, runs = s2val.load(c)
    d.drop(columns="geometry").to_csv(tdir / "val_lvm_polygons.csv", index=False)
    (d.groupby(["group", "subtype", "name", "year"]).agg(n=("ha", "size"), ha=("ha", "sum")).round(2)
       .reset_index().to_csv(tdir / "val_lvm_subtypes_by_year.csv", index=False))
    masks = {r.year: r.path.parent.parent / "rasters" / "forest_mask.tif" for r in c.s2forest if r.variant == "all"}
    cover, analysed = s2val.mask_cover(d, masks, c)
    cover.to_csv(tdir / "val_lvm_mask_cover.csv", index=False)
    typer.echo(cover.to_string(index=False))
    for v in sorted({r.variant for r in c.s2forest}):
        det = s2val.detection(d, runs, v, c)
        det.to_csv(tdir / f"val_detection_{v}.csv", index=False)
        summ = s2val.detection_summary(det, analysed)
        summ.to_csv(tdir / f"val_detection_summary_{v}.csv", index=False)
        prec = s2val.precision(d, runs, v, c)
        prec.to_csv(tdir / f"val_precision_{v}.csv", index=False)
        s2val.lag(det).to_csv(tdir / f"val_lag_{v}.csv", index=False)
        s2val.lag(det, "found_overlap25").to_csv(tdir / f"val_lag_overlap25_{v}.csv", index=False)
        typer.echo(f"--- {v}")
        typer.echo(summ[summ["size"] == ">= 0,5 ha"].to_string(index=False))
        typer.echo(prec.to_string(index=False))
    plac = s2val.placebo(d, runs, aoi, masks[c.validation.reg_years[0]], c)
    plac.to_csv(tdir / "val_placebo_all.csv", index=False)
    summ = pd.read_csv(tdir / "val_detection_summary_all.csv", dtype={"offset": str})
    obs = {}
    for g in c.validation.placebo_groups:
        obs |= s2val.group_shares(summ, g)
    obs |= s2val.precision_shares(pd.read_csv(tdir / "val_precision_all.csv"))
    cmp = s2val.placebo_compare(obs, plac)
    cmp.to_csv(tdir / "val_placebo_compare_all.csv", index=False)
    typer.echo(cmp.to_string(index=False))
    out = {"maps": viz.val5b_maps(aoi, d, runs, fdir / "rm5b_kartes.png"),
           "detection": viz.val5b_detection(summ, plac, fdir / "rm5b_detekcija.png")}
    for n, p in out.items():
        typer.echo(f"{n}: {p}")
    _metadata(cfg, "lvm_validate", {"lvm": {"damage": str(c.damage), "snapshot": str(c.damage_snapshot)},
                                    "validation": c.validation.model_dump(),
                                    "runs": [r.model_dump() for r in c.s2forest],
                                    "match_buffer_m": c.match_buffer_m})


@app.command("lvm-describe")
def lvm_describe(config: Path = ConfigArg):
    """Stage 5a: LVM open damage polygons - inventory, official statistics, EFDA timing,
    Kalsnava check of s2forest (frozen runs, read only)."""
    import geopandas as gpd

    from . import lvm
    from . import viz
    from .describe import read_csp
    from .efda import country_regions

    cfg = load_config(config)
    c = cfg.lvm
    if c is None:
        raise typer.BadParameter("config has no `lvm` section")
    tdir, fdir = cfg.run_dir / "tables", cfg.run_dir / "figures"
    tdir.mkdir(parents=True, exist_ok=True)
    fdir.mkdir(parents=True, exist_ok=True)
    g, land = lvm.load_damage(c), lvm.load_land(c)
    inv = lvm.inventory(g, land, c)
    inv.to_csv(tdir / "lvm_inventory.csv", index=False)
    typer.echo(inv.to_string(index=False))
    ann = lvm.annual(g, c)
    ann.to_csv(tdir / "lvm_annual_by_subtype.csv", index=False)
    lvm.sizes(g).to_csv(tdir / "lvm_polygon_sizes.csv", index=False)
    regions = country_regions(cfg.boundaries)
    reg = lvm.by_region(g, land, regions, c.stem_pest, c)
    reg.to_csv(tdir / "lvm_620_by_region.csv")
    cmp = lvm.csp_compare(ann, read_csp(cfg.stats.meb012_owner, 2), c.stem_pest)
    cmp.to_csv(tdir / "lvm_620_vs_csp_meb012.csv")
    m11 = lvm.meb011_compare(reg, read_csp(cfg.stats.meb011_owner, 3))
    m11.to_csv(tdir / "lvm_620_vs_csp_meb011_regions.csv", index=False)
    timing = lvm.efda_timing(g, land, cfg)
    timing.to_csv(tdir / "lvm_620_efda_timing.csv", index=False)
    kal = gpd.read_file(cfg.kalsnava.aoi).to_crs(3059).union_all().centroid
    lvm.target_cells(g, c, regions, kal).to_csv(tdir / "lvm_620_target_cells_5km.csv", index=False)
    k = lvm.kalsnava_check(cfg)
    for name, t in k.items():
        t.to_csv(tdir / f"kalsnava_{name}.csv", index=False)
    typer.echo(k["summary"].to_string(index=False))
    out = {"annual": viz.lvm_annual(cmp, ann, fdir / "rm5a_lvm_gadi.png"),
           "sizes": viz.lvm_sizes(g, fdir / "rm5a_lvm_izmeri.png"),
           "regions": viz.lvm_regions(regions.to_crs(3059), reg, m11, fdir / "rm5a_lvm_regioni.png"),
           "timing": viz.lvm_timing(timing, fdir / "rm5a_lvm_efda_laiks.png")}
    aoi = gpd.read_file(cfg.kalsnava.aoi).to_crs(3059)
    bb = tuple(aoi.total_bounds)
    layers = {"MPS nogabali": gpd.read_file(lvm._zip(c.mps, c.mps_member), bbox=bb) if c.mps else gpd.GeoDataFrame(),
              "LVM zeme": lvm.load_land(c, bbox=bb),
              "MVR nogabali": (gpd.read_file(c.mvr_kalsnava, bbox=bb, columns=["kadastrs"]).set_crs(3059, allow_override=True)
                               if c.mvr_kalsnava else gpd.GeoDataFrame()),
              "LVM bojājumi": lvm.load_damage(c, bbox=bb).pipe(lambda d: d[~d["empty"]])}
    runs = pd.concat([lvm._suspects(r) for r in c.s2forest if r.variant == "all"]).to_crs(3059)
    layers["s2forest cirtes 2025+2026"] = runs[runs["type"] == "cut"]
    layers["s2forest stress 2025+2026"] = runs[runs["type"] == "stress"]
    layers = {n: (l.clip(aoi) if len(l) else l) for n, l in layers.items()}
    out["kalsnava"] = viz.lvm_kalsnava(aoi, layers, fdir / "rm5a_lvm_kalsnava.png")
    for n, p in out.items():
        typer.echo(f"{n}: {p}")
    _metadata(cfg, "lvm_describe", {"lvm": {"damage": str(c.damage), "snapshot": str(c.damage_snapshot),
                                            "land_units": str(c.land_units), "mps": str(c.mps),
                                            "mvr_kalsnava": str(c.mvr_kalsnava)},
                                    "s2forest_runs": [r.label for r in c.s2forest]})


def _climate_nodes(cfg: RiskConfig, scope: str) -> pd.DataFrame:
    """ERA5 nodes: `points` -> nearest node of each configured point; `latvia` -> all nodes whose
    0.25 deg cell touches Latvia + `grid_buffer_cells` rings."""
    from . import weather
    from .efda import country_regions

    c = cfg.climate
    if scope == "points":
        rows = []
        for p in c.points:
            lon, lat = weather.nearest_node(p.lon, p.lat)
            rows.append({"node": weather.node_id(lon, lat), "lon": lon, "lat": lat, "core": True,
                         "point": p.name, "point_lon": p.lon, "point_lat": p.lat})
        return pd.DataFrame(rows)
    if scope == "latvia":
        lv = country_regions(cfg.boundaries).to_crs(4326).union_all()
        return weather.era5_nodes(lv, c.grid_buffer_cells)
    raise typer.BadParameter("scope must be `points` or `latvia`")


@app.command("weather")
def weather_cmd(config: Path = ConfigArg,
                scope: str = typer.Option("points", help="points | latvia"),
                dry_run: bool = typer.Option(False, help="only print nodes and the weighted calls"),
                max_wait_h: float = typer.Option(1.0, help="stop (resumable) if the budget needs a longer wait")):
    """Stage 4: daily ERA5 (Open-Meteo `models=era5`) per ERA5 node, cached in cache/rm/openmeteo/;
    weighted calls stay inside the configured minute / hour / day budget (ledger in the cache)."""
    from . import weather

    cfg = load_config(config)
    c = cfg.climate
    if c is None:
        raise typer.BadParameter("config has no `climate` section")
    cache = cfg.cache_dir / "rm" / "openmeteo"
    nodes = _climate_nodes(cfg, scope)
    todo = [n for n in nodes.itertuples()
            if not all(weather.cache_path(cache, c.openmeteo, n.lon, n.lat, s, e).exists() for s, e in weather.windows(c))]
    typer.echo(f"{len(nodes)} nodes ({int(nodes['core'].sum())} core), {len(todo)} not complete in cache; "
               f"weighted calls: all {weather.planned_weight(len(nodes), c):.0f}, "
               f"missing <= {weather.planned_weight(len(todo), c):.0f}; budget {c.openmeteo.max_per_day:.0f} / day")
    if dry_run:
        return
    budget = weather.Budget(cache / "ledger.csv", c.openmeteo, max_wait_s=max_wait_h * 3600)
    rows, stopped = [], None
    for n in nodes.itertuples():
        try:
            _, meta = weather.load_node(n.lon, n.lat, c, cache, budget)
        except weather.BudgetExceeded as e:
            stopped = str(e)
            break
        rows.append(n._asdict() | meta)
    tdir = cfg.run_dir / "tables"
    tdir.mkdir(parents=True, exist_ok=True)
    out = pd.DataFrame(rows).drop(columns=["Index"], errors="ignore")
    out.to_csv(tdir / f"era5_nodes_{scope}.csv", index=False)
    typer.echo(f"complete nodes: {len(out)} / {len(nodes)}" + (f"; stopped: {stopped}" if stopped else ""))
    _metadata(cfg, f"weather_{scope}", {"openmeteo": c.openmeteo.model_dump(), "nodes": len(nodes),
                                        "complete": len(out), "stopped": stopped,
                                        "windows": [f"{s}..{e}" for s, e in weather.windows(c)]})


def _node_climate(day: pd.DataFrame, c) -> tuple[list[dict], pd.DataFrame]:
    from . import rity, waterbalance

    ph = []
    for y in range(c.years[0], c.years[1] + 1):
        pc = rity.phenips_clim_swarming(day, y)
        for sc in c.scenarios:
            for inca in (False, True):
                ph.append(rity.rity2(day, y, sc, inca) | {"phenips_clim_swarming_doy": pc["phenips_clim_swarming_doy"]})
    wb = waterbalance.anomaly(waterbalance.seasonal(day, c.wb_months), c.baseline)
    return ph, wb


def _main_table(ph: pd.DataFrame, main: str) -> pd.DataFrame:
    """One row per (node, year): main scenario (ERA5 direct) + generations of the other scenarios
    and of the INCA variant."""
    key = ["node", "year"]
    direct = ph[ph["variant"] == "era5_direct"]
    m = direct[direct["scenario"] == main].copy()
    for sc in sorted(set(direct["scenario"]) - {main}):
        m = m.merge(direct[direct["scenario"] == sc][key + ["n_filial"]].rename(columns={"n_filial": f"n_filial_{sc}"}),
                    on=key, how="left")
    inca = ph[(ph["variant"] == "inca_1-3") & (ph["scenario"] == main)][key + ["n_filial", "tsum_F1"]]
    return m.merge(inca.rename(columns={"n_filial": "n_filial_inca", "tsum_F1": "tsum_F1_inca"}), on=key, how="left")


@app.command("climate")
def climate_cmd(config: Path = ConfigArg, scope: str = typer.Option("points", help="points | latvia")):
    """Stage 4: RITY-2 (Ogris 2020) and the water balance anomaly per cached ERA5 node; tables,
    figures and the Silava 2023 sanity check. Nodes not complete in the cache are skipped."""
    from . import viz, weather
    from .efda import country_regions

    cfg = load_config(config)
    c = cfg.climate
    cache = cfg.cache_dir / "rm" / "openmeteo"
    tdir, fdir = cfg.run_dir / "tables", cfg.run_dir / "figures"
    tdir.mkdir(parents=True, exist_ok=True)
    fdir.mkdir(parents=True, exist_ok=True)
    nodes = _climate_nodes(cfg, scope)
    ph_rows, wb_rows, meta_rows, missing = [], [], [], []
    for n in nodes.drop_duplicates("node").itertuples():
        try:
            day, meta = weather.load_node(n.lon, n.lat, c, cache, budget=None)
        except weather.BudgetExceeded:
            missing.append(n.node)
            continue
        ph, wb = _node_climate(day, c)
        ph_rows += [r | {"node": n.node} for r in ph]
        wb_rows.append(wb.assign(node=n.node))
        meta_rows.append(meta)
    typer.echo(f"nodes with complete data: {len(meta_rows)} / {nodes['node'].nunique()}")
    if not meta_rows:
        return
    ph = pd.DataFrame(ph_rows)
    wb = pd.concat(wb_rows, ignore_index=True)
    meta = pd.DataFrame(meta_rows)
    ph.to_csv(tdir / f"rity2_{scope}.csv", index=False)
    wb.to_csv(tdir / f"water_balance_{scope}.csv", index=False)
    meta.to_csv(tdir / f"era5_nodes_used_{scope}.csv", index=False)
    main = _main_table(ph, c.main_scenario).merge(wb[["node", "year", "precip_mm", "et0_mm", "cwb_mm", "cwb_z"]],
                                                   on=["node", "year"], how="left")
    main.to_csv(tdir / f"climate_summary_{scope}.csv", index=False)
    figs = {}
    if scope == "points":
        for n in nodes.itertuples():
            m = main[main["node"] == n.node].sort_values("year")
            w = wb[wb["node"] == n.node]
            safe = n.point.lower().replace(" ", "_")
            figs[n.point] = viz.climate_point(n.point, m, w, c.years, fdir / f"rm4_{safe}.png", c.check_date)
            if c.check_date is not None:
                r = m[m["year"] == c.check_date.year].iloc[0]
                doy = c.check_date.timetuple().tm_yday
                chk = pd.DataFrame([{"point": n.point, "node": n.node, "source": c.check_source,
                                     "public_date": c.check_date, "public_doy": doy,
                                     "rity2_swarming_date": r["swarming_date"], "rity2_swarming_doy": r["swarming_doy"],
                                     "rity2_minus_public_days": r["swarming_doy"] - doy,
                                     "rity2_infestation_doy": r["infestation_doy"],
                                     "phenips_clim_swarming_doy": r["phenips_clim_swarming_doy"]}])
                chk.to_csv(tdir / f"check_silava_{safe}.csv", index=False)
                typer.echo(chk.T.to_string())
            typer.echo(m[["year", "swarming_doy", "infestation_doy", "n_filial", "n_filial_MIN", "n_filial_MAX",
                          "n_filial_inca", "phenips_clim_swarming_doy", "cwb_mm", "cwb_z"]].to_string(index=False))
    else:
        lv = country_regions(cfg.boundaries).to_crs(4326)
        cells = main.merge(nodes[["node", "lon", "lat"]], on="node")
        yrs = list(range(c.years[0], c.years[1] + 1))
        figs["swarming"] = viz.climate_maps(lv, cells, "swarming_doy", yrs, "RITY-2 izlidošanas diena (DOY), ERA5",
                                            fdir / "rm4_lv_izlidosana.png", cmap="viridis_r")
        figs["generations"] = viz.climate_maps(lv, cells, "n_filial", yrs, "RITY-2 pilnas paaudzes (AVG)",
                                               fdir / "rm4_lv_paaudzes.png", cmap="YlOrRd", discrete=[0, 1, 2, 3])
        figs["cwb_z"] = viz.climate_maps(lv, cells, "cwb_z", yrs, "Ūdens bilances anomālija z (P − ET0, IV–IX)",
                                         fdir / "rm4_lv_udens_bilance.png", cmap="RdBu", vmin=-2.5, vmax=2.5)
    for k, p in figs.items():
        typer.echo(f"{k}: {p}")
    _metadata(cfg, f"climate_{scope}", {"openmeteo": c.openmeteo.model_dump(), "nodes_used": len(meta),
                                        "nodes_missing": missing, "years": c.years, "baseline": c.baseline,
                                        "wb_months": c.wb_months, "scenarios": c.scenarios})


def _cds_key_present() -> bool:
    """Only checks that the CDS key file (or the cdsapi environment variables) exists; never reads it."""
    import os

    return (Path.home() / ".cdsapirc").exists() or bool(os.environ.get("CDSAPI_URL") and os.environ.get("CDSAPI_KEY"))


@app.command("cds-pilot")
def cds_pilot(config: Path = ConfigArg):
    """Stage 4 pilot (user approval 2026-10-29): ERA5-Land for one month over Latvia (daily max / min /
    mean, 00 UTC accumulations) + hourly u/v for Kalsnava. Measures time and size, checks the format,
    the daily-mean-wind bias, and compares Kalsnava with the Open-Meteo prototype."""
    import calendar

    from . import cds, et0, weather

    cfg = load_config(config)
    c = cfg.climate
    k = c.cds
    if not _cds_key_present():
        typer.echo("CDS key file ~/.cdsapirc not found - stopping (nothing requested).")
        raise typer.Exit(2)
    cache = cfg.cache_dir / "rm" / "cds"
    log = cache / "requests.jsonl"
    y, m = k.pilot_year, k.pilot_month
    days = list(range(1, calendar.monthrange(y, m)[1] + 1))
    tag = f"{y}{m:02d}"
    jobs = {
        "tmax": (cds.DAILY, cds.daily_request(y, m, days, "daily_maximum", ["2m_temperature"], k.area, k.time_zone, k.frequency)),
        "tmin": (cds.DAILY, cds.daily_request(y, m, days, "daily_minimum", ["2m_temperature"], k.area, k.time_zone, k.frequency)),
        "mean": (cds.DAILY, cds.daily_request(y, m, days, "daily_mean", k.daily_mean_vars, k.area, k.time_zone, k.frequency)),
        "accum": (cds.HOURLY, cds.hourly_request(y, m, days, ["00:00"], k.accum_vars, k.area)),
        "wind_hourly": (cds.HOURLY, cds.hourly_request(y, m, days, [f"{h:02d}:00" for h in range(24)],
                                                       ["10m_u_component_of_wind", "10m_v_component_of_wind"], k.wind_box)),
    }
    recs, ds = [], {}
    for name, (dataset, req) in jobs.items():
        target = cds.target_path(cache, dataset, f"{name}_{tag}" + ("_kalsnava" if name == "wind_hourly" else "_lv"))
        typer.echo(f"{name}: {dataset} ...")
        r = cds.retrieve(dataset, req, target, log)
        r |= {"name": name, "kind": cds.file_kind(target), "n_vars": len(req["variable"]), "n_days": len(days)}
        recs.append({kk: v for kk, v in r.items() if kk != "request"})
        ds[name] = cds.open_any(target)
        typer.echo(f"  {r.get('seconds', 'cached')} s, {r['bytes'] / 1e6:.2f} MB, {r['kind']}")
    tdir = cfg.run_dir / "tables"
    tdir.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(recs).to_csv(tdir / "cds_pilot_requests.csv", index=False)
    fmt = {n: cds.describe(d) for n, d in ds.items()}
    (tdir / "cds_pilot_format.json").write_text(json.dumps(fmt, indent=1, ensure_ascii=False), encoding="utf-8")
    typer.echo(json.dumps(fmt, indent=1, ensure_ascii=False))

    # Kalsnava point: nearest ERA5-Land cell to the configured point
    p = c.points[0]
    s = {n: cds.point_series(ds[n], p.lon, p.lat) for n in ("tmax", "tmin", "mean", "accum", "wind_hourly")}
    lat_used = float(ds["mean"].latitude.sel(latitude=p.lat, method="nearest"))
    lon_used = float(ds["mean"].longitude.sel(longitude=p.lon, method="nearest"))
    day = pd.DataFrame({"tmax": s["tmax"]["t2m"] - 273.15, "tmin": s["tmin"]["t2m"] - 273.15,
                        "tmean": s["mean"]["t2m"] - 273.15, "tdew": s["mean"]["d2m"] - 273.15,
                        "u10": s["mean"]["u10"], "v10": s["mean"]["v10"], "sp_kpa": s["mean"]["sp"] / 1000})
    day.index = day.index.normalize()
    acc = cds.accum_to_days(s["accum"])
    day = day.join(pd.DataFrame({"precip": acc["tp"] * 1000, "rs_mj": acc["ssrd"] / 1e6, "pev_mm": acc["pev"] * 1000}))
    wh = s["wind_hourly"]
    wh["speed"] = cds.wind_speed(wh["u10"], wh["v10"])
    hd = wh.groupby(wh.index.normalize()).agg(u_mean=("u10", "mean"), v_mean=("v10", "mean"), speed_hourly=("speed", "mean"),
                                              n_hours=("speed", "size"))
    day = day.join(hd)
    day["speed_from_daily_uv"] = cds.wind_speed(day["u10"], day["v10"])
    ea = et0.sat_vp(day["tdew"])                                                     # FAO-56 Eq. 14
    args = dict(tmax=day["tmax"], tmin=day["tmin"], ea=ea, rs=day["rs_mj"], lat_deg=lat_used,
                doy=day.index.dayofyear, p_kpa=day["sp_kpa"])
    day["et0_daily_uv"] = et0.et0_daily(u2=et0.wind_2m(day["speed_from_daily_uv"]), **args)
    day["et0_hourly_speed"] = et0.et0_daily(u2=et0.wind_2m(day["speed_hourly"]), **args)
    day["daylight_h_fao34"] = et0.daylight_hours(lat_used, day.index.dayofyear)
    # Open-Meteo prototype (cached, days in UTC+2 as returned by the API)
    om, meta = weather.load_node(*weather.nearest_node(p.lon, p.lat), c, cfg.cache_dir / "rm" / "openmeteo", budget=None)
    cmp = day.join(om.add_prefix("om_"), how="inner").dropna(subset=["precip", "om_tmax"])
    cmp.to_csv(tdir / "cds_pilot_kalsnava_daily.csv")
    rows = []
    for a, b, lab in (("tmax", "om_tmax", "Tmax °C"), ("tmin", "om_tmin", "Tmin °C"), ("tmean", "om_tmean", "Tmean °C"),
                      ("precip", "om_precip", "P mm/d"), ("et0_daily_uv", "om_et0", "ET0 mm/d"),
                      ("daylight_h_fao34", "om_daylight_s", "dienas garums h")):
        x, yv = cmp[a], cmp[b] / 3600 if b == "om_daylight_s" else cmp[b]
        rows.append({"measure": lab, "n_days": len(x), "era5land_mean": round(x.mean(), 3), "openmeteo_mean": round(yv.mean(), 3),
                     "bias": round((x - yv).mean(), 3), "rmse": round(float(np.sqrt(((x - yv) ** 2).mean())), 3),
                     "r": round(float(np.corrcoef(x, yv)[0, 1]), 3), "sum_era5land": round(x.sum(), 2), "sum_openmeteo": round(yv.sum(), 2)})
    comp = pd.DataFrame(rows)
    comp.to_csv(tdir / "cds_pilot_kalsnava_vs_openmeteo.csv", index=False)
    w = day.dropna(subset=["speed_hourly"])
    wind = {"days": len(w), "n_hours_per_day": sorted(set(w["n_hours"].astype(int))),
            "u_daily_minus_hourly_mean": round(float((w["u10"] - w["u_mean"]).abs().max()), 4),
            "v_daily_minus_hourly_mean": round(float((w["v10"] - w["v_mean"]).abs().max()), 4),
            "speed_daily_uv_mean": round(float(w["speed_from_daily_uv"].mean()), 3),
            "speed_hourly_mean": round(float(w["speed_hourly"].mean()), 3),
            "ratio_mean": round(float((w["speed_from_daily_uv"] / w["speed_hourly"]).mean()), 3),
            "ratio_min": round(float((w["speed_from_daily_uv"] / w["speed_hourly"]).min()), 3),
            "et0_daily_uv_sum": round(float(w["et0_daily_uv"].sum()), 2),
            "et0_hourly_speed_sum": round(float(w["et0_hourly_speed"].sum()), 2),
            "pev_sum_mm": round(float(w["pev_mm"].sum()), 2), "point_lon": lon_used, "point_lat": lat_used,
            "openmeteo_node": meta["node"]}
    (tdir / "cds_pilot_wind.json").write_text(json.dumps(wind, indent=1), encoding="utf-8")
    typer.echo(comp.to_string(index=False))
    typer.echo(json.dumps(wind, indent=1))
    _metadata(cfg, "cds_pilot", {"cds": k.model_dump(), "requests": recs, "point": [lon_used, lat_used]})


def _cds_last_day():
    """Last UTC day with all 24 hours in `reanalysis-era5-land` (collection extent; no data request)."""
    from datetime import timedelta

    import cdsapi

    from . import cds

    end = cdsapi.Client(quiet=True).client.get_collection(cds.HOURLY).end_datetime
    return (end - timedelta(hours=23)).date(), str(end)


def _cds_jobs(cfg: RiskConfig, last_day) -> list[dict]:
    from . import cds

    c = cfg.climate
    pm = (int(c.pheno_start[:2]), int(c.pheno_end[:2]))
    months = cds.plan_months((c.baseline[0], c.years[1]), c.wb_months, c.years, pm)
    if c.pheno_extra_years:
        months = sorted(set(months) | set(cds.plan_months(c.pheno_extra_years, pm, c.pheno_extra_years, pm)))
    return cds.month_jobs(months, last_day, c.cds.hourly_vars, c.cds.accum_vars, c.cds.area)


@app.command("cds-download")
def cds_download(config: Path = ConfigArg,
                 only: str = typer.Option(None, help="YYYY-MM: only this month's request"),
                 dry_run: bool = typer.Option(False, "--dry-run", help="list the requests, submit nothing"),
                 skip_done_in_state: bool = typer.Option(False, "--skip-done-in-state",
                                                         help="skip jobs marked done in the state file even without a local "
                                                              "file (continuing on another machine)")):
    """Stage 4 full download (user decision 2026-10-30): hourly ERA5-Land, one request per month (24 h, all
    variables) + 00 UTC accumulations of the following month's 1st day where that month is not downloaded.
    Sequential and resumable: job ids in cache/rm/cds/hourly_state.json are never submitted twice."""
    from . import cds

    cfg = load_config(config)
    last_day, end = _cds_last_day()
    jobs = _cds_jobs(cfg, last_day)
    if only:
        jobs = [j for j in jobs if j["name"] == f"h_{only.replace('-', '_')}"]
    cache = cfg.cache_dir / "rm" / "cds"
    folder = cache / cds.HOURLY / "hourly"
    n_month = sum(j["name"].startswith("h_") for j in jobs)
    state_path = cache / "hourly_state.json"
    state = json.loads(state_path.read_text(encoding="utf-8")) if state_path.exists() else {}
    todo = [j for j in jobs if not cds.find_target(folder, j["name"])
            and not (skip_done_in_state and state.get(j["name"], {}).get("status") == "done")]
    typer.echo(f"dataset end {end} -> last full UTC day {last_day}; {len(jobs)} requests "
               f"({n_month} months + {len(jobs) - n_month} next-month 00 UTC accumulations), {len(todo)} not cached")
    if dry_run:
        for j in jobs:
            r = j["request"]
            typer.echo(f"  {j['name']}: {len(r['variable'])} vars x {len(r['day'])} days x {len(r['time'])} h")
        return
    if not _cds_key_present():
        typer.echo("CDS key file ~/.cdsapirc not found - stopping (nothing requested).")
        raise typer.Exit(2)
    try:
        res = cds.run_jobs(jobs, folder, state_path, cache / "requests.jsonl", echo=typer.echo,
                           skip_state_done=skip_done_in_state)
    except cds.StopDownload as e:
        typer.echo(f"STOP: {e}")
        raise typer.Exit(3)
    typer.echo(json.dumps(res))


@app.command("cds-check-month")
def cds_check_month(config: Path = ConfigArg):
    """Pilot month from the hourly download vs. the pilot files (user 2026-10-30): Tmax / Tmin / Tmean and the
    other daily means vs. `derived-era5-land-daily-statistics`, daily accumulations vs. the pilot 00 UTC file,
    Kalsnava ET0 and precipitation vs. the pilot table."""
    from . import cds, et0

    cfg = load_config(config)
    k = cfg.climate.cds
    y, m = k.pilot_year, k.pilot_month
    tag = f"{y}{m:02d}"
    cache = cfg.cache_dir / "rm" / "cds"
    f = cds.find_target(cache / cds.HOURLY / "hourly", f"h_{y}_{m:02d}")
    ds = cds.open_any(f)
    d = cds.daily_from_hourly(ds).rename(valid_time="day")

    def grid(x):
        x = x.drop_vars([c for c in ("number", "expver") if c in x.coords])
        x = x.assign_coords(latitude=np.round(x.latitude.values, 1), longitude=np.round(x.longitude.values, 1))
        return x.rename(valid_time="day") if "valid_time" in x.dims else x

    d = grid(d)
    pil = {n: grid(cds.open_any(cache / cds.DAILY / f"{n}_{tag}_lv.nc")) for n in ("tmax", "tmin", "mean")}
    acc = grid(cds.open_any(cache / cds.HOURLY / f"accum_{tag}_lv.nc"))
    acc = acc.assign_coords(day=acc.day.dt.floor("D") - np.timedelta64(1, "D"))
    pairs = {"tmax": pil["tmax"]["t2m"] - 273.15, "tmin": pil["tmin"]["t2m"] - 273.15,
             "tmean": pil["mean"]["t2m"] - 273.15, "tdew": pil["mean"]["d2m"] - 273.15,
             "u10": pil["mean"]["u10"], "v10": pil["mean"]["v10"], "sp_kpa": pil["mean"]["sp"] / 1000,
             "precip": acc["tp"] * 1000, "rs_mj": acc["ssrd"] / 1e6, "pev_mm": acc["pev"] * 1000}
    rows = []
    for v, ref in pairs.items():
        a, b = xr_align(d[v], ref)
        diff = (a - b).values.ravel()
        diff = diff[np.isfinite(diff)]
        rows.append({"var": v, "n": int(diff.size), "mean_diff": float(diff.mean()), "max_abs_diff": float(np.abs(diff).max()),
                     "share_diff_gt_0.01": float((np.abs(diff) > 0.01).mean())})
    tab = pd.DataFrame(rows)
    # Kalsnava ET0 / precipitation vs. the pilot table (same FAO-56 code, hourly-speed wind)
    p = cfg.climate.points[0]
    s = d.sel(longitude=p.lon, latitude=p.lat, method="nearest").to_dataframe()
    s.index = pd.DatetimeIndex(s.index)
    lat_used = float(d.latitude.sel(latitude=p.lat, method="nearest"))
    s["et0"] = et0.et0_daily(tmax=s["tmax"], tmin=s["tmin"], ea=et0.sat_vp(s["tdew"]), u2=et0.wind_2m(s["wind_speed"]),
                             rs=s["rs_mj"], lat_deg=lat_used, doy=s.index.dayofyear, p_kpa=s["sp_kpa"])
    pt = pd.read_csv(cfg.run_dir / "tables" / "cds_pilot_kalsnava_daily.csv", index_col=0, parse_dates=True)
    j = s.join(pt[["et0_hourly_speed", "precip"]].add_prefix("pilot_"), how="inner").dropna(subset=["et0", "pilot_et0_hourly_speed"])
    kal = {"days": len(j), "et0_sum": round(float(j["et0"].sum()), 3), "pilot_et0_hourly_speed_sum": round(float(j["pilot_et0_hourly_speed"].sum()), 3),
           "et0_max_abs_diff": float((j["et0"] - j["pilot_et0_hourly_speed"]).abs().max()),
           "precip_sum": round(float(j["precip"].sum()), 3), "pilot_precip_sum": round(float(j["pilot_precip"].sum()), 3),
           "precip_max_abs_diff": float((j["precip"] - j["pilot_precip"]).abs().max())}
    st = json.loads((cache / "hourly_state.json").read_text(encoding="utf-8")).get(f"h_{y}_{m:02d}", {})
    out = {"file": f.name, "kind": cds.file_kind(f), "bytes": f.stat().st_size, "seconds": st.get("seconds"),
           "queue_seconds": st.get("queue_seconds"), "format": cds.describe(ds), "kalsnava": kal,
           "compare": tab.to_dict(orient="records")}
    tdir = cfg.run_dir / "tables"
    tab.to_csv(tdir / f"cds_check_{tag}_vs_pilot.csv", index=False)
    (tdir / f"cds_check_{tag}.json").write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")
    typer.echo(tab.to_string(index=False))
    typer.echo(json.dumps({kk: v for kk, v in out.items() if kk not in ("format", "compare")}, indent=1))


def xr_align(a, b):
    import xarray as xr

    return xr.align(a, b, join="inner")


def _lv_paths(cfg: RiskConfig):
    from . import cds

    cache = cfg.cache_dir / "rm" / "cds"
    return cache / cds.HOURLY / "hourly", cache / "daily", cfg.run_dir / "latvia"


@app.command("cds-latvia")
def cds_latvia(config: Path = ConfigArg, step: str = typer.Option("all", help="daily | wb | pheno | all")):
    # phenology years: `years` plus `pheno_extra_years` (user 2026-11-04); parts/rity2_<y>.csv per year
    """Stage 4, Latvia (user decision 2026-11-04; run on the server, one year in memory): daily ERA5-Land cubes per
    year (cache/rm/cds/daily/), water balance P - ET0 (IV-IX) 1991-2026 with the standardized anomaly vs 1991-2020,
    RITY-2 per 0.1 deg cell 2018-2026 (resumable per year). Results: <run_dir>/latvia/ (NetCDF + tables)."""
    import time

    import xarray as xr

    from . import lvclimate as L

    cfg = load_config(config)
    c = cfg.climate
    folder, ddir, odir = _lv_paths(cfg)
    (odir / "parts").mkdir(parents=True, exist_ok=True)
    years_all = range(c.baseline[0], c.years[1] + 1)
    dfile = lambda y: ddir / f"era5land_daily_{y}.nc"  # noqa: E731

    def load(y):
        with xr.open_dataset(dfile(y), engine="h5netcdf") as d:
            return d.load()

    if step in ("daily", "all"):
        cov = []
        for y in years_all:
            t0 = time.time()
            done = dfile(y).exists()
            L.year_daily(folder, y, dfile(y))
            d = load(y)
            t = pd.DatetimeIndex(d["valid_time"].values)
            last = lambda v: str(t[d[v].notnull().any(["latitude", "longitude"]).values][-1].date())  # noqa: E731
            cov.append({"year": y, "first_day": str(t[0].date()),
                        "last_day_temperature": last("tmax"), "last_day_accumulations": last("precip"),
                        "days": int(d.sizes["valid_time"])})
            typer.echo(f"daily {y}: {'cached' if done else f'{time.time() - t0:.0f} s'}; {cov[-1]}")
        pd.DataFrame(cov).to_csv(odir / "data_coverage.csv", index=False)
    if step in ("wb", "all"):
        wb = L.anomaly_grid(xr.concat([L.seasonal_grid(load(y), y, c.wb_months) for y in years_all], "year"),
                            c.baseline)
        wb.attrs = {"what": "climatic water balance P - ET0 (FAO-56), months %d-%d, standardized anomaly vs %d-%d "
                            "(ddof 1); not SPEI" % (*c.wb_months, *c.baseline),
                    "incomplete_year": "2026: temperature to 2026-10-27, accumulations to 2026-10-26"}
        wb.to_netcdf(odir / "water_balance_latvia.nc", engine="h5netcdf")
        t = wb[["precip_mm", "et0_mm", "cwb_mm", "cwb_z"]].to_dataframe().dropna(subset=["cwb_mm"]).reset_index()
        t.round(3).to_csv(odir / "water_balance_cells.csv", index=False)
        typer.echo(f"water balance: {wb.sizes['year']} years, {int(wb['cwb_z'].notnull().any('year').sum())} cells")
    if step in ("pheno", "all"):
        pyears = list(range(c.years[0], c.years[1] + 1))
        if c.pheno_extra_years:
            pyears = sorted(set(pyears) | set(range(c.pheno_extra_years[0], c.pheno_extra_years[1] + 1)))
        for y in pyears:
            part = odir / "parts" / f"rity2_{y}.csv"
            if part.exists():
                continue
            t0 = time.time()
            d = load(y)
            rows = []
            for la, lo in L.land_cells(d):
                rows += L.rity_cell(d, la, lo, y, c.scenarios)
            pd.DataFrame(rows).to_csv(part, index=False)
            typer.echo(f"RITY-2 {y}: {len(rows)} rows, {time.time() - t0:.0f} s")
        ph = pd.concat([pd.read_csv(p) for p in sorted((odir / "parts").glob("rity2_*.csv"))], ignore_index=True)
        ph.to_csv(odir / "rity2_cells_long.csv.gz", index=False)
        wide = L.pheno_wide(ph, c.main_scenario)
        wide.to_csv(odir / "rity2_cells.csv", index=False)
        g = load(pyears[0])
        cols = [k for k in wide.columns if k not in ("latitude", "longitude", "year", "scenario", "variant",
                                                     "last_date", "swarming_date", "daylength_shift_min")]
        grid = L.to_grid(wide.assign(complete=wide["complete"].astype(float)), cols, g.latitude.values,
                         g.longitude.values)
        grid.attrs = {"what": "RITY-2 (Ogris 2020) per ERA5-Land cell; main: AVG, ERA5-Land direct, day length FAO-56 "
                              "Eq. 34; suffixes: _MIN/_MAX scenarios, _inca = (1)-(3), _dl-16/_dl+16 = day length "
                              "-/+16 min",
                      "incomplete_year": "2026: temperature to 2026-10-27 (Tsum at that day)"}
        grid.to_netcdf(odir / "rity2_latvia.nc", engine="h5netcdf")
        typer.echo(f"RITY-2: {len(wide)} cell-years, {wide['year'].nunique()} years")
    _metadata(cfg, f"cds_latvia_{step}", {"years": c.years, "baseline": c.baseline, "wb_months": c.wb_months,
                                         "scenarios": c.scenarios, "daylength": "FAO-56 Eq. 34, +-16 min"})


@app.command("cds-latvia-report")
def cds_latvia_report(config: Path = ConfigArg):
    """Stage 4, Latvia, from the results copied from the server (<run_dir>/latvia/): Latvia mask (statistics: cell
    centre in Latvia; maps: cell touches Latvia), checks (Kalsnava vs the Open-Meteo prototype, Silava 2023, 2018
    water balance sign, south-west vs north-east swarming), year tables and maps. Exit 4 if 2018 is not negative
    in most of Latvia (user 2026-11-04: stop and report)."""
    from shapely.geometry import Point as SPoint
    from shapely.geometry import box

    from . import viz
    from .efda import country_regions

    cfg = load_config(config)
    c = cfg.climate
    _, _, odir = _lv_paths(cfg)
    tdir, fdir = cfg.run_dir / "tables", cfg.run_dir / "figures"
    lv = country_regions(cfg.boundaries).to_crs(4326)
    shape = lv.union_all()
    ph = pd.read_csv(odir / "rity2_cells.csv")
    wb = pd.read_csv(odir / "water_balance_cells.csv")
    cov = pd.read_csv(odir / "data_coverage.csv").set_index("year")
    cells = pd.concat([ph, wb])[["latitude", "longitude"]].drop_duplicates().reset_index(drop=True)
    cells["in_lv"] = [shape.contains(SPoint(lo, la)) for la, lo in zip(cells["latitude"], cells["longitude"])]
    cells["touch_lv"] = [shape.intersects(box(lo - 0.05, la - 0.05, lo + 0.05, la + 0.05))
                         for la, lo in zip(cells["latitude"], cells["longitude"])]
    ph, wb = (x.merge(cells, on=["latitude", "longitude"]) for x in (ph, wb))
    pin, win = ph[ph["in_lv"]], wb[wb["in_lv"]]
    incomplete = [int(y) for y in cov.index if cov.loc[y, "last_day_temperature"] < f"{y}-10-31" and y >= c.years[0]]
    out = {"cells_in_latvia": int(cells["in_lv"].sum()), "cells_touching_latvia": int(cells["touch_lv"].sum()),
           "incomplete_years": incomplete, "coverage_last_year": cov.loc[c.years[1]].to_dict()}

    def q(s, p):
        return float(np.nanpercentile(s, p)) if s.notna().any() else np.nan

    # year tables (cells with their centre in Latvia)
    rows = []
    for y, g in pin.groupby("year"):
        r = {"year": y, "incomplete": y in incomplete, "cells": len(g),
             "swarming_not_reached": int(g["swarming_doy"].isna().sum()),
             "swarming_not_reached_all_cells": int(ph.loc[ph["year"] == y, "swarming_doy"].isna().sum()),
             "swarming_doy_min": g["swarming_doy"].min(), "swarming_doy_p10": q(g["swarming_doy"], 10),
             "swarming_doy_median": g["swarming_doy"].median(), "swarming_doy_p90": q(g["swarming_doy"], 90),
             "swarming_doy_max": g["swarming_doy"].max(), "infestation_doy_median": g["infestation_doy"].median(),
             "phenips_clim_doy_median": g["phenips_clim_swarming_doy"].median()}
        for k in ("tsum_F1", "tsum_F2", "tsum_F1_inca", "tsum_F2_inca"):
            r |= {f"{k}_min": g[k].min(), f"{k}_mean": g[k].mean(), f"{k}_max": g[k].max()}
        for k in ("n_filial", "n_filial_inca", "n_filial_MIN", "n_filial_MAX"):
            r |= {f"{k}_{n}": round(float((g[k] == n).mean()), 3) for n in range(4)}
        for s in ("-16", "+16"):
            r[f"share_n_filial_changed_dl{s}"] = round(float((g[f"n_filial_dl{s}"] != g["n_filial"]).mean()), 3)
            r[f"share_n_filial_inca_changed_dl{s}"] = round(float((g[f"n_filial_inca_dl{s}"] != g["n_filial_inca"]).mean()), 3)
            r[f"tsum_F2_dl{s}_mean_diff"] = float((g[f"tsum_F2_dl{s}"] - g["tsum_F2"]).mean())
            r[f"onset_doy_F2_dl{s}_mean_diff"] = float((g[f"onset_doy_F2_dl{s}"] - g["onset_doy_F2"]).mean())
        rows.append(r)
    pd.DataFrame(rows).round(3).to_csv(tdir / "lv_rity2_years.csv", index=False)
    out["swarming_not_reached"] = {int(r["year"]): [r["swarming_not_reached"], r["cells"]] for r in rows}
    wyears = win.groupby("year").agg(cells=("cwb_z", "count"), precip_mm=("precip_mm", "mean"), et0_mm=("et0_mm", "mean"),
                                     cwb_mm=("cwb_mm", "mean"), cwb_z_mean=("cwb_z", "mean"), cwb_z_min=("cwb_z", "min"),
                                     cwb_z_max=("cwb_z", "max"),
                                     share_z_negative=("cwb_z", lambda s: float((s < 0).mean())),
                                     share_z_below_minus1=("cwb_z", lambda s: float((s < -1).mean()))).reset_index()
    wyears["incomplete"] = wyears["year"].isin(incomplete)
    wyears.round(3).to_csv(tdir / "lv_water_balance_years.csv", index=False)

    # Kalsnava: nearest ERA5-Land cell vs the Open-Meteo prototype (ERA5 0.25 deg node)
    p = c.points[0]
    k = cells.iloc[int(np.argmin(np.hypot((cells["longitude"] - p.lon) * np.cos(np.radians(p.lat)),
                                          cells["latitude"] - p.lat)))]
    at_k = lambda d: d[(d["latitude"] == k["latitude"]) & (d["longitude"] == k["longitude"])].set_index("year")  # noqa: E731
    kc, kw = at_k(ph), at_k(wb)
    om = pd.read_csv(tdir / "climate_summary_points.csv").set_index("year")
    cmp_cols = ["swarming_doy", "infestation_doy", "f1_complete_doy", "tsum_F1", "tsum_F2", "n_filial", "n_filial_MIN",
                "n_filial_MAX", "n_filial_inca", "tsum_F1_inca", "phenips_clim_swarming_doy"]
    kal = pd.concat({"era5land": kc[cmp_cols].join(kw[["cwb_mm", "cwb_z"]]),
                     "openmeteo": om[cmp_cols + ["cwb_mm", "cwb_z"]]}, axis=1)
    kal = kal[kal.index >= c.years[0]]
    for col in cmp_cols + ["cwb_mm", "cwb_z"]:
        kal[("diff", col)] = kal[("era5land", col)] - kal[("openmeteo", col)]
    kal.columns = [f"{a}_{b}" for a, b in kal.columns]
    kal.round(3).to_csv(tdir / "lv_kalsnava_era5land_vs_openmeteo.csv")
    out["kalsnava_cell"] = [float(k["latitude"]), float(k["longitude"])]
    out["kalsnava_mean_diff"] = {col: round(float(kal[f"diff_{col}"].mean()), 3) for col in cmp_cols + ["cwb_mm", "cwb_z"]}

    # Silava 2023 (public flight onset 20 April)
    if c.check_date is not None:
        y, doy = c.check_date.year, c.check_date.timetuple().tm_yday
        g = pin[pin["year"] == y]
        out["silava"] = {"public_date": str(c.check_date), "public_doy": doy,
                         "kalsnava_cell_swarming_doy": float(kc.loc[y, "swarming_doy"]),
                         "kalsnava_cell_minus_public": float(kc.loc[y, "swarming_doy"] - doy),
                         "openmeteo_prototype_swarming_doy": float(om.loc[y, "swarming_doy"]),
                         "latvia_swarming_doy_p10_median_p90": [q(g["swarming_doy"], 10), float(g["swarming_doy"].median()),
                                                                q(g["swarming_doy"], 90)],
                         "latvia_share_cells_swarming_by_public_date": round(float((g["swarming_doy"] <= doy).mean()), 3),
                         "kalsnava_cell_phenips_clim_doy": float(kc.loc[y, "phenips_clim_swarming_doy"])}

    # south-west -> north-east gradient of the swarming day (expected earlier in the SW; only reported)
    sw = []
    for y, g in pin.groupby("year"):
        s = ((g["longitude"] - g["longitude"].mean()) * np.cos(np.radians(57.0))
             + (g["latitude"] - g["latitude"].mean())) / np.sqrt(2) * 111.2      # km along the SW -> NE diagonal
        ok = g["swarming_doy"].notna()
        slope = float(np.polyfit(s[ok], g.loc[ok, "swarming_doy"], 1)[0] * 100) if ok.sum() > 2 else np.nan
        lo_, hi_ = s.quantile(1 / 3), s.quantile(2 / 3)
        sw.append({"year": y, "slope_days_per_100km_towards_NE": round(slope, 2),
                   "swarming_doy_mean_SW_third": round(float(g.loc[s <= lo_, "swarming_doy"].mean()), 2),
                   "swarming_doy_mean_NE_third": round(float(g.loc[s >= hi_, "swarming_doy"].mean()), 2),
                   "lon_corr": round(float(g["swarming_doy"].corr(g["longitude"])), 3),
                   "lat_corr": round(float(g["swarming_doy"].corr(g["latitude"])), 3)})
    swt = pd.DataFrame(sw)
    swt["NE_minus_SW_days"] = (swt["swarming_doy_mean_NE_third"] - swt["swarming_doy_mean_SW_third"]).round(2)
    swt.to_csv(tdir / "lv_swarming_sw_ne.csv", index=False)
    out["sw_ne"] = swt[["year", "NE_minus_SW_days", "slope_days_per_100km_towards_NE"]].to_dict(orient="records")

    # 2018 drought sign check
    z18 = win[win["year"] == 2018]["cwb_z"]
    out["check_2018"] = {"cells": int(z18.notna().sum()), "share_z_negative": round(float((z18 < 0).mean()), 3),
                         "mean_z": round(float(z18.mean()), 3)}
    (tdir / "lv_checks.json").write_text(json.dumps(out, indent=1, ensure_ascii=False, default=str), encoding="utf-8")
    typer.echo(json.dumps(out, indent=1, ensure_ascii=False, default=str))
    if not out["check_2018"]["share_z_negative"] > 0.5:
        typer.echo("STOP: 2018 water balance anomaly is not negative in most of Latvia (user 2026-11-04)")
        raise typer.Exit(4)

    # maps (cells touching Latvia)
    yrs = list(range(c.years[0], c.years[1] + 1))
    mp, mw = (x[x["touch_lv"]].rename(columns={"latitude": "lat", "longitude": "lon"}) for x in (ph, wb))
    mp = mp[mp["year"].isin(yrs)]                     # maps: `years` only (pheno_extra_years are in the tables)
    kw_ = {"step": 0.1, "marked": tuple(incomplete)}
    figs = {
        "swarming": viz.climate_maps(lv, mp, "swarming_doy", yrs, "RITY-2 izlidošanas diena (DOY), ERA5-Land 0,1°",
                                     fdir / "rm4_lv_era5land_izlidosana.png", cmap="viridis_r", **kw_),
        "tsum_F1": viz.climate_maps(lv, mp, "tsum_F1", yrs, "Relatīvā termālā summa Tsum_F1 (AVG, ERA5-Land tieši)",
                                    fdir / "rm4_lv_era5land_tsum_f1.png", cmap="YlOrRd", **kw_),
        "tsum_F2": viz.climate_maps(lv, mp, "tsum_F2", yrs, "Relatīvā termālā summa Tsum_F2 (AVG, ERA5-Land tieši)",
                                    fdir / "rm4_lv_era5land_tsum_f2.png", cmap="YlOrRd", **kw_),
        "generations": viz.climate_maps(lv, mp, "n_filial", yrs, "Paaudzes (AVG, ERA5-Land tieši)",
                                        fdir / "rm4_lv_era5land_paaudzes.png", cmap="YlOrRd", discrete=[0, 1, 2, 3], **kw_),
        "generations_inca": viz.climate_maps(lv, mp, "n_filial_inca", yrs, "Paaudzes (AVG, INCA (1)–(3))",
                                             fdir / "rm4_lv_era5land_paaudzes_inca.png", cmap="YlOrRd",
                                             discrete=[0, 1, 2, 3], **kw_),
        "cwb_z": viz.climate_maps(lv, mw, "cwb_z", sorted(int(y) for y in mw["year"].unique()),
                                  "Standartizēta ūdens bilances anomālija z (P − ET0, IV–IX; bāze 1991–2020)",
                                  fdir / "rm4_lv_era5land_udens_bilance.png", cmap="RdBu", vmin=-2.5, vmax=2.5,
                                  ncol=6, step=0.1, marked=()),          # IV-IX 2026 is complete: no '*'
    }
    for n, f in figs.items():
        typer.echo(f"{n}: {f}")
    _metadata(cfg, "cds_latvia_report", {"cells_in_latvia": out["cells_in_latvia"], "incomplete_years": incomplete})


@app.command("drought-compare")
def drought_compare(config: Path = ConfigArg):
    """Drought comparison after stage 4 (user 2026-11-04; DESCRIPTIVE): national damage series (CSP MEB012, EFDA
    classes 1 / 3, LVM 620) and the regional LVM 620 panel vs the ERA5-Land water balance anomaly and RITY-2 thermal
    sums at lags t, t-1, t-2, t-1 + t-2 (Spearman, permutation p, block bootstrap CI, n in every row); event table
    (2002 / 2006 / 2018 / 2023) and the 2023 eastern drought by region. Reads existing outputs only."""
    from shapely.geometry import Point as SPoint

    from . import drought as D
    from . import lvm as LV
    from . import viz
    from .describe import read_csp
    from .efda import country_regions

    cfg = load_config(config)
    d = cfg.drought
    if d is None:
        raise typer.BadParameter("config has no `drought` section")
    tdir, fdir = cfg.run_dir / "tables", cfg.run_dir / "figures"
    tdir.mkdir(parents=True, exist_ok=True)
    fdir.mkdir(parents=True, exist_ok=True)
    y0, y1 = d.damage_years

    # --- climate features (stage 4) ------------------------------------------------------------------------------
    wb = pd.read_csv(d.climate_dir / "tables" / "lv_water_balance_years.csv").set_index("year")
    ry = pd.read_csv(d.climate_dir / "tables" / "lv_rity2_years.csv").set_index("year")
    nat = pd.DataFrame({"cwb_z": wb["cwb_z_mean"], "tsum_F1": ry["tsum_F1_mean"], "tsum_F2": ry["tsum_F2_mean"]})
    feats = ["cwb_z", "tsum_F1", "tsum_F2"]
    regions = country_regions(cfg.boundaries).to_crs(4326)
    wc = pd.read_csv(d.climate_dir / "latvia" / "water_balance_cells.csv")
    pc = pd.read_csv(d.climate_dir / "latvia" / "rity2_cells.csv")
    cells = wc[["latitude", "longitude"]].drop_duplicates().reset_index(drop=True)
    pts = [SPoint(lo, la) for la, lo in zip(cells["latitude"], cells["longitude"])]
    cells["region"] = [next((r.NAME_LATN for r in regions.itertuples() if r.geometry.contains(p)), None) for p in pts]
    cells = cells.dropna(subset=["region"])
    reg_feat = (wc.merge(cells, on=["latitude", "longitude"]).groupby(["region", "year"])["cwb_z"].mean().to_frame()
                .join(pc.merge(cells, on=["latitude", "longitude"]).groupby(["region", "year"])[["tsum_F1", "tsum_F2"]]
                      .mean(), how="left"))
    reg_feat.reset_index().round(4).to_csv(tdir / "drought_region_features.csv", index=False)
    nat.round(4).to_csv(tdir / "drought_national_features.csv")

    # --- damage series (existing tables) -------------------------------------------------------------------------
    meb = read_csp(cfg.stats.meb012, 2)
    meb = meb[meb["Meža īpašuma forma"] == "Pavisam"]

    def csp(kind, ind):
        m = meb[(meb["Meža bojājumi"] == kind) & (meb["indicator"] == ind)]
        return m.set_index("year")["value"].astype(float)

    m3, ha = "Bojājumu rezultātā izcirstais apjoms, tūkst. m³", "Bojā aizgājušās audzes, ha"
    ef = pd.read_csv(d.efda_counts)
    ef = ef[(ef["version"] == d.efda_version) & (ef["region_name"] != "outside")]
    efy = ef.groupby(["agent", "year"])["px"].sum().unstack("agent") * viz.PX_HA
    la = pd.read_csv(d.lvm_annual).set_index("year")
    la = la[(la.index >= y0) & (la.index <= y1)]
    damage = {
        "CSP MEB012 stumbra kaitēkļi, izcirsts tūkst. m3": csp("..kaitēkļu izraisīti stumbru bojājumi", m3),
        "CSP MEB012 stumbra kaitēkļi, bojā gājušas audzes ha": csp("..kaitēkļu izraisīti stumbru bojājumi", ha),
        "CSP MEB012 vējgāzes (kontrole), izcirsts tūkst. m3": csp("Vējgāzes, snieglauzes", m3),
        "EFDA v3.0 klase 1, ha": efy["wind_bark_beetle"],
        "EFDA v3.0 klase 3 (cirte), ha": efy["harvest"],
        "LVM 620, ha": la["lvm_ha"],
        "LVM 620, poligoni": la["lvm_n"].astype(float),
    }
    pd.DataFrame(damage).round(2).to_csv(tdir / "drought_national_damage.csv")

    # --- 1. national lags ----------------------------------------------------------------------------------------
    lf = D.lagged(nat, feats)
    lt = D.lag_table(damage, lf, d.n_perm, d.n_boot, d.seed, d.min_n_ci)
    lt.round(3).to_csv(tdir / "drought_national_lags.csv", index=False)

    # --- 2. regional panel (LVM 620 per 1000 ha LVM land) + 0.1 deg sparsity ----------------------------------------
    lr = pd.read_csv(d.lvm_regions).set_index("NAME_LATN")
    yrs = [c for c in lr.columns if c.isdigit() and y0 <= int(c) <= y1]
    dens = (lr[yrs].div(lr["lvm_land_ha"], axis=0) * 1000).stack().rename("lvm_620_ha_per_1000ha").reset_index()
    dens.columns = ["region", "year", "lvm_620_ha_per_1000ha"]
    dens["year"] = dens["year"].astype(int)
    rl = pd.concat({r: D.lagged(g.droplevel("region"), feats) for r, g in reg_feat.groupby(level="region")},
                   names=["region", "year"]).reset_index()
    panel = dens.merge(rl, on=["region", "year"], how="left")
    panel.round(4).to_csv(tdir / "drought_regional_panel_data.csv", index=False)
    prow = []
    for col in [c for c in rl.columns if "|" in c]:
        s = D.panel_stats(panel, "lvm_620_ha_per_1000ha", col, d.n_perm, d.n_boot, d.seed)
        f, lag = col.split("|")
        prow.append({"feature": f, "lag": lag} | {k: v for k, v in s.items() if k != "feature"})
    pd.DataFrame(prow).round(3).to_csv(tdir / "drought_regional_panel.csv", index=False)
    sparse = None
    if d.lvm_cells and cfg.lvm is not None:
        g = LV.load_damage(cfg.lvm)
        g = g[(g["subtype"] == cfg.lvm.stem_pest) & ~g["empty"] & g["year"].between(y0, y1)].to_crs(4326)
        rp = g.geometry.representative_point()
        key = pd.DataFrame({"year": g["year"].astype(int).to_numpy(),
                            "latitude": np.round(np.round(rp.y.to_numpy() / 0.1) * 0.1, 1),
                            "longitude": np.round(np.round(rp.x.to_numpy() / 0.1) * 0.1, 1)})
        key = key.merge(cells[["latitude", "longitude"]], on=["latitude", "longitude"])
        per = key.groupby(["year", "latitude", "longitude"]).size()
        sparse = pd.DataFrame({"polygons": key.groupby("year").size(),
                               "cells_with_polygon": per.groupby("year").size(),
                               "cells_in_latvia": len(cells),
                               "median_polygons_per_nonempty_cell": per.groupby("year").median()})
        sparse["share_cells_with_polygon"] = (sparse["cells_with_polygon"] / len(cells)).round(3)
        sparse.to_csv(tdir / "drought_lvm_cells_sparsity.csv")

    # --- 3. events -------------------------------------------------------------------------------------------------
    ev = D.event_table({**damage, "cwb_z (Latvijas vid.)": nat["cwb_z"]}, d.events)
    ev.round(3).to_csv(tdir / "drought_events_national.csv", index=False)
    m11 = read_csp(cfg.stats.meb011_owner, 3)
    m11 = m11[(m11["Meža bojājumi"] == "..kaitēkļu izraisīti stumbru bojājumi") & (m11["Meža īpašuma forma"] == "Pavisam")
              & m11["Teritoriālā vienība"].isin(list(LV.MEB011_REGIONS))]
    m11 = m11.assign(region=m11["Teritoriālā vienība"].map(LV.MEB011_REGIONS))
    e23 = reg_feat["cwb_z"].unstack("year")[[2022, 2023, 2024]].add_prefix("cwb_z_")
    e23 = e23.join(dens.pivot(index="region", columns="year", values="lvm_620_ha_per_1000ha")[[2022, 2023, 2024]]
                   .add_prefix("lvm620_ha_per_1000ha_"))
    for ind, tag in ((ha, "meb011_dead_ha"), (m3, "meb011_km3")):
        e23 = e23.join(m11[m11["indicator"] == ind].pivot(index="region", columns="year", values="value")
                       .add_prefix(f"{tag}_"))
    e23["lvm620_ratio_2024_2022"] = e23["lvm620_ha_per_1000ha_2024"] / e23["lvm620_ha_per_1000ha_2022"]
    e23["meb011_dead_ha_ratio_2024_2022"] = e23["meb011_dead_ha_2024"] / e23["meb011_dead_ha_2022"]
    e23["meb011_dead_ha_ratio_2025_2022"] = e23["meb011_dead_ha_2025"] / e23["meb011_dead_ha_2022"]
    e23["region_area_ha"] = regions.set_index("NAME_LATN").to_crs(3035).area.reindex(e23.index) / 1e4
    e23.round(3).to_csv(tdir / "drought_event_2023_regions.csv")

    # --- figures ---------------------------------------------------------------------------------------------------
    figs = {"series": viz.drought_series(nat, damage, cfg.storms, fdir / "rm4b_sausums_gadi.png"),
            "regions": viz.drought_regions(reg_feat.reset_index(), dens, (y0, y1), fdir / "rm4b_sausums_regioni.png")}
    out = {"national_rows": len(lt), "regional_rows": len(prow),
           "sparsity": None if sparse is None else sparse[["polygons", "cells_with_polygon"]].to_dict()}
    typer.echo(json.dumps(out, indent=1, default=str, ensure_ascii=False))
    for n, f in figs.items():
        typer.echo(f"{n}: {f}")
    _metadata(cfg, "drought_compare", {"inputs": {k: str(v) for k, v in d.model_dump().items() if "Path" in type(v).__name__},
                                       "n_perm": d.n_perm, "n_boot": d.n_boot, "seed": d.seed})


@app.command("features-pilot")
def features_pilot(config: Path = ConfigArg):
    """Stage 6a (user 2026-11-04): pilot block training table (cell x year, LVM 620 labels, features <= t-1),
    leakage record (years used per feature and year), descriptive statistics (no model), time / memory."""
    import xarray as xr

    from . import features as F
    from . import features_io as FIO
    from . import viz

    cfg = load_config(config)
    if cfg.features is None:
        raise typer.BadParameter("config has no `features` section")
    tdir, fdir = cfg.run_dir / "tables", cfg.run_dir / "figures"
    tdir.mkdir(parents=True, exist_ok=True)
    fdir.mkdir(parents=True, exist_ok=True)
    tab, info = FIO.training_table(cfg)
    used = info.pop("years_used")
    lk = pd.DataFrame([{"year": t, "feature": k, "years": " ".join(map(str, v)), "max_offset": max(v) - t,
                        "min_offset": min(v) - t} for t, fu in used.items() for k, v in fu.items()])
    lk.to_csv(tdir / "pilot_leakage_years_used.csv", index=False)
    if (lk["max_offset"] >= 0).any():
        raise typer.Exit(5)
    ds = xr.Dataset({c: ("row", tab[c].to_numpy()) for c in tab.columns if c != "source"},
                    attrs={"source": cfg.features.source, "block_3059": str(cfg.features.block_3059),
                           "schema": "cell_id (EFDA v3.0 grid row * width + col), year, label, source, confidence"})
    enc = {c: {"zlib": True, "complevel": 4} for c in ds.data_vars}
    ds.to_netcdf(tdir / "training_pilot.nc", engine="h5netcdf", encoding=enc)
    feats = [c for c in tab.columns if c not in ("cell_id", "year", "label", "confidence", "source", "in_set", "hrl_after_t")]
    py, dist = F.describe(tab, feats)
    py.to_csv(tdir / "pilot_positives_by_year.csv", index=False)
    dist.round(4).to_csv(tdir / "pilot_feature_distributions.csv", index=False)
    byyear = []
    for t, g in tab[tab["in_set"] == 1].groupby("year"):
        _, d = F.describe(g, ["p620_dist_t1", "p620_ha2k_t1", "p620_dist_t23", "cut_dist_t13", "cwb_z_t1", "tsum_F1_t1"])
        byyear.append(d.assign(year=t))
    pd.concat(byyear).round(4).to_csv(tdir / "pilot_feature_distributions_by_year.csv", index=False)
    show = [("p620_dist_t1", "LVM 620 t−1: attālums, m", False), ("p620_ha2k_t1", "LVM 620 t−1: ha 2 km", True),
            ("p620_dist_t23", "LVM 620 t−2..t−3: attālums, m", False), ("p620_ha500_t1", "LVM 620 t−1: ha 500 m", True),
            ("efda1_dist_t1", "EFDA klase 1 t−1: attālums, m (jutīgums)", False),
            ("cut_dist_t13", "EFDA cirte t−1..t−3: attālums, m", False),
            ("hrl_conifer_share_500m", "HRL 2018 skujkoku daļa 500 m", False), ("chm_p90", "CHMv2 p90, m (t ≥ 2020)", False),
            ("cwb_z_t1", "cwb_z t−1", False), ("cwb_z_t12", "cwb_z t−1 + t−2", False), ("tsum_F1_t1", "Tsum_F1 t−1", False),
            ("years_since_dist", "gadi kopš EFDA traucējuma (99: nav)", False)]
    figs = {"overview": viz.pilot_overview(py, fdir / "rm6a_pilots_pozitivie.png"),
            "features": viz.pilot_features(tab, show, fdir / "rm6a_pilots_pazimes.png")}
    info |= {"rows": len(tab), "rows_in_set": int(tab["in_set"].sum()), "positives": int(tab["label"].sum()),
             "positives_in_set": int(tab.loc[tab["in_set"] == 1, "label"].sum()),
             "file_mb": round((tdir / "training_pilot.nc").stat().st_size / 2 ** 20, 1)}
    (tdir / "pilot_info.json").write_text(json.dumps(info, indent=1, default=str), encoding="utf-8")
    typer.echo(json.dumps(info, indent=1, default=str))
    typer.echo(py.to_string(index=False))
    for n, f in figs.items():
        typer.echo(f"{n}: {f}")
    _metadata(cfg, "features_pilot", {"block_3059": cfg.features.block_3059, "years": cfg.features.years,
                                      "chm_tiles": info["chm"].get("tiles")})


@app.command("picea-fetch")
def picea_fetch(config: Path = ConfigArg, margin_m: float = typer.Option(6000.0, help="around Latvia (3035)")):
    """Picea abies probability (Bonannella et al. 2022, Zenodo 6961187 v3, CC BY 4.0), periods of
    `features.picea_periods`: windows over Latvia + margin read from the Europe-wide COGs (HTTP range, no full
    file) into `features.picea_dir` (user 2026-11-05: pilot block, all of Latvia only if < 1 GB)."""
    from . import features_io as FIO
    from .efda import country_regions

    cfg = load_config(config)
    x0, y0, x1, y1 = country_regions(cfg.boundaries).total_bounds
    b = (x0 - margin_m, y0 - margin_m, x1 + margin_m, y1 + margin_m)
    info = FIO.picea_fetch(cfg, b)
    tdir = cfg.run_dir / "tables"
    tdir.mkdir(parents=True, exist_ok=True)
    (tdir / "picea_fetch.json").write_text(json.dumps({"bounds_3035": b, "files": info}, indent=1), encoding="utf-8")
    typer.echo(json.dumps(info, indent=1))
    _metadata(cfg, "picea_fetch", {"bounds_3035": b, "files": info})


@app.command("features-latvia")
def features_latvia(config: Path = ConfigArg, limit: int = typer.Option(0, help="process at most N new blocks")):
    """Stage 6b (user 2026-11-05; run on the server): feature table for LVM land in all of Latvia, WITHOUT CHMv2.
    20 km blocks (`FIO.latvia_blocks`), one file per block <run_dir>/blocks/block_<x0>_<y0>.nc with one group per
    year (y2013 ...); blocks already written are skipped (resume). Log: <run_dir>/logs/features_latvia.jsonl
    (time, rows, positives, traced peak memory, process max RSS). Exit 5 on any feature reading a year >= t."""
    import time
    import tracemalloc

    import xarray as xr

    from . import features_io as FIO

    try:
        import resource                                     # Linux / server only
    except ImportError:
        resource = None
    cfg = load_config(config)
    fc = cfg.features
    if fc.chm:
        raise typer.BadParameter("features-latvia runs without CHMv2 (user 2026-11-05): set features.chm: false")
    bdir, ldir, tdir = cfg.run_dir / "blocks", cfg.run_dir / "logs", cfg.run_dir / "tables"
    for d in (bdir, ldir, tdir):
        d.mkdir(parents=True, exist_ok=True)
    blocks = FIO.latvia_blocks(cfg)
    pd.DataFrame(blocks, columns=["x0", "y0", "x1", "y1"]).to_csv(tdir / "latvia_blocks.csv", index=False)
    climate = FIO.climate_table(fc.climate_dir)
    log = ldir / "features_latvia.jsonl"
    done = 0
    typer.echo(f"{len(blocks)} blocks; {sum((bdir / f'block_{int(b[0])}_{int(b[1])}.nc').exists() for b in blocks)} done")
    for k, b in enumerate(blocks):
        out = bdir / f"block_{int(b[0])}_{int(b[1])}.nc"
        if out.exists():
            continue
        if limit and done >= limit:
            break
        t0 = time.time()
        tracemalloc.start()
        bc = cfg.model_copy(update={"features": fc.model_copy(update={"block_3059": list(b)})})
        inp, ctx, chm, _ = FIO.block_context(bc, climate)
        t_in = time.time() - t0
        tmp = out.with_suffix(".part")
        tmp.unlink(missing_ok=True)
        rows = pos = pos_set = 0
        max_off = -99
        for i, t in enumerate(range(fc.years[0], fc.years[1] + 1)):
            tab, used = FIO.year_rows(bc, inp, ctx, chm, t)
            max_off = max(max_off, max(max(v) - t for v in used.values()))
            if max_off >= 0:
                typer.echo(f"STOP: leakage in block {b}, year {t}: {used}")
                raise typer.Exit(5)
            ds = xr.Dataset({c: ("row", tab[c].to_numpy()) for c in tab.columns if c != "source"},
                            attrs={"source": fc.source, "block_3059": str(list(b)), "year": t})
            ds.to_netcdf(tmp, group=f"y{t}", mode="w" if i == 0 else "a", engine="h5netcdf",
                         encoding={c: {"zlib": True, "complevel": 4} for c in ds.data_vars})
            rows += len(tab)
            pos += int(tab["label"].sum())
            pos_set += int(tab.loc[tab["in_set"] == 1, "label"].sum())
            del tab, ds
        tmp.replace(out)
        _, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        rec = {"time_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"), "k": k, "n_blocks": len(blocks),
               "block_3059": list(b), "cells": int((inp["inner"] & inp["forest"] & inp["lvm_land"]).sum()),
               "rows": rows, "positives": pos, "positives_in_set": pos_set, "polygons_620_in_window": inp["n_polygons"],
               "max_offset": max_off, "seconds_inputs": round(t_in, 1), "seconds_total": round(time.time() - t0, 1),
               "peak_traced_mb": round(peak / 2 ** 20, 1),
               "max_rss_mb": round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1) if resource else None,
               "file_mb": round(out.stat().st_size / 2 ** 20, 2)}
        with log.open("a", encoding="utf-8") as f:
            f.write(json.dumps(rec) + "\n")
        typer.echo(json.dumps(rec))
        done += 1
        del inp, ctx
    n_done = sum((bdir / f"block_{int(b[0])}_{int(b[1])}.nc").exists() for b in blocks)
    typer.echo(f"blocks done: {n_done} / {len(blocks)}")
    _metadata(cfg, "features_latvia", {"blocks": len(blocks), "done": n_done, "chm": False, "years": fc.years})


@app.command("chm-latvia")
def chm_latvia(config: Path = ConfigArg, limit: int = typer.Option(0, help="process at most N new blocks"),
               min_free_gb: float = typer.Option(5.0, help="stop when less disk is free")):
    """Stage 7b (user 2026-11-09; run on the server in tmux): CHMv2 30 m aggregates (mean, p90, share > 5 m) for the
    analysis-set cells (inner block AND EFDA forest AND LVM land) of every 20 km Latvia block. Only the 30 m values
    are kept (<run_dir>/chm/chm_<x0>_<y0>.nc: cell_id, chm_mean, chm_p90, chm_gt5); CHMv2 tiles are read as COG
    windows and never stored. Resumable per block; log <run_dir>/logs/chm_latvia.jsonl. Stops when free disk
    < `min_free_gb`."""
    import shutil
    import time

    import xarray as xr

    from . import features_io as FIO

    cfg = load_config(config)
    fc = cfg.features
    cdir, ldir = cfg.run_dir / "chm", cfg.run_dir / "logs"
    for d in (cdir, ldir):
        d.mkdir(parents=True, exist_ok=True)
    blocks = FIO.latvia_blocks(cfg)
    log = ldir / "chm_latvia.jsonl"
    done = 0
    typer.echo(f"{len(blocks)} blocks; {sum((cdir / f'chm_{int(b[0])}_{int(b[1])}.nc').exists() for b in blocks)} done")
    for k, b in enumerate(blocks):
        out = cdir / f"chm_{int(b[0])}_{int(b[1])}.nc"
        if out.exists():
            continue
        if limit and done >= limit:
            break
        free = shutil.disk_usage(cdir).free / 2 ** 30
        if free < min_free_gb:
            typer.echo(f"STOP: free disk {free:.1f} GB < {min_free_gb} GB")
            raise typer.Exit(6)
        t0 = time.time()
        bc = cfg.model_copy(update={"features": fc.model_copy(update={"block_3059": list(b)})})
        inp = FIO.block_inputs(bc, tuple(fc.years))
        idx = np.nonzero(inp["inner"] & inp["forest"] & inp["lvm_land"])
        agg, info = FIO.chm_layers(bc, inp)
        ds = xr.Dataset({"cell_id": ("row", inp["cell_id"][idx])} | {c: ("row", v[idx]) for c, v in agg.items()},
                        attrs={"block_3059": str(list(b)), "tiles": ",".join(info["tiles"]), "source": "CHMv2 (Meta/WRI)"})
        tmp = out.with_suffix(".part")
        tmp.unlink(missing_ok=True)
        ds.to_netcdf(tmp, engine="h5netcdf", encoding={c: {"zlib": True, "complevel": 4} for c in ds.data_vars})
        tmp.replace(out)
        v = agg["chm_mean"][idx]
        rec = {"time_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"), "k": k, "n_blocks": len(blocks),
               "block_3059": list(b), "cells": int(len(idx[0])), "cells_chm_nan": int(np.isnan(v).sum()),
               "tiles": info["tiles"], "missing_tiles": info.get("missing_tiles", []), "coverage_bbox": round(info["coverage"], 4), "seconds_read": info["seconds"],
               "seconds_total": round(time.time() - t0, 1), "file_mb": round(out.stat().st_size / 2 ** 20, 2),
               "free_gb": round(free, 1)}
        with log.open("a", encoding="utf-8") as f:
            f.write(json.dumps(rec) + "\n")
        typer.echo(json.dumps(rec))
        done += 1
        del inp, agg, ds
    n_done = sum((cdir / f"chm_{int(b[0])}_{int(b[1])}.nc").exists() for b in blocks)
    typer.echo(f"blocks done: {n_done} / {len(blocks)}")
    _metadata(cfg, "chm_latvia", {"blocks": len(blocks), "done": n_done})


@app.command("latvia-sample")
def latvia_sample(config: Path = ConfigArg):
    """Stage 7b (user 2026-11-09; PLANS 2.25): weighted sample of the 6b Latvia feature table, read from the READ-ONLY
    copy `models.blocks_dir`. Per block x year x stratum (LVM 620 polygon in the same cell in t-1: p620_dist_t1 = 0
    / > 0), analysis set in_set = 1: all positives + min(N, max(ratio x positives, floor)) negatives, weight N / n.
    Adds block index k (FIO.latvia_blocks order) and NUTS 2024 region. Writes <run_dir>/tables/sample_7b.nc,
    rm7b_sample_counts.csv (block x year) and rm7b_excluded_positives.csv (year)."""
    import time
    import tracemalloc

    import xarray as xr

    from . import features_io as FIO
    from . import models as M
    from .efda import country_regions, layer, region_raster

    cfg = load_config(config)
    mc = cfg.models
    tdir = cfg.run_dir / "tables"
    tdir.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    tracemalloc.start()
    blocks = FIO.latvia_blocks(cfg)
    regions = country_regions(cfg.boundaries)
    with rasterio.open(layer(cfg.efda.main, "agent")) as src:
        reg = region_raster(regions, src).ravel()
    reg_names = dict(enumerate(["-"] + regions["NAME_LATN"].tolist()))
    cols = (["cell_id", "year", "label", "in_set"] + M.PRESSURE + M.STAND7B + M.CLIMATE + M.PHENO7B)
    rng = np.random.default_rng(mc.seed)
    parts, counts = [], []
    for k, b in enumerate(blocks):
        f = Path(mc.blocks_dir) / f"block_{int(b[0])}_{int(b[1])}.nc"
        for t in range(cfg.features.years[0], cfg.features.years[1] + 1):
            with xr.open_dataset(f, group=f"y{t}", engine="h5netcdf") as ds:
                g = ds[cols].to_dataframe().reset_index(drop=True)
            g = g[g["in_set"] == 1].drop(columns="in_set")
            g["same_t1"] = (g["p620_dist_t1"] == 0).astype(np.uint8)
            rec = {"k": k, "year": t, "cells_in_set": len(g), "pos_in_set": int(g["label"].sum()),
                   "cells_same_t1": int(g["same_t1"].sum()), "pos_same_t1": int(g.loc[g["same_t1"] == 1, "label"].sum())}
            for st, gs in g.groupby("same_t1"):
                smp = M.sample_stratum(gs, mc.neg_ratio, mc.neg_floor, rng)
                smp["block"] = np.int16(k)
                smp["region"] = reg[smp["cell_id"].to_numpy(np.int64)].astype(np.uint8)
                parts.append(smp)
                rec[f"sampled_s{st}"] = len(smp)
            counts.append(rec)
        if k % 20 == 0:
            typer.echo(f"block {k}/{len(blocks)}: {sum(len(x) for x in parts):,} rows, {time.time() - t0:.0f} s")
    d = pd.concat(parts, ignore_index=True)
    del parts
    for c in d.columns:
        if d[c].dtype == np.float64:
            d[c] = d[c].astype(np.float32)
    out = tdir / "sample_7b.nc"
    ds = xr.Dataset({c: ("row", d[c].to_numpy()) for c in d.columns},
                    attrs={"source": str(mc.blocks_dir), "neg_ratio": mc.neg_ratio, "neg_floor": mc.neg_floor,
                           "seed": mc.seed, "regions": json.dumps(reg_names, ensure_ascii=False)})
    ds.to_netcdf(out, engine="h5netcdf", encoding={c: {"zlib": True, "complevel": 4} for c in ds.data_vars})
    cnt = pd.DataFrame(counts)
    cnt.to_csv(tdir / "rm7b_sample_counts.csv", index=False)
    ex = cnt.groupby("year")[["cells_in_set", "pos_in_set", "cells_same_t1", "pos_same_t1"]].sum().reset_index()
    ex["pos_excluded_share"] = (ex["pos_same_t1"] / ex["pos_in_set"]).round(4)
    ex.to_csv(tdir / "rm7b_excluded_positives.csv", index=False)
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    info = {"rows": len(d), "positives": int(d["label"].sum()), "mem_df_mb": round(d.memory_usage(deep=True).sum() / 2 ** 20),
            "peak_traced_mb": round(peak / 2 ** 20), "file_mb": round(out.stat().st_size / 2 ** 20, 1),
            "seconds": round(time.time() - t0)}
    typer.echo(json.dumps(info))
    typer.echo(ex.to_string(index=False))
    _metadata(cfg, "latvia_sample", info)


@app.command("models-latvia")
def models_latvia(config: Path = ConfigArg,
                  part: str = typer.Option("main", help="main (time, labels, sensitivities, regions) | spatial | bchm | bchm_clean"),
                  n_jobs: int = typer.Option(6, help="parallel bootstrap evaluations"),
                  years: str = typer.Option("", help="subset of test years, e.g. 2024 (smoke test)"),
                  n_boot: int = typer.Option(0, help="override n_boot (smoke test only)"),
                  resume: bool = typer.Option(False, help="keep finished (labels, year) from the saved tables and skip them")):
    """Stage 7b (user 2026-11-09; PLANS 2.25, pre-registered): Latvia model on the weighted sample (latvia-sample).
    part=main: baselines (random, -distance t-1, -distance t-2..3, strong LR), HGB A_mono / B_mono / C_mono with
    monotone pressure constraints, sensitivities (equal year weight, relative pressure, C + phenology; labels without
    the same-cell exclusion), expanding window t = 2019..2024, per-year metrics for all cells and new foci with
    cluster-bootstrap CI over the 20 km blocks, paired differences, permutation importance (C_mono), regions.
    part=spatial: the main models with 205 blocks in 5 random groups (model from other groups only).
    part=bchm: B_mono vs B_chm_mono once CHMv2 (chm-latvia) is finished. Tables are rewritten after every test year.
    part=bchm_clean (stage 7c, PLANS 2.26): LR, B_mono, B_chm_mono (7b reference) and B_chm_clean_mono = B + CHMv2
    only in rows where the latest image date of the cell (chm-dates) is in a year < row year; tables rm7c_*."""
    import time

    import xarray as xr
    from joblib import Parallel, delayed
    from sklearn.inspection import permutation_importance

    from . import chm_dates as CD
    from . import lvm as LV
    from . import models as M
    from . import viz

    cfg = load_config(config)
    mc = cfg.models
    tdir, fdir = cfg.run_dir / "tables", cfg.run_dir / "figures"
    fdir.mkdir(parents=True, exist_ok=True)
    nb = n_boot or mc.n_boot
    t_start = time.time()
    tdir.mkdir(parents=True, exist_ok=True)
    with xr.open_dataset(mc.sample or tdir / "sample_7b.nc", engine="h5netcdf") as ds:
        d = ds.to_dataframe().reset_index(drop=True)
        reg_names = {int(k): v for k, v in json.loads(ds.attrs["regions"]).items()}
    d["new"] = d["p620_dist_t1"] > mc.new_focus_m
    folds = M.group_folds(d["block"].to_numpy(), mc.n_folds, mc.seed)
    d["fold"] = d["block"].map(folds)
    ann = LV.annual(LV.load_damage(cfg.lvm), cfg.lvm)
    totals = {int(k): float(v) for k, v in ann[ann["subtype"] == cfg.lvm.stem_pest].set_index("year")["ha"].items()}
    test_years = [int(y) for y in years.split(",")] if years else list(range(mc.test_years[0], mc.test_years[1] + 1))
    subsets = {"visi": None, "jaunie": "new"}
    tag = {"main": "", "spatial": "_telpa", "bchm": "_bchm", "bchm_clean": "_bchm_clean"}[part]
    pre = "rm7c" if part == "bchm_clean" else "rm7b"
    acc = {k: [] for k in ("metrics", "paired", "perm", "regions", "sizes")}
    main_pairs = [("LR", "A_mono"), ("LR", "B_mono"), ("LR", "C_mono"), ("B_mono", "C_mono"), ("A_mono", "B_mono")]

    def mask(test, col):
        return np.ones(len(test), bool) if col is None else test[col].to_numpy()

    def run_evals(tasks, t):
        """tasks: (keys dict, kind, payload); kind 'ev' -> M.evaluate, 'pd' -> M.paired_diff; run in parallel."""
        def one(kind, y, a, b, g, w):
            return M.evaluate(y, a, g, nb, mc.seed + t, w) if kind == "ev" else M.paired_diff(y, a, b, g, nb, mc.seed + t, w=w)
        res = Parallel(n_jobs=n_jobs)(delayed(one)(k, *p) for _, k, p in tasks)
        for (keys, kind, _), r in zip(tasks, res):
            acc["metrics" if kind == "ev" else "paired"].append(keys | r)

    def save():
        for k, v in acc.items():
            if v:
                out = tdir / f"{pre}_{k}{tag}.csv"
                pd.DataFrame(v).round(6).to_csv(out.with_suffix(".part"), index=False)
                out.with_suffix(".part").replace(out)                       # atomic: a kill never leaves half a table

    done = set()
    if resume and (tdir / f"{pre}_sizes{tag}.csv").exists():
        # sizes rows are saved together with all results of a finished year (save() runs once per year)
        for k in acc:
            f = tdir / f"{pre}_{k}{tag}.csv"
            if f.exists() and k != "regions":
                acc[k] = pd.read_csv(f).to_dict("records")
        done = {(r["labels"], int(r["year"])) for r in acc["sizes"]}
        typer.echo(f"resume: {sorted(done)} already done")

    def fit_score(v, pool, test):
        """Fit model v on `pool`, return (scores on test, fitted model, feats)."""
        if v == "LR":
            m = M.fit_lr(pool)
            return M.score_lr(m, test), m
        base = v.replace("_yw", "").replace("_rel", "")
        feats = M.VARIANTS7B[base]
        if v.endswith("_rel"):
            pool, test = M.relative_pressure(pool, totals), M.relative_pressure(test, totals)
        if v.endswith("_yw"):
            pool = pool.assign(w_yw=M.equal_year_weight(pool))
            m = M.fit_w(pool, feats, mc.hgb, mc.seed, M.MONO7B, w="w_yw")
        else:
            m = M.fit(pool, feats, mc.hgb, mc.seed, M.MONO7B)
        return M.score(m, test), m

    if part in ("bchm", "bchm_clean"):
        if mc.chm_dir is None:
            raise typer.BadParameter("models.chm_dir is not set (CHMv2 not finished / not copied)")
        chm = pd.concat([xr.open_dataset(f, engine="h5netcdf").to_dataframe() for f in sorted(Path(mc.chm_dir).glob("chm_*.nc"))])
        d = d.merge(chm.drop_duplicates("cell_id"), on="cell_id", how="left")
        for c in M.CHM:
            d.loc[d["year"] < cfg.features.chm_from_year, c] = np.nan
        test_years = [t for t in test_years if t > cfg.features.chm_from_year]
    if part == "bchm_clean":
        # PLANS 2.26: the 7b CHM columns (NaN before chm_from_year) are additionally NaN where the image year >= row year
        d = d.merge(_chm_years(mc)[["cell_id", "chm_year"]], on="cell_id", how="left")
        ok = CD.allowed(d["chm_year"].fillna(0).to_numpy(np.int64) * 10000, d["year"].to_numpy())
        for c in M.CHM:
            d[c + "_clean"] = d[c].where(ok)

    label_sets = {"main": [("izsl", True), ("bez", False)], "spatial": [("izsl", True)], "bchm": [("izsl", True)],
                  "bchm_clean": [("izsl", True)]}[part]
    for lv, exclude in label_sets:
        dl = d[d["same_t1"] == 0] if exclude else d
        if part == "main":
            models = ["LR", "A_mono", "B_mono", "C_mono"] + (["C_fen_mono", "A_mono_yw", "C_mono_yw", "A_mono_rel", "C_mono_rel"] if exclude else [])
        elif part == "spatial":
            models = ["LR", "A_mono", "B_mono", "C_mono"]
        elif part == "bchm":
            models = ["B_mono", "B_chm_mono"]
        else:
            models = ["LR", "B_mono", "B_chm_mono", "B_chm_clean_mono"]
        for t in test_years:
            if (lv, t) in done:
                continue
            t0 = time.time()
            test = dl[dl["year"] == t].reset_index(drop=True)
            pool = dl[dl["year"] < t]
            y, g, w = test["label"].to_numpy(), test["block"].to_numpy(), test["w"].to_numpy(np.float64)
            acc["sizes"].append({"labels": lv, "year": t, "train_rows": len(pool), "train_pos": int(pool["label"].sum()),
                                 "train_w": float(pool["w"].sum()), "test_rows": len(test), "test_pos": int(y.sum()),
                                 "test_w": float(w.sum()), "test_new_pos": int(test.loc[test["new"], "label"].sum()),
                                 "test_new_w": float(test.loc[test["new"], "w"].sum()), "blocks": int(test["block"].nunique())})
            scores, fitted = {}, {}
            if part in ("main", "spatial"):
                scores |= {b: M.baseline_score(test, b) for b in M.BASELINES}
            for v in models:
                if part == "spatial":
                    s_sp = np.full(len(test), np.nan)
                    for f in range(mc.n_folds):
                        tm = (test["fold"] == f).to_numpy()
                        if tm.any():
                            s_sp[tm], _ = fit_score(v, pool[pool["fold"] != f], test[tm])
                    scores[v] = s_sp
                else:
                    scores[v], fitted[v] = fit_score(v, pool, test)
            t_fit = time.time() - t0
            scheme = "laiks+telpa" if part == "spatial" else "laiks"
            tasks = []
            for v, s in scores.items():
                for sub, col in subsets.items():
                    m = mask(test, col)
                    tasks.append(({"scheme": scheme, "labels": lv, "year": t, "subset": sub, "model": v}, "ev",
                                  (y[m], s[m], None, g[m], w[m])))
            pairs = {"bchm": [("B_mono", "B_chm_mono")],
                     "bchm_clean": [("LR", "B_chm_clean_mono"), ("B_mono", "B_chm_clean_mono")]}.get(part, main_pairs)
            for a, b in pairs:
                for sub, col in subsets.items():
                    m = mask(test, col)
                    tasks.append(({"scheme": scheme, "labels": lv, "year": t, "subset": sub, "base": a, "model": b}, "pd",
                                  (y[m], scores[a][m], scores[b][m], g[m], w[m])))
            if part == "main" and exclude:                     # regions: descriptive, LR and C_mono
                for rc, rn in reg_names.items():
                    if rc == 0:
                        continue
                    for sub, col in subsets.items():
                        m = mask(test, col) & (test["region"].to_numpy() == rc)
                        if m.sum() and y[m].sum():
                            for v in ("LR", "C_mono"):
                                tasks.append(({"scheme": "regions", "labels": lv, "year": t, "subset": sub, "model": v,
                                               "region": rn}, "ev", (y[m], scores[v][m], None, g[m], w[m])))
            run_evals(tasks, t)
            if part == "main" and exclude:                     # permutation importance, C_mono
                mdl = fitted["C_mono"]
                for sub, col in subsets.items():
                    m = mask(test, col)
                    pi = permutation_importance(mdl, test.loc[m, mdl.feats_].to_numpy(np.float32), y[m],
                                                scoring="average_precision", n_repeats=mc.perm_repeats,
                                                random_state=mc.seed, n_jobs=1, sample_weight=w[m])
                    for i, f in enumerate(mdl.feats_):
                        acc["perm"].append({"labels": lv, "year": t, "model": "C_mono", "subset": sub, "feature": f,
                                            "importance_mean": pi.importances_mean[i], "importance_std": pi.importances_std[i]})
            save()
            typer.echo(f"{part} {lv} test {t}: fit {t_fit:.0f} s, total {time.time() - t0:.0f} s")
    met = pd.DataFrame(acc["metrics"])
    if part == "main":
        reg = met[met["scheme"] == "regions"].copy()
        reg.round(6).to_csv(tdir / "rm7b_regions.csv", index=False)
        met = met[met["scheme"] != "regions"]
        met.round(6).to_csv(tdir / "rm7b_metrics.csv", index=False)
        figs = {"metrics": viz.model_metrics(met[met["labels"] == "izsl"], fdir / "rm7b_metrikas.png", style=viz.MODEL_STYLE_7B,
                                             title="7b Latvija", ci_unit="20 km blokiem"),
                "labels": viz.model_metrics(met[met["labels"] == "bez"], fdir / "rm7b_metrikas_bez_izsl.png", style=viz.MODEL_STYLE_7B,
                                            title="7b Latvija", title_suffix=" (etiķetes bez izslēgšanas)", ci_unit="20 km blokiem"),
                "sensitivity": viz.model_metrics(met[met["labels"] == "izsl"], fdir / "rm7b_jutigums.png", style=viz.SENS_STYLE_7B,
                                                 title="7b Latvija, jutīgums", ci_unit="20 km blokiem"),
                "importance": viz.model_importance(pd.DataFrame(acc["perm"]), fdir / "rm7b_nozimigums.png", name="C_mono"),
                "regions": viz.region_metrics(reg, fdir / "rm7b_regioni.png")}
    elif part == "spatial":
        figs = {"spatial": viz.model_metrics(met, fdir / "rm7b_metrikas_telpa.png", style=viz.MODEL_STYLE_7B, title="7b Latvija",
                                             title_suffix=" (laiks + 5 bloku grupas)", ci_unit="20 km blokiem")}
    elif part == "bchm":
        figs = {"bchm": viz.model_metrics(met, fdir / "rm7b_metrikas_bchm.png", style=viz.MODEL_STYLE_7B, title="7b Latvija",
                                          title_suffix=" (B pret B + CHMv2)", ci_unit="20 km blokiem")}
    else:
        figs = {"bchm_clean": viz.model_metrics(met, fdir / "rm7c_metrikas_bchm_clean.png", style=viz.MODEL_STYLE_7C,
                                                title="7c Latvija", title_suffix=" (CHMv2 pēc attēla datuma noteikuma)", ci_unit="20 km blokiem")}
    info = {"part": part, "rows": len(d), "blocks": int(d["block"].nunique()), "test_years": test_years, "n_boot": nb,
            "seconds": round(time.time() - t_start, 1), "variants": M.VARIANTS7B, "mono": M.MONO7B, "hgb": mc.hgb,
            "seed": mc.seed, "n_folds": mc.n_folds, "new_focus_m": mc.new_focus_m, "totals_620_ha": totals}
    (tdir / f"{pre}_info{tag}.json").write_text(json.dumps(info, indent=1, default=str), encoding="utf-8")
    typer.echo(json.dumps({k: info[k] for k in ("part", "rows", "blocks", "seconds")}))
    for n, f in figs.items():
        typer.echo(f"{n}: {f}")
    _metadata(cfg, f"models_latvia_{part}", {"test_years": test_years, "n_boot": nb})


@app.command("chm-dates")
def chm_dates_cmd(config: Path = ConfigArg, limit: int = typer.Option(0, help="process at most N new blocks"),
                  n: int = typer.Option(4096, help="raster size of one z10 tile (4096 = ~5 m at 57 N)"),
                  max_mb: float = typer.Option(200.0, help="refuse a metadata file larger than this")):
    """Stage 7c (user 2026-11-12): CHMv2 imagery date per analysis cell. For every block file of `models.chm_dir`
    the cell centre and 8 points +-10 m around it are looked up in the per-tile metadata polygons (`acq_date`);
    output <run_dir>/dates/date_<x0>_<y0>.nc: cell_id, d_c (centre), d_min, d_max (int32 yyyymmdd, 0 = no polygon),
    n_unknown (points without a polygon), tile (tx * 4096 + ty of the centre). Metadata GeoJSON files are downloaded
    one by one, rasterised and DELETED; only the tile rasters are cached (<cache>/rm/chm_dates). Resumable per block
    and per tile. Then the tile table (tile x date -> cells) and the per-tile summary."""
    import time
    from collections import OrderedDict

    import requests
    import xarray as xr
    from pyproj import Transformer

    from . import chm_dates as CD
    from .efda import layer

    cfg = load_config(config)
    mc = cfg.models
    if mc.chm_dir is None:
        raise typer.BadParameter("models.chm_dir is not set")
    ddir, tdir, ldir = cfg.run_dir / "dates", cfg.run_dir / "tables", cfg.run_dir / "logs"
    rdir = cfg.cache_dir / "rm" / "chm_dates"
    for d in (ddir, tdir, ldir, rdir):
        d.mkdir(parents=True, exist_ok=True)
    log = ldir / "chm_dates.jsonl"
    with rasterio.open(layer(cfg.efda.main, "agent")) as s:
        tf, width = s.transform, s.width
    to_ll = Transformer.from_crs(3035, 4326, always_xy=True)
    sess = requests.Session()
    lru: OrderedDict = OrderedDict()

    def tile_raster(tx: int, ty: int):
        """Cached tile raster or None when the tile has no metadata file (HTTP 404)."""
        key = (tx, ty)
        if key in lru:
            lru.move_to_end(key)
            return lru[key]
        qk = CD.quadkey_of(tx, ty)
        f = rdir / f"{qk}.npz"
        if not f.exists():
            t0 = time.time()
            tmp = rdir / f"{qk}.geojson.part"
            for attempt in range(5):                                  # network errors / 5xx only; 4xx is never retried
                try:
                    r = sess.get(cfg.features.chm_meta_url.format(qk=qk), timeout=120, stream=True)
                    if r.status_code >= 500:
                        raise requests.ConnectionError(f"HTTP {r.status_code}")
                    size = int(r.headers.get("Content-Length", 0))
                    if r.status_code == 200:
                        if size > max_mb * 2 ** 20:
                            raise typer.BadParameter(f"{qk}: metadata file {size / 2 ** 20:.0f} MB > {max_mb} MB")
                        with tmp.open("wb") as o:
                            for chunk in r.iter_content(1 << 20):
                                o.write(chunk)
                    break
                except (requests.ConnectionError, requests.Timeout, requests.exceptions.ChunkedEncodingError):
                    if attempt == 4:
                        raise
                    time.sleep(10 * (attempt + 1))
            rec = {"time_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"), "tile": qk, "http": r.status_code}
            if r.status_code == 404:
                np.savez_compressed(f, missing=np.array(True))
            else:
                r.raise_for_status()
                fc_ = json.loads(tmp.read_text(encoding="utf-8"))
                tmp.unlink()                                             # the source file is never kept
                props = {k for ft in fc_["features"] for k in ft["properties"]}
                ras, info = CD.rasterize_dates(fc_["features"], CD.tile_bounds(tx, ty), n)
                part = rdir / f"{qk}.part.npz"
                np.savez_compressed(part, raster=ras, missing=np.array(False))
                part.replace(f)
                rec |= {"bytes": size, "properties": sorted(props), **info}
                del fc_
            rec["seconds"] = round(time.time() - t0, 1)
            with log.open("a", encoding="utf-8") as o:
                o.write(json.dumps(rec) + "\n")
            typer.echo(json.dumps({k: v for k, v in rec.items() if k != "dates"} | {"n_dates": len(rec.get("dates", []))}))
        with np.load(f) as z:
            ras = None if bool(z["missing"]) else z["raster"]
        lru[key] = ras
        while len(lru) > 8:
            lru.popitem(last=False)
        return ras

    files = sorted(Path(mc.chm_dir).glob("chm_*.nc"))
    done = 0
    typer.echo(f"{len(files)} block files; {sum((ddir / f.name.replace('chm_', 'date_')).exists() for f in files)} done")
    big = np.iinfo(np.int32).max
    for f in files:
        out = ddir / f.name.replace("chm_", "date_")
        if out.exists():
            continue
        if limit and done >= limit:
            break
        with xr.open_dataset(f, engine="h5netcdf") as ds:
            ids = ds["cell_id"].to_numpy().astype(np.int64)
        row, col = np.divmod(ids, width)
        x, y = tf.c + (col + 0.5) * tf.a, tf.f + (row + 0.5) * tf.e
        vals = np.zeros((len(CD.OFFSETS_M), len(ids)), np.int32)
        tile_c = np.zeros(len(ids), np.int32)
        for k, (dx, dy) in enumerate(CD.OFFSETS_M):
            lon, lat = to_ll.transform(x + dx, y + dy)
            tx, ty = CD.tile_xy(lon, lat)
            key = tx * 4096 + ty
            if (dx, dy) == (0.0, 0.0):
                tile_c = key.astype(np.int32)
            for kk in np.unique(key):
                m = key == kk
                ras = tile_raster(int(kk) // 4096, int(kk) % 4096)
                if ras is not None:
                    vals[k, m] = CD.sample(ras, CD.tile_bounds(int(kk) // 4096, int(kk) % 4096), lon[m], lat[m])
        d_min = np.where(vals > 0, vals, big).min(axis=0)
        d_min[d_min == big] = 0
        res = xr.Dataset({"cell_id": ("row", ids), "d_c": ("row", vals[4]), "d_min": ("row", d_min),
                          "d_max": ("row", vals.max(axis=0)), "n_unknown": ("row", (vals == 0).sum(axis=0).astype(np.int8)),
                          "tile": ("row", tile_c)},
                         attrs={"source": "CHMv2 metadata acq_date (Meta/WRI)", "offsets_m": str(CD.OFFSETS_M)})
        tmp = out.with_suffix(".part")
        tmp.unlink(missing_ok=True)
        res.to_netcdf(tmp, engine="h5netcdf", encoding={c: {"zlib": True, "complevel": 4} for c in res.data_vars})
        tmp.replace(out)
        done += 1
        typer.echo(f"{out.name}: {len(ids)} cells, unknown centre {(vals[4] == 0).mean():.4f}, "
                   f"mixed {(d_min != vals.max(axis=0)).mean():.4f}")
    outs = sorted(ddir.glob("date_*.nc"))
    if len(outs) < len(files):
        typer.echo(f"blocks done: {len(outs)} / {len(files)}")
        return
    al = pd.concat([xr.open_dataset(o, engine="h5netcdf").to_dataframe() for o in outs], ignore_index=True).drop_duplicates("cell_id")
    al["tile_qk"] = al["tile"].map({k: CD.quadkey_of(int(k) // 4096, int(k) % 4096) for k in al["tile"].unique()})
    al["year_max"] = CD.year(al["d_max"].to_numpy())
    al.loc[al["n_unknown"] > 0, "year_max"] = 0                     # any point without a polygon -> unknown
    td = al.groupby(["tile_qk", "d_c"]).size().rename("cells").reset_index()
    td["acq_date"] = td["d_c"].map(lambda v: "nav" if v == 0 else f"{v // 10000}-{v // 100 % 100:02d}-{v % 100:02d}")
    td[["tile_qk", "acq_date", "cells"]].to_csv(tdir / "rm7c_tile_dates.csv", index=False)
    g = al.groupby("tile_qk")
    ts = pd.DataFrame({"cells": g.size(), "cells_no_date": g["d_c"].apply(lambda v: int((v == 0).sum())),
                       "cells_mixed": (al["d_min"] != al["d_max"]).groupby(al["tile_qk"]).sum().astype(int),
                       "n_dates": g["d_c"].apply(lambda v: int(v[v > 0].nunique())),
                       "date_first": g["d_c"].apply(lambda v: int(v[v > 0].min()) if (v > 0).any() else 0),
                       "date_last": g["d_c"].max()})
    for yv in sorted(int(v) for v in al["year_max"].unique() if v > 0):
        ts[f"y{yv}"] = al[al["year_max"] == yv].groupby("tile_qk").size().reindex(ts.index).fillna(0).astype(int)
    ts.reset_index().to_csv(tdir / "rm7c_tiles.csv", index=False)
    ysum = al.groupby("year_max").size().rename("cells").reset_index()
    ysum["share"] = ysum["cells"] / len(al)
    ysum.to_csv(tdir / "rm7c_cells_by_year.csv", index=False)
    info = {"cells": int(len(al)), "tiles": int(al["tile_qk"].nunique()), "unknown_centre": int((al["d_c"] == 0).sum()),
            "unknown_any": int((al["n_unknown"] > 0).sum()), "mixed": int((al["d_min"] != al["d_max"]).sum()),
            "by_year_max": {int(r.year_max): int(r.cells) for r in ysum.itertuples()}}
    (tdir / "rm7c_dates_info.json").write_text(json.dumps(info, indent=1), encoding="utf-8")
    typer.echo(json.dumps(info))
    _metadata(cfg, "chm_dates", info)


def _chm_years(mc) -> pd.DataFrame:
    """cell_id -> chm_year (year of the LATEST CHMv2 image date in the cell; 0 = unknown: no polygon at the centre or
    at any of the 8 points +-10 m around it) and the dates d_c, d_min, d_max (chm-dates output)."""
    import xarray as xr

    from . import chm_dates as CD

    if mc.chm_dates_dir is None:
        raise typer.BadParameter("models.chm_dates_dir is not set (run chm-dates first)")
    files = sorted(Path(mc.chm_dates_dir).glob("date_*.nc"))
    dt = pd.concat([xr.open_dataset(f, engine="h5netcdf").to_dataframe() for f in files]).drop_duplicates("cell_id")
    dt["chm_year"] = np.where(dt["n_unknown"] > 0, 0, CD.year(dt["d_max"].to_numpy())).astype(np.int16)
    return dt[["cell_id", "chm_year", "d_c", "d_min", "d_max"]].reset_index(drop=True)


def _chm_sample(cfg, with_dates: bool = True) -> pd.DataFrame:
    """7b sample + CHMv2 aggregates (+ imagery dates): one row per sampled cell x year. `chm_year` = year of the
    latest image date in the cell, 0 = unknown (no polygon at the centre or at any of the 8 points around it)."""
    import xarray as xr

    mc = cfg.models
    with xr.open_dataset(mc.sample or cfg.run_dir / "tables" / "sample_7b.nc", engine="h5netcdf") as ds:
        d = ds.to_dataframe().reset_index(drop=True)
    chm = pd.concat([xr.open_dataset(f, engine="h5netcdf").to_dataframe() for f in sorted(Path(mc.chm_dir).glob("chm_*.nc"))])
    d = d.merge(chm.drop_duplicates("cell_id"), on="cell_id", how="left")
    if with_dates:
        d = d.merge(_chm_years(mc), on="cell_id", how="left")
        d["chm_year"] = d["chm_year"].fillna(0).astype(np.int16)
    return d


@app.command("chm-leak")
def chm_leak(config: Path = ConfigArg, low_gt5: float = typer.Option(0.2, help="'open' cell: share of the cell above 5 m below this"),
             low_p90: float = typer.Option(5.0, help="'low' cell: 90th percentile of height below this, m")):
    """Stage 7c (user 2026-11-12; DESCRIPTIVE, no model): CHMv2 leakage check on the 7b weighted sample (main label
    set: cells with a 620 polygon in the same cell in t-1 are out). (1) per year y: share of cells / positives /
    new-focus positives whose CHM image is from a year >= y (not allowed by the leakage rule), unknown date, no CHM
    value. (2) CHM height of positives vs other cells per year, all and split by image year < y / >= y: weighted
    mean, median p90, share of low cells."""
    from . import chm_dates as CD
    from . import viz

    cfg = load_config(config)
    mc = cfg.models
    tdir, fdir = cfg.run_dir / "tables", cfg.run_dir / "figures"
    for p in (tdir, fdir):
        p.mkdir(parents=True, exist_ok=True)
    d = _chm_sample(cfg)
    d = d[d["same_t1"] == 0].copy()
    d["new"] = d["p620_dist_t1"] > mc.new_focus_m
    d["has_chm"] = d["chm_mean"].notna()
    d["after"] = d["chm_year"] >= d["year"]                      # includes the image of year y itself
    d["unknown"] = d["chm_year"] == 0
    d["ok"] = CD.allowed(d["chm_year"].to_numpy(np.int64) * 10000, d["year"].to_numpy())   # int64: int16 * 10000 overflows

    def wshare(m, w):
        return float((w * m).sum() / w.sum()) if w.sum() > 0 else np.nan

    def wquant(v, w, q):
        k = np.isfinite(v)
        v, w = v[k], w[k]
        if not len(v):
            return np.nan
        o = np.argsort(v)
        c = np.cumsum(w[o])
        return float(v[o][np.searchsorted(c, q * c[-1])])

    rule, diag = [], []
    for y, dy in d.groupby("year"):
        w = dy["w"].to_numpy(np.float64)
        groups = {"visas šūnas": np.ones(len(dy), bool), "pozitīvās": (dy["label"] == 1).to_numpy(),
                  "pozitīvās, jaunie perēkļi": ((dy["label"] == 1) & dy["new"]).to_numpy(),
                  "pārējās": (dy["label"] == 0).to_numpy()}
        for gname, gm in groups.items():
            ww = w[gm]
            g = dy[gm]
            rule.append({"year": int(y), "group": gname, "rows": int(gm.sum()), "weight": float(ww.sum()),
                         "share_after": wshare((g["after"] & ~g["unknown"]).to_numpy(), ww),
                         "share_same_year": wshare((g["chm_year"] == y).to_numpy(), ww),
                         "share_unknown": wshare(g["unknown"].to_numpy(), ww),
                         "share_allowed": wshare(g["ok"].to_numpy(), ww),
                         "share_no_chm": wshare((~g["has_chm"]).to_numpy(), ww)})
        for gname in ("pozitīvās", "pozitīvās, jaunie perēkļi", "pārējās"):
            for tname, tm in (("visi", np.ones(len(dy), bool)), ("attēls < t", dy["ok"].to_numpy()),
                              ("attēls ≥ t", (dy["after"] & ~dy["unknown"]).to_numpy())):
                m = groups[gname] & tm & dy["has_chm"].to_numpy()
                g, ww = dy[m], w[m]
                if not m.sum():
                    continue
                diag.append({"year": int(y), "group": gname, "image": tname, "rows": int(m.sum()), "weight": float(ww.sum()),
                             "chm_mean": float(np.average(g["chm_mean"], weights=ww)),
                             "chm_p90_median": wquant(g["chm_p90"].to_numpy(np.float64), ww, 0.5),
                             "chm_p90_q25": wquant(g["chm_p90"].to_numpy(np.float64), ww, 0.25),
                             "chm_gt5_mean": float(np.average(g["chm_gt5"], weights=ww)),
                             "share_open": wshare((g["chm_gt5"] < low_gt5).to_numpy(), ww),
                             "share_low_p90": wshare((g["chm_p90"] < low_p90).to_numpy(), ww)})
    rule, diag = pd.DataFrame(rule), pd.DataFrame(diag)
    rule.round(6).to_csv(tdir / "rm7c_rule.csv", index=False)
    diag.round(6).to_csv(tdir / "rm7c_diag.csv", index=False)
    # image year x label year: positives (rows) and their share of open cells
    pos = d[(d["label"] == 1) & d["has_chm"]]
    ct = pos.groupby(["year", "chm_year"]).agg(rows=("label", "size"), share_open=("chm_gt5", lambda v: float((v < low_gt5).mean())),
                                               chm_p90_median=("chm_p90", "median")).reset_index()
    ct.round(4).to_csv(tdir / "rm7c_pos_by_image_year.csv", index=False)
    fig = viz.chm_leak(rule, diag, fdir / "rm7c_chm_noplude.png", low_gt5)
    info = {"rows": int(len(d)), "low_gt5": low_gt5, "low_p90": low_p90, "sample": str(mc.sample)}
    (tdir / "rm7c_leak_info.json").write_text(json.dumps(info, indent=1), encoding="utf-8")
    typer.echo(rule[rule["year"] >= 2020].round(4).to_string(index=False))
    typer.echo(str(fig))
    _metadata(cfg, "chm_leak", info)


@app.command("features-year")
def features_year(config: Path = ConfigArg, year: int = typer.Option(2025, help="feature year t (inputs <= t-1)"),
                  limit: int = typer.Option(0, help="process at most N new blocks")):
    """Stage 8a (user 2026-11-14; PLANS 2.27; laptop): feature rows of ONE year t for every 20 km Latvia block with
    the 6b code (`FIO.year_rows`), without CHMv2 (merged later from chm-latvia). Labels of year t are LVM 620
    polygons with DISTRBYEAR = t in `lvm.damage` (2025: Wayback copy, registrations until 2025-04-27 = partial year).
    Output <run_dir>/blocks/y<t>_<x0>_<y0>.nc; resumable; exit 5 if any feature reads a year >= t."""
    import time

    import xarray as xr

    from . import features_io as FIO
    from . import models as M

    cfg = load_config(config)
    fc = cfg.features
    if fc.chm:
        raise typer.BadParameter("features-year runs without CHMv2: set features.chm: false")
    if fc.years[1] < year:
        raise typer.BadParameter(f"features.years must reach {year} (labels of year t are read for t <= years[1])")
    bdir, ldir = cfg.run_dir / "blocks", cfg.run_dir / "logs"
    for d in (bdir, ldir):
        d.mkdir(parents=True, exist_ok=True)
    blocks = FIO.latvia_blocks(cfg)
    climate = FIO.climate_table(fc.climate_dir)
    cols = ["cell_id", "label", "confidence", "in_set"] + M.PRESSURE + M.STAND7B
    log = ldir / f"features_y{year}.jsonl"
    done = 0
    for k, b in enumerate(blocks):
        out = bdir / f"y{year}_{int(b[0])}_{int(b[1])}.nc"
        if out.exists():
            continue
        if limit and done >= limit:
            break
        t0 = time.time()
        bc = cfg.model_copy(update={"features": fc.model_copy(update={"block_3059": list(b)})})
        inp, ctx, chm, _ = FIO.block_context(bc, climate)
        tab, used = FIO.year_rows(bc, inp, ctx, chm, year)
        max_off = max(max(v) - year for v in used.values())
        if max_off >= 0:
            typer.echo(f"STOP: leakage in block {b}, year {year}: {used}")
            raise typer.Exit(5)
        tab = tab[cols]
        ds = xr.Dataset({c: ("row", tab[c].to_numpy()) for c in cols},
                        attrs={"source": fc.source, "block_3059": str(list(b)), "year": year, "k": k})
        tmp = out.with_suffix(".part")
        tmp.unlink(missing_ok=True)
        ds.to_netcdf(tmp, engine="h5netcdf", encoding={c: {"zlib": True, "complevel": 4} for c in cols})
        tmp.replace(out)
        rec = {"time_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"), "k": k, "block_3059": list(b),
               "rows": len(tab), "positives": int(tab["label"].sum()),
               "positives_in_set": int(tab.loc[tab["in_set"] == 1, "label"].sum()), "max_offset": max_off,
               "seconds": round(time.time() - t0, 1)}
        with log.open("a", encoding="utf-8") as f:
            f.write(json.dumps(rec) + "\n")
        typer.echo(json.dumps(rec))
        done += 1
        del inp, ctx, tab, ds
    n_done = sum((bdir / f"y{year}_{int(b[0])}_{int(b[1])}.nc").exists() for b in blocks)
    typer.echo(f"blocks done: {n_done} / {len(blocks)}")
    _metadata(cfg, f"features_y{year}", {"blocks": len(blocks), "done": n_done, "year": year})


@app.command("forecast")
def forecast(config: Path = ConfigArg, year: int = typer.Option(2025, help="forecast year t"),
             n_jobs: int = typer.Option(4, help="parallel bootstrap evaluations"),
             n_boot: int = typer.Option(0, help="override n_boot (smoke test only)")):
    """Stage 8a (user 2026-11-14; PLANS 2.27): fit B_chm_mono and LR once on the 7b sample (2013..t-1, main labels),
    score every analysis cell of year t (features-year + CHMv2), evaluate on a 7b-style weighted test sample of year t
    (partial-year labels), risk classes by percentile among the scored cells, GeoTIFF (EFDA 30 m grid) and the cell
    table for the MVR aggregate. Classes: 1 top 1 %, 2 1-5 %, 3 5-10 %, 4 rest, 5 LVM 620 polygon in the same cell in
    t-1 (not scored), 6 EFDA disturbance t-5..t-1 (in_set = 0, not scored), 0 outside the analysis set."""
    import time

    import xarray as xr
    from joblib import Parallel, delayed

    from . import features_io as FIO
    from . import models as M
    from .efda import layer

    cfg = load_config(config)
    mc = cfg.models
    tdir, fdir, rdir = cfg.run_dir / "tables", cfg.run_dir / "figures", cfg.run_dir / "map"
    for d in (tdir, fdir, rdir):
        d.mkdir(parents=True, exist_ok=True)
    nb = n_boot or mc.n_boot
    t_start = time.time()
    chm = pd.concat([xr.open_dataset(f, engine="h5netcdf").to_dataframe() for f in sorted(Path(mc.chm_dir).glob("chm_*.nc"))])
    chm = chm.drop_duplicates("cell_id").set_index("cell_id")
    # --- training: 7b sample, main labels, all years < t
    with xr.open_dataset(mc.sample, engine="h5netcdf") as ds:
        d = ds.to_dataframe().reset_index(drop=True)
    d = d[(d["same_t1"] == 0) & (d["year"] < year)].reset_index(drop=True)
    d = d.join(chm, on="cell_id")
    for c in M.CHM:
        d.loc[d["year"] < cfg.features.chm_from_year, c] = np.nan
    feats = M.VARIANTS7B["B_chm_mono"]
    m_b = M.fit(d, feats, mc.hgb, mc.seed, M.MONO7B)
    m_lr = M.fit_lr(d)
    train = {"rows": len(d), "positives": int(d["label"].sum()), "years": [int(d["year"].min()), int(d["year"].max())],
             "feats": m_b.feats_, "seconds_fit": round(time.time() - t_start, 1)}
    typer.echo(json.dumps(train))
    del d
    # --- score every analysis cell of year t
    blocks = FIO.latvia_blocks(cfg)
    rng = np.random.default_rng(mc.seed + year)
    cells, smp = [], []
    for k, b in enumerate(blocks):
        with xr.open_dataset(cfg.run_dir / "blocks" / f"y{year}_{int(b[0])}_{int(b[1])}.nc", engine="h5netcdf") as ds:
            g = ds.to_dataframe().reset_index(drop=True)
        g = g.join(chm, on="cell_id")
        g["same_t1"] = (g["p620_dist_t1"] == 0).astype(np.uint8)
        g["block"] = np.int16(k)
        sc = (g["in_set"] == 1) & (g["same_t1"] == 0)
        g["p_bchm"] = np.nan
        g["p_lr"] = np.nan
        if sc.any():
            g.loc[sc, "p_bchm"] = M.score(m_b, g[sc])
            g.loc[sc, "p_lr"] = M.score_lr(m_lr, g[sc])
        cells.append(g[["cell_id", "block", "label", "in_set", "same_t1", "p620_dist_t1", "p_bchm", "p_lr"]].astype(
            {"label": np.uint8, "in_set": np.uint8, "p620_dist_t1": np.float32, "p_bchm": np.float32, "p_lr": np.float32}))
        s = g[sc]
        if len(s):                                    # test sample: same rule as latvia-sample, stratum same_t1 = 0
            smp.append(M.sample_stratum(s[["label", "block", "p620_dist_t1", "p_bchm", "p_lr"]], mc.neg_ratio, mc.neg_floor, rng))
    al = pd.concat(cells, ignore_index=True)
    del cells
    test = pd.concat(smp, ignore_index=True)
    test["new"] = test["p620_dist_t1"] > mc.new_focus_m
    # --- evaluation (partial-year labels)
    y, g_, w = test["label"].to_numpy(), test["block"].to_numpy(), test["w"].to_numpy(np.float64)
    tasks = []
    for sub, m in (("visi", np.ones(len(test), bool)), ("jaunie", test["new"].to_numpy())):
        for mod, col in (("LR", "p_lr"), ("B_chm_mono", "p_bchm")):
            tasks.append(({"year": year, "subset": sub, "model": mod}, "ev", (y[m], test[col].to_numpy()[m], None, g_[m], w[m])))
        tasks.append(({"year": year, "subset": sub, "base": "LR", "model": "B_chm_mono"}, "pd",
                      (y[m], test["p_lr"].to_numpy()[m], test["p_bchm"].to_numpy()[m], g_[m], w[m])))

    def one(kind, yy, a, bb, gg, ww):
        return M.evaluate(yy, a, gg, nb, mc.seed + year, ww) if kind == "ev" else M.paired_diff(yy, a, bb, gg, nb, mc.seed + year, w=ww)
    res = Parallel(n_jobs=n_jobs)(delayed(one)(kind, *p) for _, kind, p in tasks)
    met = pd.DataFrame([keys | r for (keys, kind, _), r in zip(tasks, res) if kind == "ev"])
    pair = pd.DataFrame([keys | r for (keys, kind, _), r in zip(tasks, res) if kind == "pd"])
    met.round(6).to_csv(tdir / f"rm8a_metrics_{year}.csv", index=False)
    pair.round(6).to_csv(tdir / f"rm8a_paired_{year}.csv", index=False)
    # --- percentiles and classes among the scored cells
    sc = al["p_bchm"].notna().to_numpy()
    pct, cls = M.risk_classes(al["p_bchm"].to_numpy(), al["in_set"].to_numpy(), al["same_t1"].to_numpy())
    al["pct"], al["cls"] = pct, cls
    thr = {f"top{q}": float(np.nanpercentile(al.loc[sc, "p_bchm"], 100 - q)) for q in (1, 5, 10)}
    # --- GeoTIFF on the EFDA 30 m grid (bounding box of the analysis cells)
    with rasterio.open(layer(cfg.efda.main, "agent")) as s:
        tf, width = s.transform, s.width
    row, col = np.divmod(al["cell_id"].to_numpy(np.int64), width)
    r0, c0 = int(row.min()), int(col.min())
    H, W = int(row.max()) - r0 + 1, int(col.max()) - c0 + 1
    b1 = np.zeros((H, W), np.uint8)
    b2 = np.full((H, W), 65535, np.uint16)
    b1[row - r0, col - c0] = cls
    b2[row[sc] - r0, col[sc] - c0] = np.round(pct[sc] * 100).astype(np.uint16)
    out_tif = rdir / f"risks_{year}_B_chm_mono.tif"
    prof = {"driver": "GTiff", "dtype": "uint16", "count": 2, "width": W, "height": H, "crs": "EPSG:3035",
            "transform": tf * rasterio.Affine.translation(c0, r0), "compress": "deflate", "tiled": True,
            "blockxsize": 512, "blockysize": 512, "predictor": 2}
    with rasterio.open(out_tif.with_suffix(".part.tif"), "w", **prof) as o:
        o.write(b1.astype(np.uint16), 1)
        o.write(b2, 2)
        o.set_band_description(1, "klase: 1 top 1 %, 2 1-5 %, 3 5-10 %, 4 parejie, 5 620 sunā t-1, 6 EFDA t-5..t-1, 0 ārpus")
        o.set_band_description(2, "procentile x 100 starp vērtētajām šūnām (65535 = nav vērtēta)")
        o.update_tags(model="B_chm_mono", year=str(year), plans="2.27", thresholds=json.dumps(thr))
    out_tif.with_suffix(".part.tif").replace(out_tif)
    np.save(rdir / f"class_{year}.npy", b1)
    (rdir / f"class_{year}_grid.json").write_text(json.dumps({"r0": r0, "c0": c0, "H": H, "W": W, "width": width,
                                                              "transform": list(tf)[:6]}), encoding="utf-8")
    cell_out = rdir / f"cells_{year}.nc"
    xr.Dataset({c: ("row", al[c].to_numpy()) for c in ("cell_id", "block", "label", "same_t1", "p620_dist_t1", "p_bchm", "p_lr", "pct", "cls")}).to_netcdf(
        cell_out, engine="h5netcdf", encoding={c: {"zlib": True, "complevel": 4} for c in ("cell_id", "block", "label", "same_t1", "p620_dist_t1", "p_bchm", "p_lr", "pct", "cls")})
    # --- summaries
    cs = al.groupby("cls").agg(cells=("cell_id", "size"), pos=("label", "sum")).reset_index()
    newpos = al[(al["label"] == 1) & (al["p620_dist_t1"] > mc.new_focus_m)].groupby("cls").size()
    cs["pos_new"] = cs["cls"].map(newpos).fillna(0).astype(int)
    cs["ha"] = cs["cells"] * 0.09
    cs.to_csv(tdir / f"rm8a_classes_{year}.csv", index=False)
    newm = sc & (al["label"] == 1).to_numpy() & (al["p620_dist_t1"] > mc.new_focus_m).to_numpy()
    pb = pd.DataFrame({"block": np.arange(len(blocks))})
    pb["pos_new"] = pb["block"].map(al[newm].groupby("block").size()).fillna(0).astype(int)
    pb["pos"] = pb["block"].map(al[sc & (al["label"] == 1).to_numpy()].groupby("block").size()).fillna(0).astype(int)
    pb["x0"], pb["y0"] = [blocks[k][0] for k in pb["block"]], [blocks[k][1] for k in pb["block"]]
    pb.sort_values("pos_new", ascending=False).to_csv(tdir / f"rm8a_blocks_newpos_{year}.csv", index=False)
    info = {"year": year, "train": train, "test_rows": len(test), "test_pos": int(y.sum()), "test_new_pos": int(test.loc[test["new"], "label"].sum()),
            "cells": len(al), "scored": int(sc.sum()), "positives_scored": int(al.loc[sc, "label"].sum()),
            "thresholds_p": thr, "n_boot": nb, "tif": str(out_tif), "seconds": round(time.time() - t_start, 1),
            "tif_shape": [H, W]}
    (tdir / f"rm8a_info_{year}.json").write_text(json.dumps(info, indent=1), encoding="utf-8")
    typer.echo(json.dumps({k: v for k, v in info.items() if k != "train"}))
    typer.echo(met[["subset", "model", "ap_ratio", "ap_ratio_lo", "ap_ratio_hi", "hit10", "hit5"]].round(3).to_string(index=False))
    typer.echo(cs.to_string(index=False))
    _metadata(cfg, f"forecast_{year}", {k: v for k, v in info.items() if k != "train"})


@app.command("forecast-mvr")
def forecast_mvr(config: Path = ConfigArg, year: int = typer.Option(2025, help="forecast year t"),
                 mvr_dir: Path = typer.Option(Path("cache/vmd_mvr"), help="folder with the 5 MVR .7z archives (data.gov.lv 2026-10)"),
                 min_spruce: float = typer.Option(4.0, help="mask: spruce (species 3, 15) tenths in s10-s14 / k10-k14 >= this"),
                 min_age: float = typer.Option(40.0, help="mask: A10 (age of the dominant species) >= this")):
    """Stage 8a (user 2026-11-14; PLANS 2.27): mean 2025 risk per CURRENT MVR stand (MASK only, never a feature).
    Mask: ZKAT = 10 (stand), spruce tenths >= min_spruce, A10 >= min_age (thresholds [N]). A 30 m cell belongs to the
    stand containing its centre. Archives are read one nodala at a time with the Windows tar.exe (libarchive) into a
    temporary folder that is deleted after each nodala. Output <run_dir>/map/nogabali_<t>.gpkg (EPSG:3059) and
    <run_dir>/tables/rm8a_mvr_<t>.csv (per nodala)."""
    import shutil
    import subprocess
    import time

    import geopandas as gpd
    import pyogrio
    import xarray as xr
    from rasterio.features import rasterize
    from rasterio.windows import Window, from_bounds

    from .efda import layer

    cfg = load_config(config)
    rdir, tdir = cfg.run_dir / "map", cfg.run_dir / "tables"
    tar = r"C:\Windows\System32\tar.exe"
    with xr.open_dataset(rdir / f"cells_{year}.nc", engine="h5netcdf") as ds:
        cells = ds[["cell_id", "p_bchm", "pct", "cls", "label", "p620_dist_t1"]].to_dataframe().set_index("cell_id")
    with rasterio.open(layer(cfg.efda.main, "agent")) as s:
        tf, width, height = s.transform, s.width, s.height
    out = rdir / f"nogabali_{year}.gpkg"
    out.unlink(missing_ok=True)
    tmp = cfg.run_dir / "mvr_tmp"
    cols = ["kadastrs", "kvart", "nog", "anog", "zkat", "a10"] + [f"{a}{i}" for i in range(10, 15) for a in ("s", "k")]
    recs = []
    for arc in sorted(Path(mvr_dir).glob("*.7z")):
        members = subprocess.run([tar, "-tf", str(arc)], capture_output=True, text=True, check=True).stdout.split()
        for shp in sorted(m for m in members if m.endswith(".shp")):
            t0 = time.time()
            stem = shp[:-4]
            shutil.rmtree(tmp, ignore_errors=True)
            tmp.mkdir(parents=True)
            parts = [stem + e for e in (".shp", ".shx", ".dbf", ".prj", ".cpg") if stem + e in members]
            subprocess.run([tar, "-xf", str(arc), "-C", str(tmp)] + parts, check=True)
            g = pyogrio.read_dataframe(tmp / shp, columns=cols)
            n_all = len(g)
            num = lambda c: pd.to_numeric(g[c], errors="coerce")  # noqa: E731
            spruce = sum(np.where(num(f"s{i}").isin([3, 15]), num(f"k{i}").fillna(0), 0) for i in range(10, 15))
            g["egle_k"] = spruce.astype(np.float32)
            g["a10"] = num("a10")
            m = (num("zkat") == 10) & (g["egle_k"] >= min_spruce) & (g["a10"] >= min_age)
            g = g[m.to_numpy()].reset_index(drop=True)
            shutil.rmtree(tmp, ignore_errors=True)
            rec = {"archive": arc.name, "nodala": Path(stem).name, "stands": n_all, "stands_mask": len(g)}
            if len(g):
                g = g.to_crs(3035)
                w = from_bounds(*g.total_bounds, transform=tf)
                r0, c0 = max(int(np.floor(w.row_off)), 0), max(int(np.floor(w.col_off)), 0)
                r1, c1 = min(int(np.ceil(w.row_off + w.height)) + 1, height), min(int(np.ceil(w.col_off + w.width)) + 1, width)
                win = Window(c0, r0, c1 - c0, r1 - r0)
                idx = rasterize(((geom, i + 1) for i, geom in enumerate(g.geometry)), out_shape=(r1 - r0, c1 - c0),
                                transform=rasterio.windows.transform(win, tf), fill=0, dtype="int32")
                rr, cc = np.nonzero(idx)
                cid = (rr + r0).astype(np.int64) * width + (cc + c0)
                j = cells.reindex(cid)
                j["stand"] = idx[rr, cc] - 1
                j = j[j["cls"].notna()]
                sc = j[j["pct"].notna()]
                agg = pd.DataFrame({"n_cells": j.groupby("stand").size()})
                agg["n_scored"] = sc.groupby("stand").size()
                agg["p_mean"] = sc.groupby("stand")["p_bchm"].mean()
                agg["pct_mean"] = sc.groupby("stand")["pct"].mean()
                agg["share_top10"] = (sc["pct"] >= 90).groupby(sc["stand"]).mean()
                agg["n_focus_t1"] = (j["cls"] == 5).groupby(j["stand"]).sum()
                agg["n_disturbed"] = (j["cls"] == 6).groupby(j["stand"]).sum()
                agg["pos_2025_cells"] = (j["label"] == 1).groupby(j["stand"]).sum()
                agg = agg.fillna({"n_scored": 0}).astype({"n_scored": int})
                pm = agg["pct_mean"]
                agg["klase"] = np.select([pm >= 99, pm >= 95, pm >= 90, pm.notna()], [1, 2, 3, 4], default=0).astype(np.uint8)
                o = g.loc[agg.index, ["kadastrs", "kvart", "nog", "anog", "a10", "egle_k", "geometry"]].join(agg)
                o["nodala"] = Path(stem).name
                o = gpd.GeoDataFrame(o, geometry="geometry", crs=3035).to_crs(3059)
                pyogrio.write_dataframe(o, out, layer="nogabali", append=out.exists())
                rec |= {"stands_lvm": len(o), "stands_scored": int((o["n_scored"] > 0).sum()), "cells": int(o["n_cells"].sum()),
                        "ha_mask_lvm": round(float(o.to_crs(3059).area.sum() / 1e4))}
            rec["seconds"] = round(time.time() - t0, 1)
            recs.append(rec)
            typer.echo(json.dumps(rec))
    shutil.rmtree(tmp, ignore_errors=True)
    r = pd.DataFrame(recs)
    r.to_csv(tdir / f"rm8a_mvr_{year}.csv", index=False)
    info = {"stands_all": int(r["stands"].sum()), "stands_mask": int(r["stands_mask"].sum()),
            "stands_lvm": int(r.get("stands_lvm", pd.Series(dtype=float)).sum()), "min_spruce": min_spruce, "min_age": min_age,
            "gpkg": str(out), "gpkg_mb": round(out.stat().st_size / 2 ** 20, 1) if out.exists() else 0}
    typer.echo(json.dumps(info))
    _metadata(cfg, f"forecast_mvr_{year}", info)


@app.command("forecast-figures")
def forecast_figures(config: Path = ConfigArg, year: int = typer.Option(2025, help="forecast year t")):
    """Stage 8a (PLANS 2.27): (1) Latvia class map, (2) close-up with the year's LVM 620 polygons, (3) the same window
    with the MVR mask stands (mean percentile). Close-up = the 20 km block with the most positive new-focus cells of
    year t (rule fixed in PLANS 2.27 before any result)."""
    import geopandas as gpd
    from pyproj import Transformer

    from . import features_io as FIO
    from . import lvm as LV
    from . import viz
    from .efda import country_regions

    cfg = load_config(config)
    rdir, tdir, fdir = cfg.run_dir / "map", cfg.run_dir / "tables", cfg.run_dir / "figures"
    fdir.mkdir(parents=True, exist_ok=True)
    cls = np.load(rdir / f"class_{year}.npy")
    gj = json.loads((rdir / f"class_{year}_grid.json").read_text(encoding="utf-8"))
    a, _, c, _, e, f = gj["transform"]
    x0, y1 = c + gj["c0"] * a, f + gj["r0"] * e
    extent = (x0, x0 + gj["W"] * a, y1 + gj["H"] * e, y1)
    outline = country_regions(cfg.boundaries).to_crs(3035).dissolve()
    figs = {"overview": viz.risk_overview(cls, extent, outline, fdir / f"rm8a_karte_{year}.png", year)}
    pb = pd.read_csv(tdir / f"rm8a_blocks_newpos_{year}.csv").sort_values(["pos_new", "block"], ascending=[False, True])
    k = int(pb.iloc[0]["block"])
    b = FIO.latvia_blocks(cfg)[k]
    xs, ys = Transformer.from_crs(3059, 3035, always_xy=True).transform([b[0], b[2], b[0], b[2]], [b[1], b[1], b[3], b[3]])
    bx = (min(xs), max(xs), min(ys), max(ys))
    c0, c1 = int((bx[0] - x0) / a), int(np.ceil((bx[1] - x0) / a))
    r0, r1 = int((y1 - bx[3]) / -e), int(np.ceil((y1 - bx[2]) / -e))
    sub = cls[r0:r1, c0:c1]
    ext = (x0 + c0 * a, x0 + c1 * a, y1 + r1 * e, y1 + r0 * e)
    dmg = LV.load_damage(cfg.lvm, bbox=(b[0], b[1], b[2], b[3]))
    polys = dmg[(dmg["subtype"] == cfg.lvm.stem_pest) & ~dmg["empty"] & (dmg["year"] == year)].to_crs(3035)
    name = f"bloks {k} (LKS-92 {int(b[0])}, {int(b[1])}; {int(pb.iloc[0]['pos_new'])} pozitīvās jauno perēkļu šūnas {year})"
    figs["closeup"] = viz.risk_closeup(sub, ext, polys, fdir / f"rm8a_tuvplans_{year}.png", year,
                                       f"Riska klases {year}, {name}; melns — LVM 620 {year}. g. reģistrācijas")
    gp = rdir / f"nogabali_{year}.gpkg"
    if gp.exists():
        st = gpd.read_file(gp, bbox=(b[0], b[1], b[2], b[3])).to_crs(3035)
        figs["stands"] = viz.stands_closeup(st, ext, polys, fdir / f"rm8a_nogabali_{year}.png", year,
                                            f"MVR maskas nogabali (ZKAT 10, egle ≥ 4/10, A10 ≥ 40), vidējā riska procentile {year}; {name}")
    (tdir / f"rm8a_closeup_{year}.json").write_text(json.dumps({"block": k, "block_3059": list(b), "polygons": len(polys)}), encoding="utf-8")
    for n, p in figs.items():
        typer.echo(f"{n}: {p}")


@app.command("models-pilot")
def models_pilot(config: Path = ConfigArg, spatial: bool = typer.Option(True, help="also spatial-tile folds")):
    """Stage 7a (user 2026-11-05): baselines + HistGradientBoosting variants A / B / B_chm / C on the PILOT block,
    expanding-window validation in time (test 2020-2024) and spatial tiles, metrics per year for all cells and new
    foci (> 500 m from LVM 620 t-1), cluster-bootstrap CI, paired differences, permutation importance."""
    import time

    import xarray as xr
    from sklearn.inspection import permutation_importance

    from . import models as M
    from . import viz
    from .efda import layer

    cfg = load_config(config)
    mc = cfg.models
    if mc is None:
        raise typer.BadParameter("config has no `models` section")
    tdir, fdir = cfg.run_dir / "tables", cfg.run_dir / "figures"
    tdir.mkdir(parents=True, exist_ok=True)
    fdir.mkdir(parents=True, exist_ok=True)
    t_start = time.time()
    with xr.open_dataset(mc.table, engine="h5netcdf") as ds:
        d = ds.to_dataframe().reset_index(drop=True)
    d = d[d["in_set"] == 1].reset_index(drop=True)
    with rasterio.open(layer(cfg.efda.main, "agent")) as s:
        d["tile"] = M.tiles(d["cell_id"].to_numpy(), s.transform, s.width, mc.zoom)
    d["new"] = d["p620_dist_t1"] > mc.new_focus_m
    folds = M.group_folds(d["tile"].to_numpy(), mc.n_folds, mc.seed)
    d["fold"] = d["tile"].map(folds)
    subsets = {"visi": None, "jaunie": "new"}
    rows, diffs, perm, fold_rows, train_info = [], [], [], [], []
    pairs = [("dist_t1", "A"), ("dist_t1", "A_mono"), ("dist_t1", "B"), ("dist_t1", "C"), ("A", "B"), ("A", "C"), ("B", "C"), ("B", "B_chm"), ("dist_t23", "A")]

    def ev(scheme, t, model, test, s):
        for sub, col in subsets.items():
            m = np.ones(len(test), bool) if col is None else test[col].to_numpy()
            r = M.evaluate(test["label"].to_numpy()[m], s[m], test["tile"].to_numpy()[m], mc.n_boot, mc.seed + t)
            rows.append({"scheme": scheme, "year": t, "subset": sub, "model": model} | r)

    for t in range(mc.test_years[0], mc.test_years[1] + 1):
        t0 = time.time()
        test = d[d["year"] == t].reset_index(drop=True)
        pool = d[d["year"] < t]
        tr = M.subsample(pool, mc.neg_ratio, mc.seed + t)
        train_info.append({"year": t, "train_years": f"{int(pool['year'].min())}-{t - 1}", "train_rows": len(tr),
                           "train_pos": int(tr["label"].sum()), "test_rows": len(test), "test_pos": int(test["label"].sum()),
                           "test_new_rows": int(test["new"].sum()), "test_new_pos": int(test.loc[test["new"], "label"].sum())})
        scores = {b: M.baseline_score(test, b) for b in M.BASELINES}
        for b, s in scores.items():
            ev("laiks", t, b, test, s)
        for v, feats in M.VARIANTS.items():
            mdl = M.fit(tr, feats, mc.hgb, mc.seed, M.MONO.get(v))
            scores[v] = M.score(mdl, test, feats)
            train_info[-1][f"features_{v}"] = len(mdl.feats_)
            ev("laiks", t, v, test, scores[v])
            if v in ("A", "B", "C"):
                for sub, col in subsets.items():
                    m = np.ones(len(test), bool) if col is None else test[col].to_numpy()
                    pi = permutation_importance(mdl, test.loc[m, mdl.feats_].to_numpy(np.float32), test.loc[m, "label"].to_numpy(),
                                                scoring="average_precision", n_repeats=mc.perm_repeats,
                                                random_state=mc.seed, n_jobs=1)
                    for i, f in enumerate(mdl.feats_):
                        perm.append({"year": t, "model": v, "subset": sub, "feature": f,
                                     "importance_mean": pi.importances_mean[i], "importance_std": pi.importances_std[i]})
        for a, b in pairs:
            for sub, col in subsets.items():
                m = np.ones(len(test), bool) if col is None else test[col].to_numpy()
                r = M.paired_diff(test["label"].to_numpy()[m], scores[a][m], scores[b][m], test["tile"].to_numpy()[m],
                                  mc.n_boot, mc.seed + t)
                diffs.append({"year": t, "subset": sub, "base": a, "model": b} | r)
        if spatial:
            for f in range(mc.n_folds):
                tm = test["fold"] == f
                fold_rows.append({"year": t, "fold": f, "tiles": int(test.loc[tm, "tile"].nunique()), "test_rows": int(tm.sum()),
                                  "test_pos": int(test.loc[tm, "label"].sum()),
                                  "test_new_pos": int(test.loc[tm & test["new"], "label"].sum())})
            for v, feats in M.VARIANTS.items():
                s_sp = np.full(len(test), np.nan)
                for f in range(mc.n_folds):
                    tm = (test["fold"] == f).to_numpy()
                    if not tm.any():
                        continue
                    trf = M.subsample(pool[pool["fold"] != f], mc.neg_ratio, mc.seed + t * 10 + f)
                    s_sp[tm] = M.score(M.fit(trf, feats, mc.hgb, mc.seed, M.MONO.get(v)), test[tm], feats)
                ev("laiks+telpa", t, v, test, s_sp)
        typer.echo(f"test {t}: {time.time() - t0:.0f} s")
    met = pd.DataFrame(rows)
    met.round(5).to_csv(tdir / "rm7a_metrics.csv", index=False)
    pd.DataFrame(diffs).round(5).to_csv(tdir / "rm7a_paired_differences.csv", index=False)
    pm = pd.DataFrame(perm)
    pm.round(6).to_csv(tdir / "rm7a_permutation_importance.csv", index=False)
    pd.DataFrame(fold_rows).to_csv(tdir / "rm7a_spatial_folds.csv", index=False)
    pd.DataFrame(train_info).to_csv(tdir / "rm7a_train_test_sizes.csv", index=False)
    figs = {"metrics": viz.model_metrics(met[met["scheme"] == "laiks"], fdir / "rm7a_metrikas.png"),
            "importance": viz.model_importance(pm[pm["model"] == "C"], fdir / "rm7a_nozimigums.png")}
    if spatial:
        figs["spatial"] = viz.model_metrics(met[met["scheme"] == "laiks+telpa"], fdir / "rm7a_metrikas_telpa.png",
                                            title_suffix=" (laiks + telpiskie bloki)")
    info = {"rows_in_set": len(d), "tiles": int(d["tile"].nunique()), "seconds": round(time.time() - t_start, 1),
            "variants": M.VARIANTS, "baselines": M.BASELINES, "hgb": mc.hgb, "neg_ratio": mc.neg_ratio, "seed": mc.seed,
            "n_boot": mc.n_boot, "zoom": mc.zoom, "n_folds": mc.n_folds, "new_focus_m": mc.new_focus_m}
    (tdir / "rm7a_info.json").write_text(json.dumps(info, indent=1, default=str), encoding="utf-8")
    typer.echo(json.dumps({k: info[k] for k in ("rows_in_set", "tiles", "seconds")}))
    for n, f in figs.items():
        typer.echo(f"{n}: {f}")
    _metadata(cfg, "models_pilot", {"table": str(mc.table), "test_years": mc.test_years})


@app.command("mvr-leakage")
def mvr_leakage(config: Path = ConfigArg,
                mvr: list[Path] = typer.Option(..., help="MVR nodaļa shapefiles covering the pilot block"),
                snapshot_year: int = typer.Option(2026, help="year of the MVR snapshot (data.gov.lv 2026-10)")):
    """Leakage diagnostic (user 2026-11-05; DESCRIPTIVE, pilot block only): current-state MVR stand of every LVM 620
    positive cell (first label year t) vs other training cells (pseudo-year drawn from the positives' years): share
    no MVR stand / clear-cut (ZKAT 14) / dead stand (12) / other non-stand / stand younger than the time since t /
    no spruce in the composition / spruce in the composition; last cut after t (any, sanitary 30 / 31). MVR species
    composition is NOT a training feature (snapshot after sanitary cuts)."""
    import geopandas as gpd
    import xarray as xr
    from pyproj import Transformer

    from .efda import layer

    cfg = load_config(config)
    x0, y0, x1, y1 = cfg.features.block_3059
    cols = ["zkat", "a10", "p_cirp", "p_cirg"] + [f"{a}{i}" for i in range(10, 15) for a in ("s", "k")]
    g = pd.concat([gpd.read_file(p, bbox=(x0, y0, x1, y1), columns=cols) for p in mvr], ignore_index=True)
    g = gpd.GeoDataFrame(g, geometry="geometry").set_crs(3059, allow_override=True)   # LKS-2020 TM = LKS-92 TM here (RM_5a)
    gpath = cfg.cache_dir / "rm" / "mvr_pilot_block.gpkg"
    gpath.parent.mkdir(parents=True, exist_ok=True)
    g.to_file(gpath, driver="GPKG")
    with xr.open_dataset(cfg.models.table, engine="h5netcdf") as ds:
        d = ds[["cell_id", "year", "label", "in_set"]].to_dataframe()
    d = d[d["in_set"] == 1]
    pos = d[d["label"] == 1].groupby("cell_id")["year"].min().rename("t").reset_index()
    other_ids = np.setdiff1d(d["cell_id"].unique(), d.loc[d["label"] == 1, "cell_id"].unique())
    rng = np.random.default_rng(cfg.models.seed)
    oth = pd.DataFrame({"cell_id": rng.choice(other_ids, min(50000, len(other_ids)), replace=False)})
    oth["t"] = rng.choice(pos["t"].to_numpy(), len(oth))
    cells = pd.concat([pos.assign(group="pozitīvās (620)"), oth.assign(group="pārējās (izlase)")], ignore_index=True)
    with rasterio.open(layer(cfg.efda.main, "agent")) as s:
        row, col = np.divmod(cells["cell_id"].to_numpy(np.int64), s.width)
        x = s.transform.c + (col + 0.5) * s.transform.a
        y = s.transform.f + (row + 0.5) * s.transform.e
    ex, ny = Transformer.from_crs(3035, 3059, always_xy=True).transform(x, y)
    pts = gpd.GeoDataFrame(cells, geometry=gpd.points_from_xy(ex, ny), crs=3059)
    j = gpd.sjoin(pts, g, how="left", predicate="within").drop_duplicates("cell_id")
    num = lambda c: pd.to_numeric(j[c], errors="coerce")  # noqa: E731
    k = sum(num(f"k{i}").fillna(0) for i in range(10, 15))
    ke = sum(np.where(num(f"s{i}").isin([3, 15]), num(f"k{i}").fillna(0), 0) for i in range(10, 15))
    j["spruce_share"] = np.where(k > 0, ke / k, np.nan)
    z, age, t = num("zkat"), num("a10"), j["t"]
    j["class"] = np.select(
        [j["index_right"].isna(), z == 14, z == 12, z != 10, age <= snapshot_year - t, j["spruce_share"] == 0],
        ["nav MVR nogabala", "izcirtums (14)", "iznīkusi audze (12)", "cita zeme (ne mežaudze)",
         "audze jaunāka par laiku kopš t", "mežaudze bez egles"], default="mežaudze ar egli sastāvā")
    pc, pg = num("p_cirp"), num("p_cirg")
    j["cut_after_t"] = pg >= t
    j["sanitary_after_t"] = (pg >= t) & pc.isin([30, 31])
    j["sanitary_clear_after_t"] = (pg >= t) & (pc == 31)
    j["t_bin"] = pd.cut(j["t"], [2012, 2018, 2022, 2023, 2024], labels=["2013–2018", "2019–2022", "2023", "2024"])
    rows = []
    for (grp, tb), h in list(j.groupby(["group", "t_bin"], observed=True)) + [((gname, "visi"), h) for gname, h in j.groupby("group")]:
        r = {"group": grp, "t": tb, "cells": len(h)}
        r |= {f"share: {c}": round(float((h["class"] == c).mean()), 4) for c in
              ["nav MVR nogabala", "izcirtums (14)", "iznīkusi audze (12)", "cita zeme (ne mežaudze)",
               "audze jaunāka par laiku kopš t", "mežaudze bez egles", "mežaudze ar egli sastāvā"]}
        r |= {"share: cirte pēc t": round(float(h["cut_after_t"].mean()), 4),
              "share: sanitārā cirte (30/31) pēc t": round(float(h["sanitary_after_t"].mean()), 4),
              "share: sanitārā vienlaidus (31) pēc t": round(float(h["sanitary_clear_after_t"].mean()), 4),
              "spruce_share_median (mežaudzes)": float(h.loc[z.loc[h.index] == 10, "spruce_share"].median())}
        rows.append(r)
    out = pd.DataFrame(rows)
    tdir = cfg.run_dir / "tables"
    tdir.mkdir(parents=True, exist_ok=True)
    out.to_csv(tdir / "rm7a_mvr_leakage.csv", index=False)
    typer.echo(f"MVR stands in block: {len(g)}; cells: {len(cells)}")
    typer.echo(str(tdir / "rm7a_mvr_leakage.csv"))


@app.command("models-diagnose")
def models_diagnose(config: Path = ConfigArg):
    """Stage 7a diagnostics (user 2026-11-05: understand why the distance baseline can beat HGB; NO tuning against
    the test year). (a) per year 2014-2024: positives, share of positives in the same cell as a t-1 polygon / within
    500 m / beyond 2 km, distance-baseline PR-AUC ratio; (b) per test year: positive rate by distance band in the
    training years vs the test year, and the mean score of model A (same seed and data as `models-pilot`) by band."""
    import xarray as xr

    from . import models as M

    cfg = load_config(config)
    mc = cfg.models
    with xr.open_dataset(mc.table, engine="h5netcdf") as ds:
        d = ds.to_dataframe().reset_index(drop=True)
    d = d[d["in_set"] == 1].reset_index(drop=True)
    rows = []
    for t, g in d.groupby("year"):
        p = g[g["label"] == 1]
        r1 = M.Ranked(g["label"].to_numpy(), -g["p620_dist_t1"].to_numpy(np.float64)).metrics()
        r2 = M.Ranked(g["label"].to_numpy(), -g["p620_dist_t23"].to_numpy(np.float64)).metrics()
        rows.append({"year": t, "cells": len(g), "positives": len(p), "prevalence": len(p) / len(g),
                     "pos_same_cell_t1": float((p["p620_dist_t1"] == 0).mean()) if len(p) else np.nan,
                     "pos_within_500m_t1": float((p["p620_dist_t1"] <= 500).mean()) if len(p) else np.nan,
                     "pos_beyond_2km_t1": float((p["p620_dist_t1"] > 2000).mean()) if len(p) else np.nan,
                     "cells_within_500m_t1": float((g["p620_dist_t1"] <= 500).mean()),
                     "ap_ratio_dist_t1": r1["ap_ratio"], "ap_ratio_dist_t23": r2["ap_ratio"]})
    yt = pd.DataFrame(rows)
    bands = [-1, 0, 250, 500, 1000, 2000, 4999, 5000]
    labels = ["0 (tā pati šūna)", "0–250", "250–500", "500–1000", "1–2 km", "2–5 km", "≥ 5 km (nav)"]
    br = []
    for t in range(mc.test_years[0], mc.test_years[1] + 1):
        test, pool = d[d["year"] == t].copy(), d[d["year"] < t].copy()
        tr = M.subsample(pool, mc.neg_ratio, mc.seed + t)
        mdl = M.fit(tr, M.VARIANTS["A"], mc.hgb, mc.seed)
        test["score_A"] = M.score(mdl, test)
        for x in (test, pool):
            x["band"] = pd.cut(x["p620_dist_t1"], bands, labels=labels)
        tr_rate = pool.groupby("band", observed=False)["label"].mean()
        for b, h in test.groupby("band", observed=False):
            br.append({"test_year": t, "band": b, "test_cells": len(h), "test_positives": int(h["label"].sum()),
                       "test_rate": h["label"].mean() if len(h) else np.nan, "train_rate": tr_rate.get(b, np.nan),
                       "mean_score_A": h["score_A"].mean() if len(h) else np.nan,
                       "spearman_scoreA_vs_minus_dist": np.nan})
        br[-1]["spearman_scoreA_vs_minus_dist"] = float(pd.Series(test["score_A"]).corr(-test["p620_dist_t1"], method="spearman"))
    tdir = cfg.run_dir / "tables"
    yt.round(5).to_csv(tdir / "rm7a_diag_years.csv", index=False)
    pd.DataFrame(br).round(5).to_csv(tdir / "rm7a_diag_distance_bands.csv", index=False)
    typer.echo(str(tdir / "rm7a_diag_years.csv"))


@app.command("s2cut")
def s2cut_cmd(config: Path = ConfigArg,
              s2_dir: Path = typer.Option(Path("output"), help="directory with the existing s2forest runs"),
              run_pattern: str = typer.Option("lvm5b_riga_{y}", help="s2forest run name per monitor year"),
              aoi: str = typer.Option("505000,285000,510000,290000", help="AOI box, LKS-92"),
              t: int = typer.Option(2024, help="feature year of the sensitivity check (C)"),
              inner_m: float = typer.Option(500.0, help="C: cells at least this far from the AOI edge"),
              min_cells: int = typer.Option(2000, help="C: skip if fewer analysis cells remain")):
    """Stage 8b (user 2026-11-30; PLANS 2.28; laptop, existing s2forest outputs only): (B) s2forest v0.2 "cut"
    polygons vs EFDA class 3 on the 30 m grid, 2022-2024, in the s2forest analysed mask (a) and in all EFDA forest (b);
    (C) year-t cut features (`cut_dist_t13`, `cut_dist_t110`, `edge_s_sw_w_t13`) recomputed with s2forest cuts in the
    AOI, and the change of the B_chm_mono probability and risk class (Latvia thresholds of year t) in the AOI interior."""
    import time

    import geopandas as gpd
    import xarray as xr

    from . import features_io as FIO
    from . import models as M
    from . import s2cut as S
    from . import viz

    t0 = time.time()
    cfg = load_config(config)
    fc, mc = cfg.features, cfg.models
    tdir, fdir = cfg.run_dir / "tables", cfg.run_dir / "figures"
    for d in (tdir, fdir):
        d.mkdir(parents=True, exist_ok=True)
    bounds = [float(v) for v in aoi.split(",")]
    climate = FIO.climate_table(fc.climate_dir)
    inp, ctx, _, _ = FIO.block_context(cfg, climate)
    tf, shape, forest = inp["tf"], inp["shape"], inp["forest"]
    in_aoi = S.inside_3059(tf, shape, bounds)
    efda3 = {y: a == 3 for y, a in inp["efda"].items()}
    # --- s2forest layers on the grid
    s2, pid, codes, polys = {}, {}, {}, {}
    for y in range(2018, 2030):
        d = s2_dir / run_pattern.format(y=y)
        if not (d / "vectors" / "suspects.gpkg").exists():
            continue
        g = gpd.read_file(d / "vectors" / "suspects.gpkg", layer=f"suspects_{y}")
        g = g[g["type"] == "cut"].to_crs(3035).reset_index(drop=True)
        polys[y] = g
        pid[y] = S.polygon_ids(list(g.geometry), tf, shape)
        s2[y] = pid[y] > 0
        codes[y] = S.codes_at_centres(d / "rasters" / "forest_mask.tif", tf, shape)
    yrs_b = [y for y in (2022, 2023, 2024) if y in s2]
    typer.echo(f"s2forest years {sorted(s2)}; EFDA years {min(efda3)}..{max(efda3)}; AOI cells {int(in_aoi.sum())}, "
               f"AOI EFDA forest {int((in_aoi & forest).sum())}")

    none = np.zeros(shape, bool)

    def dom_of(kind, y):
        return in_aoi & forest & ((codes[y] == 1) if kind == "a" else True)

    def tol(layers, y):
        out = np.zeros(shape, bool)
        for k in (y - 1, y, y + 1):
            if k in layers:
                out |= layers[k]
        return out, [k for k in (y - 1, y + 1) if k not in layers]

    # --- B: per-year overlap, size classes, objects, EFDA cuts outside the s2forest mask
    rows, outside, size_rows, obj_rows, extra = [], [], [], [], []
    for kind in ("a", "b"):
        for y in yrs_b:
            dom = dom_of(kind, y)
            r = {"set": kind, "year": y, "cells_domain": int(dom.sum())} | S.overlap(s2[y], efda3[y], dom)
            for off, tag in ((-1, "m1"), (1, "p1")):
                r[f"precision_{tag}"] = S.overlap(s2[y], efda3[y + off], dom)["precision"] if y + off in efda3 else np.nan
                r[f"recall_{tag}"] = S.overlap(s2[y + off], efda3[y], dom)["recall"] if y + off in s2 else np.nan
            e_tol, e_miss = tol(efda3, y)
            s_tol, s_miss = tol(s2, y)
            pt, rt = S.overlap(s2[y], e_tol, dom), S.overlap(s_tol, efda3[y], dom)
            r |= {"n_both_ptol": pt["n_both"], "precision_tol": pt["precision"], "n_both_rtol": rt["n_both"],
                  "recall_tol": rt["recall"], "missing_efda": ",".join(map(str, e_miss)),
                  "missing_s2": ",".join(map(str, s_miss)), "s2_outside_efda_forest": int((s2[y] & in_aoi & ~forest).sum())}
            rows.append(r)
            pa = np.zeros(len(polys[y]) + 1)
            pa[1:] = polys[y]["area_ha"].to_numpy()
            s_cls = S.size_class(pa[pid[y]])
            e_cls = S.size_class(S.patch_area_ha(efda3[y]))
            for k, lab in enumerate(S.SIZE_LABELS):
                sm, em = s2[y] & dom & (s_cls == k), efda3[y] & dom & (e_cls == k)
                size_rows.append({"set": kind, "year": y, "size": lab, "s2_cells": int(sm.sum()),
                                  "precision0": (sm & efda3[y]).sum() / sm.sum() if sm.any() else np.nan,
                                  "precision_tol": (sm & e_tol).sum() / sm.sum() if sm.any() else np.nan,
                                  "efda_cells": int(em.sum()),
                                  "recall0": (em & s2[y]).sum() / em.sum() if em.any() else np.nan,
                                  "recall_tol": (em & s_tol).sum() / em.sum() if em.any() else np.nan})
            ids_in = set(np.unique(pid[y][dom]).tolist())
            hit_p = set(np.unique(pid[y][dom & e_tol]).tolist())
            cells_per_poly = np.bincount(pid[y].ravel(), minlength=len(polys[y]) + 1)
            el = S.patch_labels(efda3[y])
            areas = np.bincount(el.ravel()) * 0.09
            pl = [p for p in np.unique(el[dom & efda3[y]]).tolist() if p > 0]
            hit_e = set(np.unique(el[dom & efda3[y] & s_tol]).tolist())
            p_cls = S.size_class(polys[y]["area_ha"].to_numpy())
            e_pcls = {p: int(S.size_class([areas[p]])[0]) for p in pl}
            for k, lab in enumerate(S.SIZE_LABELS):
                sel = (np.flatnonzero(p_cls == k) + 1).tolist()
                sel_in = [i for i in sel if i in ids_in]
                pk = [p for p in pl if e_pcls[p] == k]
                obj_rows.append({"set": kind, "year": y, "size": lab, "polygons": len(sel),
                                 "polygons_no_cell": int(sum(cells_per_poly[i] == 0 for i in sel)),
                                 "polygons_in_domain": len(sel_in), "polygons_hit_tol": int(sum(i in hit_p for i in sel_in)),
                                 "efda_patches": len(pk), "efda_patches_hit_tol": int(sum(p in hit_e for p in pk))})
            if kind == "a":                              # extra (not pre-registered): EFDA at unmatched s2forest cells
                un = s2[y] & dom & ~e_tol
                other = np.zeros(shape, bool)
                for k in (y - 1, y, y + 1):
                    if k in inp["efda"]:
                        other |= np.isin(inp["efda"][k], (1, 2))
                older = np.zeros(shape, bool)
                for k in range(y - 6, y - 1):
                    older |= efda3.get(k, none)
                extra.append({"year": y, "s2_cells": int((s2[y] & dom).sum()), "unmatched_tol": int(un.sum()),
                              "efda_agent_1_2_y_pm1": int((un & other).sum()), "efda3_y6_y2": int((un & older).sum()),
                              "no_efda": int((un & ~other & ~older).sum())})
            if kind == "b":
                ec = codes[y][efda3[y] & dom]
                outside.append({"year": y, "efda_cells": int(ec.size)} |
                               {f"code_{c}": int((ec == c).sum()) for c in (0, 1, 2, 3, 4, 5, 255)})
    ov = pd.DataFrame(rows)
    pooled = []
    for kind, g in ov.groupby("set"):
        r = {"set": kind, "precision0": g["n_both"].sum() / g["n_s2"].sum(), "recall0": g["n_both"].sum() / g["n_efda"].sum(),
             "iou0": g["n_both"].sum() / (g["n_s2"].sum() + g["n_efda"].sum() - g["n_both"].sum()),
             "precision_tol": g["n_both_ptol"].sum() / g["n_s2"].sum(), "recall_tol": g["n_both_rtol"].sum() / g["n_efda"].sum()}
        su, eu, dm = np.zeros(shape, bool), np.zeros(shape, bool), np.zeros(shape, bool)
        for y in yrs_b:
            su |= s2[y]
            eu |= efda3[y]
            dm |= dom_of(kind, y)
        pooled.append(r | {f"{k}_anyyear": v for k, v in S.overlap(su, eu, dm).items()})
    ov.round(4).to_csv(tdir / "rm8b_B_overlap.csv", index=False)
    pd.DataFrame(pooled).round(4).to_csv(tdir / "rm8b_B_pooled.csv", index=False)
    pd.DataFrame(size_rows).round(4).to_csv(tdir / "rm8b_B_size.csv", index=False)
    pd.DataFrame(obj_rows).to_csv(tdir / "rm8b_B_objects.csv", index=False)
    pd.DataFrame(outside).to_csv(tdir / "rm8b_B_outside_mask.csv", index=False)
    pd.DataFrame(extra).to_csv(tdir / "rm8b_B_unmatched_extra.csv", index=False)
    typer.echo(ov.round(3).to_string(index=False))
    typer.echo(pd.DataFrame(pooled).round(3).to_string(index=False))
    viz.s2cut_maps(s2, efda3, codes, in_aoi, forest, yrs_b, tf, fdir / "rm8b_cirtes_aoi3.png")
    info = {"aoi_3059": bounds, "s2_years": sorted(s2), "aoi_cells": int(in_aoi.sum()),
            "aoi_forest": int((in_aoi & forest).sum()), "seconds_B": round(time.time() - t0, 1)}
    # --- C: sensitivity of the year-t cut features and of the B_chm_mono class (AOI interior)
    inner = S.inside_3059(tf, shape, bounds, inner_m)
    idx = np.nonzero(inp["inner"] & inp["forest"] & inp["lvm_land"])
    tab, used = FIO.year_rows(cfg, inp, ctx, {}, t)
    in_c = inner[idx]
    info |= {"C_cells_inner_analysis": int(in_c.sum()), "C_min_cells": min_cells}
    typer.echo(f"C: analysis cells (EFDA forest, LVM land) >= {inner_m:.0f} m inside the AOI: {int(in_c.sum())}")
    if in_c.sum() < min_cells:
        typer.echo("C skipped (fewer cells than the PLANS 2.28 rule)")
        (tdir / "rm8b_info.json").write_text(json.dumps(info, indent=1), encoding="utf-8")
        return
    cut_o = {y: efda3[y] for y in range(t - 10, t) if y in efda3}
    f_o = S.cut_features(cut_o, t, shape)
    for k, v in f_o.items():                                     # same rule as the 6b features
        if not np.allclose(v[idx], tab[k].to_numpy(), equal_nan=True):
            raise typer.BadParameter(f"recomputed {k} differs from year_rows")
    chm_all = pd.concat([xr.open_dataset(f, engine="h5netcdf").to_dataframe() for f in sorted(Path(mc.chm_dir).glob("chm_*.nc"))])
    chm_all = chm_all.drop_duplicates("cell_id").set_index("cell_id")
    tab = tab.join(chm_all, on="cell_id")
    with xr.open_dataset(mc.sample, engine="h5netcdf") as ds:
        d = ds.to_dataframe().reset_index(drop=True)
    d = d[d["same_t1"] == 0].reset_index(drop=True).join(chm_all, on="cell_id")
    del chm_all
    for c in M.CHM:
        d.loc[d["year"] < fc.chm_from_year, c] = np.nan
    m_b = M.fit(d[d["year"] < t], M.VARIANTS7B["B_chm_mono"], mc.hgb, mc.seed, M.MONO7B)
    te = d[d["year"] == t].reset_index(drop=True)
    del d
    p_te = M.score(m_b, te)
    thr = {f"top{q}": S.weighted_quantile(p_te, te["w"].to_numpy(), 1 - q / 100) for q in (1, 5, 10)}
    cf = ["cut_dist_t13", "cut_dist_t110", "edge_s_sw_w_t13"]
    chk = te[["cell_id"] + cf].merge(tab[["cell_id"] + cf], on="cell_id", suffixes=("_s", "_b"))
    info |= {"sample_check_rows": len(chk),
             "sample_check_equal": bool(all(np.allclose(chk[c + "_s"], chk[c + "_b"]) for c in cf))}
    sc = in_c & (tab["in_set"].to_numpy() == 1) & (tab["p620_dist_t1"].to_numpy() > 0)
    base = tab[sc].reset_index(drop=True)
    p_o = M.score(m_b, base)
    cls_o = S.classes_fixed(p_o, thr)
    feat_rows, cls_rows, trans_rows = [], [], []
    for scen, years in (("S1", [t - 1]), ("S2", [t - 2, t - 1])):
        for mode in ("reals", "maska"):
            cut_s = dict(cut_o)
            for y in years:
                if y not in s2:
                    raise typer.BadParameter(f"no s2forest run for {y}")
                R = in_aoi if mode == "reals" else in_aoi & ((codes[y] == 1) | s2[y])
                cut_s[y] = (efda3[y] & ~R) | (s2[y] & R)
            f_s = S.cut_features(cut_s, t, shape)
            new = base.copy()
            for k, v in f_s.items():
                new[k] = v[idx][sc]
                a, b = base[k].to_numpy(np.float64), new[k].to_numpy(np.float64)
                ch = a != b
                r = {"scenario": scen, "mode": mode, "feature": k, "cells": len(a), "changed_share": float(ch.mean()),
                     "median_abs_change_changed": float(np.median(np.abs(b - a)[ch])) if ch.any() else 0.0,
                     "median_orig": float(np.median(a)), "median_new": float(np.median(b))}
                if k.startswith("cut_dist"):
                    r |= {"abs_gt100_share": float((np.abs(b - a) > 100).mean()), "increase_share": float((b > a).mean()),
                          "decrease_share": float((b < a).mean())}
                else:
                    r |= {"flip_0to1": int(((a == 0) & (b == 1)).sum()), "flip_1to0": int(((a == 1) & (b == 0)).sum()),
                          "share_1_orig": float(a.mean()), "share_1_new": float(b.mean())}
                feat_rows.append(r)
            p_s = M.score(m_b, new)
            cls_s = S.classes_fixed(p_s, thr)
            top = (cls_o <= 3) | (cls_s <= 3)
            chg = cls_o != cls_s
            cls_rows.append({"scenario": scen, "mode": mode, "cells": len(p_o),
                             "spearman_p": float(pd.Series(p_o).corr(pd.Series(p_s), method="spearman")),
                             "median_ratio_p": float(np.median(p_s / p_o)), "p_changed_share": float((p_s != p_o).mean()),
                             "class_changed_share_all": float(chg.mean()), "top10_either": int(top.sum()),
                             "top10_class_changed": int((top & chg).sum()),
                             "top10_class_changed_share": float((top & chg).sum() / top.sum()) if top.any() else np.nan,
                             "top10_orig": int((cls_o <= 3).sum()), "top10_new": int((cls_s <= 3).sum()),
                             "enter_top10": int(((cls_o == 4) & (cls_s <= 3)).sum()),
                             "leave_top10": int(((cls_o <= 3) & (cls_s == 4)).sum())})
            ct = pd.crosstab(pd.Series(cls_o, name="orig"), pd.Series(cls_s, name="new")).reindex(
                index=[1, 2, 3, 4], columns=[1, 2, 3, 4], fill_value=0)
            for o_ in ct.index:
                trans_rows.append({"scenario": scen, "mode": mode, "orig": int(o_)} | {f"new_{c}": int(ct.loc[o_, c]) for c in ct.columns})
    pd.DataFrame(feat_rows).round(4).to_csv(tdir / "rm8b_C_features.csv", index=False)
    pd.DataFrame(cls_rows).round(4).to_csv(tdir / "rm8b_C_classes.csv", index=False)
    pd.DataFrame(trans_rows).to_csv(tdir / "rm8b_C_transitions.csv", index=False)
    info |= {"C_scored": int(sc.sum()), "C_thresholds_p": thr,
             "C_class_counts_orig": {int(k): int(v) for k, v in zip(*np.unique(cls_o, return_counts=True))},
             "C_efda_hist_years": used.get("efda_hist", []), "seconds": round(time.time() - t0, 1)}
    (tdir / "rm8b_info.json").write_text(json.dumps(info, indent=1), encoding="utf-8")
    typer.echo(pd.DataFrame(feat_rows).round(3).to_string(index=False))
    typer.echo(pd.DataFrame(cls_rows).round(3).to_string(index=False))
    typer.echo(json.dumps(info, indent=1))
    _metadata(cfg, "s2cut", info)


CUT_FEATS = ["cut_dist_t13", "cut_dist_t110", "edge_s_sw_w_t13", "years_since_dist"]


@app.command("cut-importance")
def cut_importance(config: Path = ConfigArg,
                   n_jobs: int = typer.Option(4, help="parallel blocks / bootstrap evaluations"),
                   n_boot: int = typer.Option(0, help="override n_boot (smoke test only)"),
                   years: str = typer.Option("2023,2024", help="test years (PLANS 2.29: 2023, 2024)")):
    """Stage 8c (user 2026-11-30; PLANS 2.29; laptop, no downloads): importance of fresh EFDA cut data for B_chm_mono.
    Variants on the 7b sample with the 7b hyper-parameters: (a) full; (b) EFDA year s-1 missing for every row of year s
    (2026 map); (c) EFDA years s-1, s-2 missing (2027 map); (d) without the four cut / history features. The four
    features of (b), (c) are recomputed per 20 km block with the 6b rule (check: (a) recomputed == sample). Expanding
    window, test years 2023 and 2024, cluster bootstrap over the blocks, pairs (b)-(a), (c)-(a), (d)-(a)."""
    import time

    import xarray as xr
    from joblib import Parallel, delayed

    from . import features_io as FIO
    from . import models as M
    from . import viz

    t_start = time.time()
    cfg = load_config(config)
    mc = cfg.models
    tdir, fdir = cfg.run_dir / "tables", cfg.run_dir / "figures"
    for p in (tdir, fdir):
        p.mkdir(parents=True, exist_ok=True)
    nb = n_boot or mc.n_boot
    test_years = [int(y) for y in years.split(",")]
    with xr.open_dataset(mc.sample, engine="h5netcdf") as ds:
        d = ds.to_dataframe().reset_index(drop=True)
    blocks = FIO.latvia_blocks(cfg)
    drops = {"a": 0, "b": 1, "c": 2}
    fpath = cfg.run_dir / "feats_8c.nc"
    if not fpath.exists():
        t0 = time.time()
        groups = {k: g.index.to_numpy() for k, g in d.groupby("block")}
        res = Parallel(n_jobs=n_jobs, verbose=5)(delayed(FIO.efda_cut_rows)(
            cfg, blocks[k], d.loc[ix, "cell_id"].to_numpy(np.int64), d.loc[ix, "year"].to_numpy(), drops) for k, ix in groups.items())
        cols = {f"{v}_{f}": np.full(len(d), np.nan, np.float32) for v in drops for f in CUT_FEATS}
        for (k, ix), r in zip(groups.items(), res):
            for v in drops:
                for f in CUT_FEATS:
                    cols[f"{v}_{f}"][ix] = r[v][f]
        enc = {c: {"zlib": True, "complevel": 4} for c in cols}
        xr.Dataset({c: ("row", a) for c, a in cols.items()}).to_netcdf(fpath.with_suffix(".part"), engine="h5netcdf", encoding=enc)
        fpath.with_suffix(".part").replace(fpath)
        typer.echo(f"features recomputed: {time.time() - t0:.0f} s")
    with xr.open_dataset(fpath, engine="h5netcdf") as ds:
        rc = ds.to_dataframe().reset_index(drop=True)
    # --- checks: (a) recomputed == sample; years_since_dist unchanged in (b), (c) (in_set rows: >= 6 years)
    checks = {}
    for f in CUT_FEATS:
        checks[f"a_equal_{f}"] = bool(np.allclose(rc[f"a_{f}"].to_numpy(), d[f].to_numpy(np.float32), equal_nan=True))
    for v in ("b", "c"):
        checks[f"{v}_years_since_dist_unchanged"] = bool(np.array_equal(rc[f"{v}_years_since_dist"].to_numpy(), rc["a_years_since_dist"].to_numpy()))
    typer.echo(json.dumps(checks))
    if not all(v for k, v in checks.items() if k.startswith("a_equal")):
        typer.echo("STOP: recomputed features differ from the 7b sample (PLANS 2.29)")
        raise typer.Exit(5)
    # --- how much the features change (main-label rows)
    ch = []
    main = (d["same_t1"] == 0).to_numpy()
    for v in ("b", "c"):
        for t in sorted(d["year"].unique()):
            m = main & (d["year"] == t).to_numpy()
            r = {"variant": v, "year": int(t), "rows": int(m.sum())}
            for f in CUT_FEATS[:3]:
                a, b = rc.loc[m, f"a_{f}"].to_numpy(np.float64), rc.loc[m, f"{v}_{f}"].to_numpy(np.float64)
                r[f"{f}_changed"] = float((a != b).mean())
                if f.startswith("cut_dist"):
                    r[f"{f}_gt100"] = float((np.abs(b - a) > 100).mean())
                    r[f"{f}_median_a"], r[f"{f}_median_new"] = float(np.median(a)), float(np.median(b))
                else:
                    r[f"{f}_share_a"], r[f"{f}_share_new"] = float(a.mean()), float(b.mean())
            ch.append(r)
    pd.DataFrame(ch).round(4).to_csv(tdir / "rm8c_feature_change.csv", index=False)
    # --- models
    chm = pd.concat([xr.open_dataset(f, engine="h5netcdf").to_dataframe() for f in sorted(Path(mc.chm_dir).glob("chm_*.nc"))])
    d = d.merge(chm.drop_duplicates("cell_id"), on="cell_id", how="left")      # merge keeps the row order of d
    for c in M.CHM:
        d.loc[d["year"] < cfg.features.chm_from_year, c] = np.nan
    for v in ("b", "c"):
        for f in CUT_FEATS:
            d[f"{v}_{f}"] = rc[f"{v}_{f}"].to_numpy()
    del rc, chm
    d["new"] = d["p620_dist_t1"] > mc.new_focus_m
    dl = d[d["same_t1"] == 0].reset_index(drop=True)
    del d
    full = M.VARIANTS7B["B_chm_mono"]
    feats_d = [f for f in full if f not in CUT_FEATS]
    acc = {"metrics": [], "paired": [], "sizes": []}
    subsets = {"visi": None, "jaunie": "new"}
    for t in test_years:
        t0 = time.time()
        test = dl[dl["year"] == t].reset_index(drop=True)
        pool = dl[dl["year"] < t]
        y, g, w = test["label"].to_numpy(), test["block"].to_numpy(), test["w"].to_numpy(np.float64)
        acc["sizes"].append({"year": t, "train_rows": len(pool), "train_pos": int(pool["label"].sum()), "test_rows": len(test),
                             "test_pos": int(y.sum()), "test_new_pos": int(test.loc[test["new"], "label"].sum()),
                             "blocks": int(test["block"].nunique())})
        scores, fitinfo = {}, {}
        for v in ("a", "b", "c", "d"):
            feats = feats_d if v == "d" else full

            def frame(x):
                f = x[feats + ["label", "w"]].copy()
                if v in ("b", "c"):
                    for c in CUT_FEATS:
                        f[c] = x[f"{v}_{c}"].to_numpy()
                return f
            m = M.fit(frame(pool), feats, mc.hgb, mc.seed, M.MONO7B)
            scores[v] = M.score(m, frame(test))
            fitinfo[v] = m.feats_
        tasks = []
        for v, s in scores.items():
            for sub, col in subsets.items():
                mk = np.ones(len(test), bool) if col is None else test[col].to_numpy()
                tasks.append(({"year": t, "subset": sub, "variant": v}, "ev", (y[mk], s[mk], None, g[mk], w[mk])))
        for v in ("b", "c", "d"):
            for sub, col in subsets.items():
                mk = np.ones(len(test), bool) if col is None else test[col].to_numpy()
                tasks.append(({"year": t, "subset": sub, "base": "a", "variant": v}, "pd",
                              (y[mk], scores["a"][mk], scores[v][mk], g[mk], w[mk])))

        def one(kind, yy, a, bb, gg, ww):
            return M.evaluate(yy, a, gg, nb, mc.seed + t, ww) if kind == "ev" else M.paired_diff(yy, a, bb, gg, nb, mc.seed + t, w=ww)
        res = Parallel(n_jobs=n_jobs)(delayed(one)(k, *p) for _, k, p in tasks)
        for (keys, kind, _), r in zip(tasks, res):
            acc["metrics" if kind == "ev" else "paired"].append(keys | r)
        for k, v in acc.items():
            pd.DataFrame(v).round(6).to_csv(tdir / f"rm8c_{k}.csv", index=False)
        typer.echo(f"test {t}: {time.time() - t0:.0f} s; feats d = {fitinfo['d']}")
    pair = pd.DataFrame(acc["paired"])
    met = pd.DataFrame(acc["metrics"])
    # --- decision rule (PLANS 2.29): (c)-(a), new foci, top-10 % hits < -2 pp and CI upper < 0 in >= 1 test year
    rule = pair[(pair["variant"] == "c") & (pair["subset"] == "jaunie")]
    hit = (rule["d_hit10"] < -0.02) & (rule["d_hit10_hi"] < 0)
    decision = {"years_meeting_rule": rule.loc[hit, "year"].astype(int).tolist(), "cut_data_needed_2027": bool(hit.any())}
    # --- reproduction of the 7b B_chm_mono metrics by (a)
    ref = Path(mc.sample).parent / "rm7b_metrics_bchm.csv"
    repro = {}
    if ref.exists():
        r7 = pd.read_csv(ref)
        r7 = r7[(r7["model"] == "B_chm_mono") & (r7["labels"] == "izsl")]
        for t in test_years:
            for sub in subsets:
                a = met[(met["variant"] == "a") & (met["year"] == t) & (met["subset"] == sub)].iloc[0]
                b = r7[(r7["year"] == t) & (r7["subset"] == sub)]
                if len(b):
                    repro[f"{t}_{sub}"] = {k: [round(float(a[k]), 6), round(float(b.iloc[0][k]), 6)] for k in ("ap_ratio", "hit10")}
    fig = viz.cut_importance(pair, fdir / "rm8c_cirsu_nozime.png")
    info = {"test_years": test_years, "n_boot": nb, "checks": checks, "decision": decision, "repro_7b": repro,
            "feats_full": full, "feats_d": feats_d, "drops": drops, "seconds": round(time.time() - t_start, 1), "figure": str(fig)}
    (tdir / "rm8c_info.json").write_text(json.dumps(info, indent=1), encoding="utf-8")
    typer.echo(pair[["year", "subset", "variant", "d_ap_ratio", "d_ap_ratio_lo", "d_ap_ratio_hi", "d_hit10", "d_hit10_lo", "d_hit10_hi"]].round(4).to_string(index=False))
    typer.echo(json.dumps({k: info[k] for k in ("decision", "repro_7b", "seconds")}, indent=1))
    _metadata(cfg, "cut_importance", {k: info[k] for k in ("test_years", "n_boot", "decision", "seconds")})


@app.command("chm-ablation")
def chm_ablation(config: Path = ConfigArg,
                 n_jobs: int = typer.Option(6, help="parallel bootstrap evaluations"),
                 n_boot: int = typer.Option(0, help="override n_boot (smoke test only)"),
                 years: str = typer.Option("2021,2022,2023,2024", help="test years (PLANS 2.30: 2021-2024)")):
    """Stage 9a (user 2026-12-03; PLANS 2.30; laptop, no downloads): is the B_chm_mono gain CHM or the era indicator
    (CHM NaN before 2020)? On the 7b sample with the 7b hyper-parameters, per test year: B_mono, B_chm_mono (7b
    reference); (i) B_era_mono = B + era (year >= 2020); (ii) B_mono_20 / B_chm_mono_20 trained on 2020 <= year < t
    only; (iii) B_chm_imp_mono = CHM of the cell also before 2020. Paired differences on the same cluster-bootstrap
    replicates; decision rule: (ii) and (iii) new-focus top-10 % hits CI lower > 0 in >= 3 of 4 years."""
    import time

    import xarray as xr
    from joblib import Parallel, delayed

    from . import models as M
    from . import viz

    t_start = time.time()
    cfg = load_config(config)
    mc = cfg.models
    tdir, fdir = cfg.run_dir / "tables", cfg.run_dir / "figures"
    for p in (tdir, fdir):
        p.mkdir(parents=True, exist_ok=True)
    nb = n_boot or mc.n_boot
    test_years = [int(y) for y in years.split(",")]
    y0 = cfg.features.chm_from_year
    with xr.open_dataset(mc.sample, engine="h5netcdf") as ds:
        d = ds.to_dataframe().reset_index(drop=True)
    chm = pd.concat([xr.open_dataset(f, engine="h5netcdf").to_dataframe() for f in sorted(Path(mc.chm_dir).glob("chm_*.nc"))])
    d = d.merge(chm.drop_duplicates("cell_id"), on="cell_id", how="left")      # merge keeps the row order of d
    del chm
    for c in M.CHM:
        d[c + "_imp"] = d[c]                                                   # (iii): the same measurement every year
        d.loc[d["year"] < y0, c] = np.nan                                      # 7b rule
    d["era"] = (d["year"] >= y0).astype(np.float32)                            # (i)
    d = d.merge(_chm_years(mc)[["cell_id", "chm_year"]], on="cell_id", how="left")
    d["new"] = d["p620_dist_t1"] > mc.new_focus_m
    dl = d[d["same_t1"] == 0].reset_index(drop=True)
    del d
    acc = {"metrics": [], "paired": [], "sizes": []}
    subsets = {"visi": None, "jaunie": "new"}
    for t in test_years:
        t0 = time.time()
        test = dl[dl["year"] == t].reset_index(drop=True)
        pool = dl[dl["year"] < t]
        pool20 = pool[pool["year"] >= y0]
        y, g, w = test["label"].to_numpy(), test["block"].to_numpy(), test["w"].to_numpy(np.float64)
        has = pool[M.CHM_IMP[0]].notna().to_numpy()
        cy = pool["chm_year"].fillna(0).to_numpy()
        acc["sizes"].append({"year": t, "train_rows": len(pool), "train_pos": int(pool["label"].sum()),
                             "train20_rows": len(pool20), "train20_pos": int(pool20["label"].sum()),
                             "test_rows": len(test), "test_pos": int(y.sum()),
                             "test_new_pos": int(test.loc[test["new"], "label"].sum()), "blocks": int(test["block"].nunique()),
                             "train_chm_rows": int(has.sum()),
                             "train_chm_image_ge_row_year": int((has & (cy >= pool["year"].to_numpy())).sum()),
                             "train_chm_image_unknown": int((has & (cy == 0)).sum()),
                             "test_chm_image_ge_row_year": int((test[M.CHM[0]].notna() & (test["chm_year"].fillna(0) >= t)).sum())})
        scores, fitinfo = {}, {}
        for v, feats in M.VARIANTS9A.items():
            m = M.fit(pool20 if v.endswith("_20") else pool, feats, mc.hgb, mc.seed, M.MONO7B)
            scores[v] = M.score(m, test)
            fitinfo[v] = m.feats_
        tasks = []
        for v, s in scores.items():
            for sub, col in subsets.items():
                mk = np.ones(len(test), bool) if col is None else test[col].to_numpy()
                tasks.append(({"year": t, "subset": sub, "model": v}, "ev", (y[mk], s[mk], None, g[mk], w[mk])))
        for pn, (a, b) in M.PAIRS9A.items():
            for sub, col in subsets.items():
                mk = np.ones(len(test), bool) if col is None else test[col].to_numpy()
                tasks.append(({"year": t, "subset": sub, "pair": pn, "base": a, "model": b}, "pd",
                              (y[mk], scores[a][mk], scores[b][mk], g[mk], w[mk])))

        def one(kind, yy, a, bb, gg, ww):
            return M.evaluate(yy, a, gg, nb, mc.seed + t, ww) if kind == "ev" else M.paired_diff(yy, a, bb, gg, nb, mc.seed + t, w=ww)
        res = Parallel(n_jobs=n_jobs)(delayed(one)(k, *p) for _, k, p in tasks)
        for (keys, kind, _), r in zip(tasks, res):
            acc["metrics" if kind == "ev" else "paired"].append(keys | r)
        for k, v in acc.items():
            out = tdir / f"rm9a_{k}.csv"
            pd.DataFrame(v).round(6).to_csv(out.with_suffix(".part"), index=False)
            out.with_suffix(".part").replace(out)
        typer.echo(f"test {t}: {time.time() - t0:.0f} s; feats {json.dumps({k: len(f) for k, f in fitinfo.items()})}")
    pair = pd.DataFrame(acc["paired"])
    met = pd.DataFrame(acc["metrics"])
    decision = {"hit10": M.chm_rule(pair, "d_hit10"), "ap_ratio": M.chm_rule(pair, "d_ap_ratio")}
    # --- reproduction of the 7b B_mono / B_chm_mono metrics and of the 7b pair
    repro = {}
    ref, refp = Path(mc.sample).parent / "rm7b_metrics_bchm.csv", Path(mc.sample).parent / "rm7b_paired_bchm.csv"
    if ref.exists() and refp.exists():
        r7, p7 = pd.read_csv(ref), pd.read_csv(refp)
        r7 = r7[r7["labels"] == "izsl"]
        mx = 0.0
        for t in test_years:
            for sub in subsets:
                for v in ("B_mono", "B_chm_mono"):
                    a = met[(met["model"] == v) & (met["year"] == t) & (met["subset"] == sub)].iloc[0]
                    b = r7[(r7["model"] == v) & (r7["year"] == t) & (r7["subset"] == sub)]
                    if len(b):
                        mx = max(mx, *(abs(float(a[k]) - float(b.iloc[0][k])) for k in ("ap_ratio", "hit10", "hit5")))
                a = pair[(pair["pair"] == "7b") & (pair["year"] == t) & (pair["subset"] == sub)].iloc[0]
                b = p7[(p7["year"] == t) & (p7["subset"] == sub)]
                if len(b):
                    mx = max(mx, *(abs(float(a[k]) - float(b.iloc[0][k])) for k in ("d_hit10", "d_hit10_lo", "d_hit10_hi", "d_ap_ratio")))
        repro = {"max_abs_diff_vs_7b": mx}
    fig = viz.chm_ablation(pair, fdir / "rm9a_chm_ablacija.png")
    info = {"test_years": test_years, "n_boot": nb, "decision": decision, "repro_7b": repro, "variants": M.VARIANTS9A,
            "pairs": M.PAIRS9A, "chm_from_year": y0, "seconds": round(time.time() - t_start, 1), "figure": str(fig)}
    (tdir / "rm9a_info.json").write_text(json.dumps(info, indent=1), encoding="utf-8")
    typer.echo(pair[["year", "subset", "pair", "d_ap_ratio", "d_ap_ratio_lo", "d_ap_ratio_hi", "d_hit10", "d_hit10_lo", "d_hit10_hi"]].round(4).to_string(index=False))
    typer.echo(json.dumps({k: info[k] for k in ("decision", "repro_7b", "seconds")}, indent=1))
    _metadata(cfg, "chm_ablation", {k: info[k] for k in ("test_years", "n_boot", "decision", "seconds")})
