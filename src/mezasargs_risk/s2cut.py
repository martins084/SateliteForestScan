"""Stage 8b (user 2026-11-30; PLANS 2.28): s2forest v0.2 "cut" polygons as a stand-in for EFDA class 3 (harvest).

Everything on the EFDA v3.0 30 m grid (EPSG:3035). A cell is an s2forest cut when a polygon covers its centre; it is
in the s2forest analysed mask when the 10 m mask pixel at its centre has code 1. Pure functions; I/O is in cli.py.
"""

from __future__ import annotations

import numpy as np
import rasterio
from pyproj import Transformer
from rasterio.enums import Resampling
from rasterio.features import rasterize
from rasterio.warp import reproject
from scipy import ndimage

from . import features as F

SIZE_BINS = [0.0, 0.5, 2.0, np.inf]
SIZE_LABELS = ["< 0,5 ha", "0,5–2 ha", "> 2 ha"]


def size_class(ha) -> np.ndarray:
    """0: < 0.5 ha, 1: 0.5-2 ha, 2: >= 2 ha (any array shape)."""
    return np.digitize(np.asarray(ha, float), SIZE_BINS[1:-1])


def centre_cells(geoms, tf, shape) -> np.ndarray:
    """Bool raster: a geometry covers the cell centre."""
    geoms = [g for g in geoms if g is not None and not g.is_empty]
    if not geoms:
        return np.zeros(shape, bool)
    return rasterize(((g, 1) for g in geoms), out_shape=shape, transform=tf, fill=0, dtype="uint8") == 1


def polygon_ids(geoms, tf, shape) -> np.ndarray:
    """int32 raster: index + 1 of the polygon covering the cell centre (0 = none)."""
    pairs = [(g, i + 1) for i, g in enumerate(geoms) if g is not None and not g.is_empty]
    if not pairs:
        return np.zeros(shape, np.int32)
    return rasterize(pairs, out_shape=shape, transform=tf, fill=0, dtype="int32")


def codes_at_centres(path, tf, shape, nodata: int = 255) -> np.ndarray:
    """s2forest forest_mask.tif codes (10 m, EPSG:3059) at the 30 m cell centres (nearest pixel)."""
    out = np.full(shape, nodata, np.uint8)
    with rasterio.open(path) as s:
        reproject(rasterio.band(s, 1), out, dst_transform=tf, dst_crs="EPSG:3035", resampling=Resampling.nearest,
                  src_nodata=None, dst_nodata=nodata)
    return out


def inside_3059(tf, shape, bounds, inset: float = 0.0) -> np.ndarray:
    """Cells whose centre lies inside the LKS-92 box `bounds` shrunk by `inset` metres."""
    rows, cols = np.indices(shape)
    xs, ys = rasterio.transform.xy(tf, rows.ravel(), cols.ravel())
    x, y = Transformer.from_crs(3035, 3059, always_xy=True).transform(np.asarray(xs), np.asarray(ys))
    x0, y0, x1, y1 = bounds
    return ((x >= x0 + inset) & (x < x1 - inset) & (y >= y0 + inset) & (y < y1 - inset)).reshape(shape)


def overlap(s: np.ndarray, e: np.ndarray, dom: np.ndarray) -> dict:
    """Cell counts and precision / recall / IoU of `s` (s2forest) against `e` (EFDA) inside `dom`."""
    s, e = s & dom, e & dom
    ns, ne, nb, nu = int(s.sum()), int(e.sum()), int((s & e).sum()), int((s | e).sum())
    return {"n_s2": ns, "n_efda": ne, "n_both": nb,
            "precision": nb / ns if ns else np.nan, "recall": nb / ne if ne else np.nan, "iou": nb / nu if nu else np.nan}


def patch_area_ha(m: np.ndarray) -> np.ndarray:
    """Area (ha) of the 8-connected patch each True cell belongs to (0 elsewhere)."""
    lab, n = ndimage.label(m, structure=np.ones((3, 3), int))
    if n == 0:
        return np.zeros(m.shape, np.float32)
    cnt = np.bincount(lab.ravel())
    a = (cnt[lab] * F.CELL_HA).astype(np.float32)
    a[lab == 0] = 0
    return a


def patch_labels(m: np.ndarray) -> np.ndarray:
    return ndimage.label(m, structure=np.ones((3, 3), int))[0]


def cut_features(cut: dict[int, np.ndarray], t: int, shape) -> dict[str, np.ndarray]:
    """`cut_dist_t13`, `cut_dist_t110`, `edge_s_sw_w_t13` of year t from yearly cut masks (same rule as
    `features.year_features`: t-3..t-1 and t-10..t-1)."""
    c13, c110 = np.zeros(shape, bool), np.zeros(shape, bool)
    for y in range(t - 10, t):
        if y in cut:
            c110 |= cut[y]
            if y >= t - 3:
                c13 |= cut[y]
    return {"cut_dist_t13": F.dist_to(c13), "cut_dist_t110": F.dist_to(c110), "edge_s_sw_w_t13": F.south_edge(c13)}


def weighted_quantile(x: np.ndarray, w: np.ndarray, q: float) -> float:
    o = np.argsort(x)
    x, cw = np.asarray(x)[o], np.cumsum(np.asarray(w, float)[o])
    return float(x[np.searchsorted(cw, q * cw[-1], side="left")])


def classes_fixed(p: np.ndarray, thr: dict[str, float]) -> np.ndarray:
    """1 top 1 %, 2 1-5 %, 3 5-10 %, 4 rest, by fixed probability thresholds (`top1`, `top5`, `top10`)."""
    return np.select([p >= thr["top1"], p >= thr["top5"], p >= thr["top10"]], [1, 2, 3], default=4).astype(np.uint8)
