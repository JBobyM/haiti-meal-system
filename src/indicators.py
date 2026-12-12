"""Weighted baseline indicators with 95% confidence intervals.

Reads data/clean_submissions.csv (from dq_checks.py) and the sample design
(data/sample_households.csv), and writes data/indicators.csv in long format
for Power BI: one row per indicator x disaggregation x group.

Weights: design weight, adjusted for non-response within each site so the
completed interviews in a site carry the whole site's weight. A site with no
usable interviews left has its weight spread over its department.
Variance: Taylor linearisation for a ratio, strata = department, PSU = site,
with-replacement approximation (what Stata svy / R survey do by default).
Domains (e.g. female-headed households) keep the full design, so their
intervals stay honest. Certainty sites are treated like any other PSU, which
slightly overstates variance in Ouest.
"""
import numpy as np
import pandas as pd

GROUPS = ["department", "head_sex", "displaced", "site_type"]


def add_variables(df):
    fcs = df.fcs_score
    df["fcs_acceptable"] = (fcs > 35).astype(float)
    df["fcs_acceptable_adj"] = (fcs > 42).astype(float)  # 28/42 thresholds
    df["fcs_poor"] = (fcs <= 21).astype(float)
    df["rcsi_mean"] = df.rcsi_score
    df["rcsi_19plus"] = (df.rcsi_score >= 19).astype(float)
    df["water_15lpd"] = np.where(df.water_lpd.isna(), np.nan, (df.water_lpd >= 15).astype(float))
    df["handwash_soap_water"] = (df.hw_observed == "soap_water").astype(float)
    df["complaint_aware"] = (df.complaint_aware == "yes").astype(float)
    return df


INDICATORS = {
    "fcs_acceptable": ("% households with acceptable FCS (35.5+)", "+15 pp"),
    "fcs_acceptable_adj": ("% households with acceptable FCS, adjusted (42.5+)", ""),
    "fcs_poor": ("% households with poor FCS (0-21)", ""),
    "rcsi_mean": ("Mean rCSI", "-20%"),
    "rcsi_19plus": ("% households with rCSI 19+", ""),
    "water_15lpd": ("% households using 15+ litres per person per day", "70%"),
    "handwash_soap_water": ("% households with handwashing place with soap and water", "60%"),
    "complaint_aware": ("% households aware of how to complain", ""),
}


def weights(df, sample):
    df = df.merge(sample[["hh_key", "design_weight"]], on="hh_key", how="left")
    sampled = sample.groupby("site_id").size()
    done = df.groupby("site_id").size()
    df["weight"] = df.design_weight * df.site_id.map(sampled / done)
    lost = sorted(set(sample.site_id) - set(df.site_id))
    if lost:
        print(f"WARNING: no usable interviews in site(s) {', '.join(lost)}; "
              "their weight is spread over the other sites in the department")
    target = sample.groupby("department").design_weight.sum()
    df["weight"] *= df.department.map(target / df.groupby("department").weight.sum())
    return df


def ratio(df, y, domain):
    """Weighted mean of y in a domain, with linearised standard error."""
    ok = df[y].notna()
    d = (domain & ok).astype(float)
    w = df.weight
    denom = (w * d).sum()
    if denom == 0:
        return np.nan, np.nan, 0
    est = (w * d * df[y].fillna(0)).sum() / denom
    z = w * d * (df[y].fillna(0) - est) / denom
    var = 0.0
    for _, g in pd.DataFrame({"z": z, "h": df.department, "c": df.site_id}).groupby("h"):
        tot = g.groupby("c").z.sum()
        n = len(tot)
        if n > 1:
            var += n / (n - 1) * ((tot - tot.mean()) ** 2).sum()
    return est, np.sqrt(var), int(d.sum())


def table(df):
    rows = []
    for y, (label, target) in INDICATORS.items():
        pct = not y.endswith("_mean")
        cuts = [("all", pd.Series("all", index=df.index))] + [(g, df[g]) for g in GROUPS]
        for gvar, col in cuts:
            for grp in sorted(col.dropna().unique()):
                est, se, n = ratio(df, y, col == grp)
                k = 100 if pct else 1
                rows.append({"indicator": y, "label": label, "target": target,
                             "group_var": gvar, "group": grp, "n": n,
                             "estimate": round(k * est, 1),
                             "ci_low": round(k * (est - 1.96 * se), 1),
                             "ci_high": round(k * (est + 1.96 * se), 1)})
    return pd.DataFrame(rows)


if __name__ == "__main__":
    sub = pd.read_csv("data/clean_submissions.csv")
    sub = sub[sub.consent == "yes"]
    df = add_variables(weights(sub, pd.read_csv("data/sample_households.csv")))
    out = table(df)
    out.to_csv("data/indicators.csv", index=False)
    print(f"{len(df)} interviews, weights sum to {df.weight.sum():.0f} households")
    print(f"median days sugar {df.fcs_sugar.median():.0f}, oil {df.fcs_oil.median():.0f} "
          "(adjusted FCS thresholds apply if both are near daily)")
    show = out[out.group_var.isin(["all", "department"])]
    print(show[["indicator", "group", "n", "estimate", "ci_low", "ci_high"]].to_string(index=False))
