"""Data quality checks on the baseline submissions.

Flags each interview with the problems a field supervisor would look for,
writes a cleaned file, and scores the checks against data/dq_truth.csv
(the problems simulate.py planted on purpose).

Rules
- speeder: consented interview shorter than 15 minutes
- duplicate: household key already submitted (first one is kept)
- gps_wrong_area: point more than 2 km from the median point of its site
- water_outlier: more than 100 litres per person per day
- straightlining: all 8 FCS answers identical and all 5 rCSI answers identical

Speeders, duplicates and straight-lined interviews are dropped. Water outliers
keep the interview but blank the water values. GPS errors are only flagged.
"""
import numpy as np
import pandas as pd

FCS = ["fcs_staples", "fcs_pulses", "fcs_veg", "fcs_fruit",
       "fcs_protein", "fcs_dairy", "fcs_sugar", "fcs_oil"]
RCSI = ["rcsi_lessqlty", "rcsi_borrow", "rcsi_mealsize", "rcsi_mealadult", "rcsi_mealnb"]
MIN_MINUTES = 15
MAX_KM = 2.0
MAX_LPD = 100
DROP = {"speeder", "duplicate", "straightlining"}


def km(lat1, lon1, lat2, lon2):
    lat1, lon1, lat2, lon2 = map(np.radians, (lat1, lon1, lat2, lon2))
    a = np.sin((lat2 - lat1) / 2) ** 2 + np.cos(lat1) * np.cos(lat2) * np.sin((lon2 - lon1) / 2) ** 2
    return 6371 * 2 * np.arcsin(np.sqrt(a))


def flag(df):
    ok = df.consent == "yes"
    minutes = (df.end - df.start).dt.total_seconds() / 60
    lat = df.gps.str.split().str[0].astype(float)
    lon = df.gps.str.split().str[1].astype(float)
    dist = km(lat, lon, lat.groupby(df.site_id).transform("median"),
              lon.groupby(df.site_id).transform("median"))
    rules = {
        "speeder": ok & (minutes < MIN_MINUTES),
        "duplicate": df.hh_key.duplicated(keep="first"),
        "gps_wrong_area": ok & (dist > MAX_KM),
        "water_outlier": ok & (df.water_lpd > MAX_LPD),
        "straightlining": ok & (df[FCS].nunique(axis=1) == 1) & (df[RCSI].nunique(axis=1) == 1),
    }
    rows = [(df.instance_id[i], name) for name, m in rules.items() for i in df.index[m]]
    return pd.DataFrame(rows, columns=["instance_id", "problem"])


def clean(df, flags):
    out = df[~df.instance_id.isin(flags[flags.problem.isin(DROP)].instance_id)].copy()
    out.loc[out.instance_id.isin(flags[flags.problem == "water_outlier"].instance_id),
            ["water_litres", "water_lpd"]] = np.nan
    return out


def score(flags, truth):
    truth = truth.replace({"problem": {"straightlining_E07": "straightlining"}})
    planted_any = set(truth.instance_id)  # a duplicate copies its original's problems too
    rows = []
    for p in sorted(set(truth.problem) | set(flags.problem)):
        t = set(truth.instance_id[truth.problem == p])
        f = set(flags.instance_id[flags.problem == p])
        rows.append({"problem": p, "planted": len(t), "flagged": len(f),
                     "caught": len(t & f), "false_flags": len(f - planted_any)})
    return pd.DataFrame(rows)


if __name__ == "__main__":
    df = pd.read_csv("data/baseline_submissions.csv", parse_dates=["start", "end"])
    flags = flag(df)
    cleaned = clean(df, flags)
    flags.to_csv("data/dq_flags.csv", index=False)
    cleaned.to_csv("data/clean_submissions.csv", index=False)
    s = score(flags, pd.read_csv("data/dq_truth.csv"))
    print(s.to_string(index=False))
    print(f"caught {s.caught.sum()} of {s.planted.sum()} planted problems, "
          f"{s.false_flags.sum()} false flags")
    print(f"{len(df)} submissions in, {len(cleaned)} kept "
          f"({(cleaned.consent == 'yes').sum()} completed interviews)")
    by_enum = flags.merge(df[["instance_id", "enum_id"]]).groupby("enum_id").size()
    print("flags by enumerator:", by_enum.to_dict())
