"""Build a fictional sampling frame and draw the baseline sample.

Design: stratified (Ouest, Centre) two-stage cluster sample.
Stage 1: sites drawn with probability proportional to size (systematic PPS).
Stage 2: a fixed number of households per site by systematic random sampling.
All sites are invented. Commune centroids are approximate and only used to
place simulated GPS points.
"""
import math
import numpy as np
import pandas as pd

SEED = 2026
N_SITES = {"ouest": 24, "centre": 16}
SITES_DRAWN = {"ouest": 12, "centre": 12}
HH_TARGET = 327  # per stratum, see file 12 section 7
COMMUNES = {
    "ouest": {
        "port_au_prince": (18.54, -72.34), "delmas": (18.55, -72.30),
        "croix_des_bouquets": (18.58, -72.23), "tabarre": (18.58, -72.27),
        "cite_soleil": (18.58, -72.33), "carrefour": (18.53, -72.40),
        "petion_ville": (18.51, -72.29), "gressier": (18.54, -72.53),
        "leogane": (18.51, -72.63), "cabaret": (18.73, -72.42),
        "arcahaie": (18.77, -72.51),
    },
    "centre": {
        "hinche": (19.15, -72.01), "mirebalais": (18.83, -72.10),
        "lascahobas": (18.83, -71.94), "saut_d_eau": (18.82, -72.20),
        "thomonde": (19.02, -71.96), "belladere": (18.86, -71.78),
        "boucan_carre": (18.97, -72.08),
    },
}


def build_frame(rng):
    rows, k = [], 1
    for dept, n in N_SITES.items():
        communes = list(COMMUNES[dept])
        for _ in range(n):
            commune = rng.choice(communes)
            lat, lon = COMMUNES[dept][commune]
            rows.append({
                "site_id": f"S{k:03d}", "department": dept, "commune": commune,
                "site_type": "idp_site" if rng.random() < 0.7 else "host",
                "households": int(np.clip(rng.lognormal(5.6, 0.6), 60, 1500)),
                "lat": round(lat + rng.normal(0, 0.01), 5),
                "lon": round(lon + rng.normal(0, 0.01), 5),
            })
            k += 1
    return pd.DataFrame(rows)


def pps_systematic(sizes, m, rng):
    """Systematic PPS over units all smaller than the interval."""
    cum = np.cumsum(sizes)
    step = cum[-1] / m
    start = rng.uniform(0, step)
    points = start + step * np.arange(m)
    return np.searchsorted(cum, points, side="right")


def select_sites(f, m, rng):
    """PPS without replacement: sites at least as large as the sampling
    interval are taken with certainty (p=1), the rest by systematic PPS.
    Returns {row index: inclusion probability}."""
    chosen, pool, left = {}, f.copy(), m
    while True:
        interval = pool.households.sum() / left
        big = pool[pool.households >= interval]
        if big.empty:
            break
        for i in big.index:
            chosen[i] = 1.0
        pool, left = pool.drop(big.index), left - len(big)
        if left == 0:
            return chosen
    total = pool.households.sum()
    for pos in pps_systematic(pool.households.to_numpy(), left, rng):
        i = pool.index[pos]
        chosen[i] = left * pool.households[i] / total
    if len(chosen) != m:
        raise ValueError("site selection did not return m distinct sites")
    return chosen


def draw_sample(frame, rng):
    out = []
    for dept, m in SITES_DRAWN.items():
        f = frame[frame.department == dept].reset_index(drop=True)
        take = math.ceil(HH_TARGET / m)
        for i, p_site in select_sites(f, m, rng).items():
            s = f.loc[i]
            p_hh = take / s.households
            step = s.households / take
            start = rng.uniform(0, step)
            for j in range(take):
                out.append({
                    "hh_key": f"{s.site_id}-{int(start + j * step) + 1:04d}",
                    "site_id": s.site_id, "department": dept, "commune": s.commune,
                    "site_type": s.site_type, "lat": s.lat, "lon": s.lon,
                    "p_site": p_site, "p_hh": p_hh,
                    "design_weight": 1 / (p_site * p_hh),
                })
    return pd.DataFrame(out)


if __name__ == "__main__":
    import os
    rng = np.random.default_rng(SEED)
    os.makedirs("data", exist_ok=True)
    frame = build_frame(rng)
    sample = draw_sample(frame, rng)
    frame.to_csv("data/frame_sites.csv", index=False)
    sample.to_csv("data/sample_households.csv", index=False)
    print(f"frame: {len(frame)} sites, sample: {len(sample)} households")
    print(sample.groupby("department").agg(sites=("site_id", "nunique"), hh=("hh_key", "size"),
                                           weight_sum=("design_weight", "sum")).round(0))
    print(frame.groupby("department").households.sum().rename("frame_households"))
