"""Simulate baseline survey responses for the sampled households.

Field names match forms/rhp_baseline_household.xlsx. Known data quality
problems are injected on purpose and logged in data/dq_truth.csv so the
cleaning checks can be scored against them later. SIMULATED DATA ONLY.
"""
import uuid
from datetime import datetime, timedelta
import numpy as np
import pandas as pd

SEED = 2027
NONRESPONSE = 0.10
REFUSAL = 0.03
START_DATE = datetime(2026, 11, 3, 8, 0)
FCS_W = {"fcs_staples": 2, "fcs_pulses": 3, "fcs_veg": 1, "fcs_fruit": 1,
         "fcs_protein": 4, "fcs_dairy": 4, "fcs_sugar": 0.5, "fcs_oil": 0.5}
RCSI_W = {"rcsi_lessqlty": 1, "rcsi_borrow": 2, "rcsi_mealsize": 1,
          "rcsi_mealadult": 3, "rcsi_mealnb": 1}
CHANNELS = ["radio", "whatsapp", "leader", "door", "board"]


def days(rng, mean):
    return int(np.clip(rng.binomial(7, np.clip(mean / 7, 0, 1)), 0, 7))


def one_household(row, rng, site_effect, enum, t0):
    r = {"hh_key": row.hh_key, "enum_id": enum, "consent": "yes",
         "department": row.department, "commune": row.commune,
         "site_id": row.site_id, "site_type": row.site_type}
    r["gps"] = f"{row.lat + rng.normal(0, 0.003):.6f} {row.lon + rng.normal(0, 0.003):.6f} 0 10"
    idp = row.site_type == "idp_site"
    r["hh_size"] = int(min(30, 1 + rng.poisson(4.2)))
    r["head_sex"] = "female" if rng.random() < (0.52 if idp else 0.40) else "male"
    r["head_age"] = int(np.clip(rng.normal(42, 12), 18, 90))
    r["displaced"] = "yes" if rng.random() < (0.95 if idp else 0.30) else "no"
    if r["displaced"] == "yes":
        r["displaced_months"] = int(np.clip(rng.gamma(2, 6), 0, 120))
    # latent food insecurity: higher = worse
    z = (site_effect + 0.35 * idp + 0.25 * (r["head_sex"] == "female")
         + 0.3 * (row.department == "ouest") + rng.normal(0, 0.6))
    means = {"fcs_staples": 6.3, "fcs_pulses": 2.6 - 1.2 * z, "fcs_veg": 3.0 - z,
             "fcs_fruit": 1.5 - 0.6 * z, "fcs_protein": 1.3 - 0.9 * z,
             "fcs_dairy": 0.8 - 0.4 * z, "fcs_sugar": 5.0 - 0.5 * z,
             "fcs_oil": 5.5 - 0.5 * z, "fcs_condiments": 6.0}
    for k, m in means.items():
        r[k] = days(rng, m)
    r["fcs_score"] = sum(FCS_W[k] * r[k] for k in FCS_W)
    rmeans = {"rcsi_lessqlty": 2.5 + 1.5 * z, "rcsi_borrow": 1.2 + 1.0 * z,
              "rcsi_mealsize": 2.0 + 1.4 * z, "rcsi_mealadult": 1.0 + 1.0 * z,
              "rcsi_mealnb": 1.8 + 1.3 * z}
    for k, m in rmeans.items():
        r[k] = days(rng, m)
    r["rcsi_score"] = sum(RCSI_W[k] * r[k] for k in RCSI_W)
    r["water_source"] = rng.choice(["piped", "kiosk", "well", "spring", "surface", "other"],
                                   p=[0.15, 0.35, 0.25, 0.1, 0.1, 0.05] if idp else [0.3, 0.2, 0.3, 0.1, 0.07, 0.03])
    lpd = float(np.clip(rng.lognormal(np.log(13 if idp else 17) - 0.15 * z, 0.45), 2, 80))
    r["water_litres"] = round(lpd * r["hh_size"], 1)
    r["water_lpd"] = round(r["water_litres"] / r["hh_size"], 2)
    p_hw = np.clip(0.45 - 0.12 * z, 0.05, 0.9)
    r["hw_observed"] = rng.choice(["soap_water", "water_only", "soap_only", "none", "not_seen"],
                                  p=[p_hw, (1 - p_hw) * 0.4, (1 - p_hw) * 0.1, (1 - p_hw) * 0.35, (1 - p_hw) * 0.15])
    r["shelter"] = rng.choice(["tent", "makeshift", "collective", "host_house"], p=[0.35, 0.35, 0.25, 0.05]) if idp \
        else rng.choice(["house", "host_house", "makeshift"], p=[0.7, 0.2, 0.1])
    k = rng.integers(1, 3)
    r["info_channel"] = " ".join(sorted(rng.choice(CHANNELS, size=k, replace=False, p=[0.3, 0.35, 0.15, 0.12, 0.08])))
    r["complaint_aware"] = "yes" if rng.random() < 0.45 else "no"
    dur = max(18, rng.normal(38, 8))
    r["start"], r["end"] = t0, t0 + timedelta(minutes=dur)
    return r


def simulate(sample, rng):
    sites = sample.site_id.unique()
    site_effect = dict(zip(sites, rng.normal(0, 0.5, len(sites))))
    enums = [f"E{i:02d}" for i in range(1, 9)]
    site_enum = {s: enums[i % 8] for i, s in enumerate(sites)}
    rows, day = [], {}
    for _, row in sample.iterrows():
        if rng.random() < NONRESPONSE:
            continue
        n = day.setdefault(row.site_id, 0)
        day[row.site_id] = n + 1
        site_day = list(sites).index(row.site_id) // 2
        t0 = START_DATE + timedelta(days=site_day, minutes=45 * (n % 9))
        if rng.random() < REFUSAL:
            rows.append({"hh_key": row.hh_key, "enum_id": site_enum[row.site_id], "consent": "no",
                         "start": t0, "end": t0 + timedelta(minutes=3)})
            continue
        rows.append(one_household(row, rng, site_effect[row.site_id], site_enum[row.site_id], t0))
    df = pd.DataFrame(rows)
    df["instance_id"] = [f"uuid:{uuid.UUID(int=int(rng.integers(0, 2**63)) << 64 | i)}" for i in range(len(df))]
    df["today"] = df.start.dt.date.astype(str)
    return df


def inject_problems(df, sample, rng):
    truth = []
    ok = df[df.consent == "yes"].index
    # 1. speeders: about 3% of interviews under 10 minutes
    for i in rng.choice(ok, size=round(0.03 * len(ok)), replace=False):
        df.loc[i, "end"] = df.loc[i, "start"] + timedelta(minutes=float(rng.uniform(5, 9)))
        truth.append((df.loc[i, "instance_id"], "speeder"))
    # 2. straight-lining: enumerator E07 copies the same answers at their last site
    e07 = df[(df.enum_id == "E07") & (df.consent == "yes")]
    for i in e07[e07.site_id == e07.site_id.max()].index:
        for k in FCS_W:
            df.loc[i, k] = 7
        for k in RCSI_W:
            df.loc[i, k] = 0
        df.loc[i, "fcs_score"] = sum(FCS_W[k] * 7 for k in FCS_W)
        df.loc[i, "rcsi_score"] = 0
        truth.append((df.loc[i, "instance_id"], "straightlining_E07"))
    # 3. GPS outside the declared commune (point dropped in the other department)
    other = sample.drop_duplicates("department").set_index("department")[["lat", "lon"]]
    for i in rng.choice(ok, size=5, replace=False):
        o = other.drop(df.loc[i, "department"]).iloc[0]
        df.loc[i, "gps"] = f"{o.lat:.6f} {o.lon:.6f} 0 10"
        truth.append((df.loc[i, "instance_id"], "gps_wrong_area"))
    # 4. implausible values that still pass the form constraints
    for i in rng.choice(ok, size=4, replace=False):
        df.loc[i, "water_litres"] = 1500.0
        df.loc[i, "water_lpd"] = round(1500.0 / df.loc[i, "hh_size"], 2)
        truth.append((df.loc[i, "instance_id"], "water_outlier"))
    # 5. duplicate submissions (same household sent twice, new instance id)
    dups = df.loc[rng.choice(ok, size=6, replace=False)].copy()
    dups["instance_id"] = [f"uuid:{uuid.UUID(int=int(rng.integers(0, 2**63)))}" for _ in range(len(dups))]
    for iid in dups.instance_id:
        truth.append((iid, "duplicate"))
    df = pd.concat([df, dups], ignore_index=True)
    return df, pd.DataFrame(truth, columns=["instance_id", "problem"])


if __name__ == "__main__":
    rng = np.random.default_rng(SEED)
    sample = pd.read_csv("data/sample_households.csv")
    df = simulate(sample, rng)
    df, truth = inject_problems(df, sample, rng)
    df.to_csv("data/baseline_submissions.csv", index=False)
    truth.to_csv("data/dq_truth.csv", index=False)
    print(f"{len(df)} submissions ({(df.consent == 'no').sum()} refusals), "
          f"{len(truth)} injected problems")
    print(truth.problem.value_counts().to_string())
