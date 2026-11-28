# Apple Health Training Dashboard

A small, dependency-free Python pipeline that turns a raw **Apple Health export** into clean daily, weekly and workout-level metrics for a personal **training & recovery dashboard**: HRV, resting heart rate, sleep, bedtime regularity, heart-rate zones and training load.

I built it to answer one practical question every week: *am I training hard enough, and am I recovering well enough to keep doing it?* Wearable apps show plenty of numbers but rarely put load and recovery side by side over weeks. This project does.

> **Privacy first.** No personal data is included in this repository. The code reads your export locally, and `.gitignore` blocks exports, XML, JSON, CSV and GPX files. A **synthetic data generator** lets anyone run the full pipeline end to end.

---

## What it does

```mermaid
flowchart LR
    A[iPhone<br/>Apple Health export.zip] --> B[extract.py<br/>stream-parse export.xml<br/>keep selected sources]
    B --> C[raw.json]
    C --> D[compute.py<br/>nights, HRV, zones,<br/>TRIMP load, weekly roll-ups]
    D --> E[giorni.json<br/>settimane.json<br/>allenamenti.json<br/>riepilogo.json]
    E --> F[Dashboard<br/>weekly view]
```

1. **`extract.py`** streams `export.xml` straight out of the zip, line by line, so it handles multi-GB exports with low memory. It keeps only the record types the dashboard needs (HRV SDNN, resting HR, heart rate, sleep stages, steps, VO2max, workouts) and only from the chosen sources: an Amazfit band synced through **Zepp**, plus workout heart rate from **Runna**.
2. **`compute.py`** turns the raw records into metrics:
   - **Sleep**: groups sleep-stage segments into sessions (90-minute gap rule), picks the main night (wake-up between 03:00 and 14:00, at least 2 h asleep) and dates it by wake-up day. Records bedtime, total sleep and deep sleep.
   - **Nightly HRV**: the mean of the HRV samples that fall inside the main night only, so daytime readings don't pollute it.
   - **Workouts**: removes duplicates recorded by several devices (priority Zepp > Apple Watch > Runna, with a 50% time-overlap rule), matches minute-level heart rate to each session and computes time in zones, minutes above 170 bpm, average and max HR, and pace for runs.
   - **Training load**: an Edwards TRIMP (minutes in each HR zone weighted 1–5), scaled up when heart-rate coverage is below 90%.
   - **Weekly roll-ups (Mon–Sun)**: HRV (weekly mean and weekday median), resting HR, sleep, nights under 6 h, average weekday bedtime, sessions, km run, share of easy runs, zone distribution, steps.
   - **Load ratio**: this week's load divided by the average of the 4 previous weeks (an acute:chronic-style ratio).
   - **Summary**: the last 7 days compared with the average of the 4 weeks before them, with the deltas computed (HRV, resting HR, sleep minutes, bedtime shift).

Each output file carries a `meta` block with the input file, the last day of data, when it was computed, the HRmax used and the source code itself. Every number in the dashboard can be traced back to the code that produced it.

## Quick start (synthetic data)

Requires **Python 3.9+** and only the standard library.

```bash
git clone https://github.com/NicoloFerraro/apple-health-training-dashboard.git
cd apple-health-training-dashboard

python make_sample_export.py sample 10        # 10 weeks of fake but plausible data
python extract.py sample/export.zip sample/raw.json 2026-04-01
python compute.py sample/raw.json sample/out sample/export.zip
```

Output:

```
sample/out/giorni.json        # one row per day
sample/out/settimane.json     # one row per week
sample/out/allenamenti.json   # one row per workout
sample/out/riepilogo.json     # last 7 days vs previous 4 weeks
```

## Using your own data

1. On iPhone: **Health → profile picture → Export All Health Data**, then move `export.zip` to your computer.
2. Set your parameters (all optional):

   | Variable | Default | Meaning |
   |---|---|---|
   | `DASH_HRMAX` | `190` | Max heart rate used for the zones. Use your own (from a field test, or a lab test if you have one) |
   | `DASH_START` | `2026-04-13` | First Monday to include in the daily/weekly tables |
   | `DASH_TZ` | `Europe/Rome` | Time zone used to assign nights and workouts to days |

3. Run:

   ```bash
   DASH_HRMAX=188 DASH_START=2026-01-05 \
   python extract.py ~/Downloads/export.zip raw.json 2026-01-01 && \
   python compute.py raw.json out ~/Downloads/export.zip
   ```

To use a different wearable, edit the `sourceName` filter in `extract.py` (for example `'Apple Watch'`, `'Garmin Connect'`, `'WHOOP'`).

## Dashboard

The JSON outputs feed a weekly dashboard (built as a Claude data artifact) with:

- **Recovery**: weekly HRV and resting-HR trends, with this week compared against the previous 4.
- **Sleep**: average duration, nights under 6 h, weekday bedtime drift.
- **Training**: sessions, minutes, km, zone distribution, easy-run share, minutes above 170 bpm.
- **Load**: weekly TRIMP and load ratio, to catch sudden spikes.

A scheduled task refreshes it every Sunday from the latest export. The pipeline itself doesn't depend on the dashboard tool: the JSON files can feed Power BI, Tableau, Streamlit or a plain HTML page.

## What these numbers can and can't tell you

- **HRV (SDNN) from a wrist band** is an estimate taken in short windows during the night, not a clinical ECG measurement. It's useful for **your own trend over weeks**, not for comparing yourself with other people or across devices. That's why the weekly view uses the weekday median, which is robust to a single bad night.
- **TRIMP** depends heavily on the HRmax you enter. A wrong HRmax shifts every zone. It also measures *cardiovascular* load only: strength sessions with low heart rate look "light" even when they aren't.
- **The load ratio** is a heuristic for spotting spikes. The research on acute:chronic ratios as an injury predictor is mixed, so read it as a warning light, not a rule.
- **Sleep stages from a wearable** are inferred from movement and heart rate. Total sleep time and bedtime are fairly reliable; the split between deep and REM sleep is much less so.
- **Gaps matter.** Nights or workouts the device missed simply don't appear: weekly averages are computed over the data that exists, and weeks with missing days are flagged as `parziale` (partial).

## Project structure

```
extract.py              # Apple Health export.zip -> raw.json
compute.py              # raw.json -> daily / weekly / workout / summary JSON
make_sample_export.py   # synthetic Apple Health export for demos and tests
```

Field names in the output are in Italian (for example `sonno_h` = sleep hours, `carico` = load, `addormentamento` = bedtime, `corsa` = run, `forza` = strength).

## Tech

Python standard library only (`zipfile`, `re`, `json`, `statistics`, `zoneinfo`). Regex-based streaming instead of a full XML parser, because Apple Health exports often exceed 1–2 GB.

## Author

**Nicolò Ferraro**, Technology Transformation (EPM) at PwC Italia · [LinkedIn](https://www.linkedin.com/in/nicoloferraro)

## License

MIT. See [LICENSE](LICENSE).
