# haiti-meal-system

A monitoring, evaluation, accountability and learning (MEAL) information system for the **Resilient Households Project**, a fictional cash and WASH response for displaced households in Ouest and Centre, Haiti.

**All survey data in this repo are simulated, for demonstration only.** The project and NGO are invented. Context data (displacement, funding) come from public sources and are labelled as such.

## What's here

| Path | What it does |
|---|---|
| `forms/rhp_baseline_household.xlsx` | Baseline household survey (XLSForm, French and Haitian Creole): Food Consumption Score, rCSI, water, observed handwashing, accountability |
| `src/sampling.py` | Builds a 40-site frame and draws a stratified two-stage sample (PPS sites, systematic households) with design weights |
| `src/simulate.py` | Simulates responses and injects known data quality problems (speeders, duplicates, wrong GPS, straight-lining, outliers), logged in `data/dq_truth.csv` |
| `src/kobo_push.py` | Sends the simulated submissions to the deployed KoboToolbox form |

## Run

```
pip install -r requirements.txt
python src/sampling.py
python src/simulate.py
export KOBO_TOKEN=...
python src/kobo_push.py --asset-uid <uid> --limit 1
```

Indicator definitions follow the WFP Indicator Compendium (FCS), WFP VAM guidance (rCSI) and Sphere water supply standard 1.

## Dashboard

Live Power BI dashboard (simulated data): https://app.powerbi.com/view?r=eyJrIjoiYTBiMGNjZGUtYmUzMS00MzFmLWI5MWYtNzlhYjk2YWExNzVjIiwidCI6ImQ0MWZkYWIxLTdlMTUtNGNmZC1iNWZhLTcyMDBlNTRkZWI2YiJ9
