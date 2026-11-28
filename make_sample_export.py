"""Genera un export Apple Salute SINTETICO (sample/export.zip) per provare la pipeline
senza dati reali. Tutti i valori sono casuali ma plausibili.

    python make_sample_export.py [cartella_output] [settimane]
"""
import os, sys, random, zipfile
from datetime import datetime, timedelta, timezone

random.seed(42)
out_dir = sys.argv[1] if len(sys.argv) > 1 else 'sample'
weeks = int(sys.argv[2]) if len(sys.argv) > 2 else 10
TZ = timezone(timedelta(hours=1))
START = datetime(2026, 4, 13, tzinfo=TZ)
F = lambda d: d.strftime('%Y-%m-%d %H:%M:%S %z')
HK = 'HKQuantityTypeIdentifier'

rec = []
def record(t, start, end, value, src='Zepp', unit=''):
    rec.append(f' <Record type="{t}" sourceName="{src}" unit="{unit}" startDate="{F(start)}" endDate="{F(end)}" value="{value}"/>')

workouts = []
for day in range(weeks * 7):
    d = START + timedelta(days=day)
    weekend = d.weekday() >= 5
    # --- sonno: addormentamento 23:00-01:00, 6-8.5 ore, segmenti core/deep/rem + un risveglio
    bed = d - timedelta(days=1) + timedelta(hours=23 + random.uniform(-0.5, 1.5 if weekend else 1.0))
    total = random.uniform(6.8, 8.6) if weekend else random.uniform(5.6, 7.8)
    t = bed
    while t < bed + timedelta(hours=total):
        stage = random.choices(['AsleepCore', 'AsleepDeep', 'AsleepREM', 'Awake'], [55, 18, 22, 5])[0]
        seg = timedelta(minutes=random.randint(10, 45) if stage != 'Awake' else random.randint(2, 6))
        record('HKCategoryTypeIdentifierSleepAnalysis', t, t + seg, 'HKCategoryValueSleepAnalysis' + stage)
        t += seg
    wake = t
    # --- HRV notturna (2-4 campioni) e FC a riposo
    base_hrv = 55 + 8 * (day / (weeks * 7)) + (6 if weekend else 0)
    for _ in range(random.randint(2, 4)):
        s = bed + timedelta(minutes=random.randint(30, int(total * 60) - 30))
        record(HK + 'HeartRateVariabilitySDNN', s, s, round(random.gauss(base_hrv, 9), 1), unit='ms')
    record(HK + 'RestingHeartRate', wake, wake, int(random.gauss(54 - 2 * day / (weeks * 7), 2)), unit='count/min')
    # --- passi a blocchi orari
    for h in range(8, 21):
        s = d.replace(hour=h)
        record(HK + 'StepCount', s, s + timedelta(hours=1), random.randint(150, 1100), unit='count')
    # --- allenamenti: ~4-5 a settimana
    kind = random.choices([None, 'Running', 'TraditionalStrengthTraining', 'Cycling', 'HighIntensityIntervalTraining'],
                          [35, 30, 20, 8, 7])[0]
    if kind:
        s = d.replace(hour=random.choice([7, 12, 18]), minute=random.randint(0, 50))
        dur = random.randint(30, 75)
        easy = kind == 'Running' and random.random() < 0.6
        hr_base = 138 if easy else random.randint(148, 165)
        for m in range(dur):
            ts = s + timedelta(minutes=m)
            record(HK + 'HeartRate', ts, ts, int(random.gauss(hr_base + 10 * (m / dur), 5)), unit='count/min')
        km = round(dur / random.uniform(5.2, 6.4), 2) if kind == 'Running' else (round(dur / 2.2, 2) if kind == 'Cycling' else None)
        workouts.append((kind, s, s + timedelta(minutes=dur), dur, km))

lines = ['<?xml version="1.0" encoding="UTF-8"?>', '<HealthData locale="it_IT">'] + rec
for kind, s, e, dur, km in workouts:
    lines.append(f' <Workout workoutActivityType="HKWorkoutActivityType{kind}" duration="{dur}" durationUnit="min" '
                 f'sourceName="Zepp" startDate="{F(s)}" endDate="{F(e)}">')
    if km:
        dist = 'DistanceWalkingRunning' if kind == 'Running' else 'DistanceCycling'
        lines.append(f'  <WorkoutStatistics type="{HK}{dist}" startDate="{F(s)}" endDate="{F(e)}" sum="{km}" unit="km"/>')
    lines.append(f'  <WorkoutStatistics type="{HK}ActiveEnergyBurned" startDate="{F(s)}" endDate="{F(e)}" sum="{dur * 9}" unit="kcal"/>')
    lines.append(' </Workout>')
lines.append('</HealthData>')

os.makedirs(out_dir, exist_ok=True)
path = os.path.join(out_dir, 'export.zip')
with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED) as z:
    z.writestr('apple_health_export/export.xml', '\n'.join(lines) + '\n')
print(f'{path}: {len(rec)} record, {len(workouts)} allenamenti sintetici')
