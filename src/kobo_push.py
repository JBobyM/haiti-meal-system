"""Push simulated submissions to the deployed Kobo form.

Usage:
  export KOBO_TOKEN=...            # Kobo > Account Settings > Security > API key
  python src/kobo_push.py --asset-uid <uid> --dry-run      # writes one XML, sends nothing
  python src/kobo_push.py --asset-uid <uid> --limit 1      # send one, check it in Kobo
  python src/kobo_push.py --asset-uid <uid>                # send the rest

The asset uid is in the project URL: kf.kobotoolbox.org/#/forms/<uid>/...
Submissions go through the OpenRosa endpoint on the KoboCAT server; API v2
can only read data. Stops at the first failed submission.
"""
import argparse
import io
import os
import sys
import xml.etree.ElementTree as ET
import pandas as pd
import requests

KPI = "https://kf.kobotoolbox.org"
KC = "https://kc.kobotoolbox.org"
GROUPS = {
    "loc": ["department", "commune", "site_id", "site_type", "gps"],
    "hh": ["hh_size", "head_sex", "head_age", "displaced", "displaced_months"],
    "fcs": ["fcs_staples", "fcs_pulses", "fcs_veg", "fcs_fruit", "fcs_protein", "fcs_dairy",
            "fcs_sugar", "fcs_oil", "fcs_condiments", "fcs_score"],
    "rcsi": ["rcsi_lessqlty", "rcsi_borrow", "rcsi_mealsize", "rcsi_mealadult", "rcsi_mealnb", "rcsi_score"],
    "wash": ["water_source", "water_litres", "water_lpd", "hw_observed"],
}
AAP = ["info_channel", "complaint_aware"]


def text(v):
    if pd.isna(v):
        return ""
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v)


def to_xml(row, uid, version):
    root = ET.Element(uid, {"id": uid, "version": version})
    for k in ["start", "end", "today", "enum_id", "consent"]:
        ET.SubElement(root, k).text = text(row[k])
    if row["consent"] == "yes":
        main = ET.SubElement(root, "main")
        for g, fields in GROUPS.items():
            grp = ET.SubElement(main, g)
            for f in fields:
                ET.SubElement(grp, f).text = text(row[f])
        ET.SubElement(main, "shelter").text = text(row["shelter"])
        aap = ET.SubElement(main, "aap")
        for f in AAP:
            ET.SubElement(aap, f).text = text(row[f])
    ET.SubElement(root, "__version__").text = version
    meta = ET.SubElement(root, "meta")
    ET.SubElement(meta, "instanceID").text = row["instance_id"]
    return ET.tostring(root, encoding="utf-8", xml_declaration=True)


def deployed_version(uid, token):
    r = requests.get(f"{KPI}/api/v2/assets/{uid}/", params={"format": "json"},
                     headers={"Authorization": f"Token {token}"}, timeout=30)
    r.raise_for_status()
    return r.json()["deployed_version_id"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--asset-uid", required=True)
    ap.add_argument("--csv", default="data/baseline_submissions.csv")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    df = pd.read_csv(a.csv, parse_dates=["start", "end"])
    for c in ["start", "end"]:
        df[c] = df[c].dt.strftime("%Y-%m-%dT%H:%M:%S.000-05:00")
    if a.dry_run:
        open("data/sample_submission.xml", "wb").write(to_xml(df.iloc[0], a.asset_uid, "DRYRUN"))
        print("wrote data/sample_submission.xml, nothing sent")
        return
    token = os.environ.get("KOBO_TOKEN") or sys.exit("set KOBO_TOKEN first")
    version = deployed_version(a.asset_uid, token)
    rows = df if a.limit is None else df.head(a.limit)
    for n, (_, row) in enumerate(rows.iterrows(), 1):
        xml = to_xml(row, a.asset_uid, version)
        r = requests.post(f"{KC}/api/v1/submissions",
                          files={"xml_submission_file": ("submission.xml", io.BytesIO(xml), "text/xml")},
                          headers={"Authorization": f"Token {token}"}, timeout=60)
        if r.status_code not in (200, 201, 202):
            sys.exit(f"row {n} ({row['instance_id']}) failed: {r.status_code} {r.text[:300]}")
        print(f"{n}/{len(rows)} sent", end="\r")
    print(f"\ndone: {len(rows)} submissions sent")


if __name__ == "__main__":
    main()
