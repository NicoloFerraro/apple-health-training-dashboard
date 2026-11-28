"""Estrae da export Apple Salute (zip) i dati Zepp/Runna utili alla dashboard -> raw.json"""
import zipfile, sys, re, json
from datetime import datetime
src = sys.argv[1]; out = sys.argv[2]; since = sys.argv[3] if len(sys.argv) > 3 else '2026-04-01'
z = zipfile.ZipFile(src)
name = [n for n in z.namelist() if n.endswith('/export.xml') or n == 'export.xml'][0]
f = z.open(name)
attr = re.compile(rb'(\w+)="([^"]*)"')
def A(line): return {k.decode(): v.decode() for k, v in attr.findall(line)}
KEEP = {'HKQuantityTypeIdentifierHeartRateVariabilitySDNN':'hrv','HKQuantityTypeIdentifierRestingHeartRate':'rhr',
        'HKCategoryTypeIdentifierSleepAnalysis':'sleep','HKQuantityTypeIdentifierHeartRate':'hr',
        'HKQuantityTypeIdentifierStepCount':'steps','HKQuantityTypeIdentifierVO2Max':'vo2'}
res = {k: [] for k in KEEP.values()}; res['workouts'] = []
sb = since.encode()
cur = None
for line in f:
    s = line.lstrip()
    if s.startswith(b'<Record '):
        m = re.search(rb'type="([^"]+)"', s)
        if not m: continue
        t = KEEP.get(m.group(1).decode())
        if not t: continue
        a = A(s)
        if a.get('sourceName') not in ('Zepp',) and not (t == 'hr' and a.get('sourceName') == 'Runna'): continue
        if a['startDate'][:10].encode() < sb: continue
        if t == 'hr' and a.get('sourceName') == 'Runna': t = 'hr_runna'; res.setdefault(t, [])
        if t == 'sleep': res[t].append([a['startDate'], a['endDate'], a['value'].replace('HKCategoryValueSleepAnalysis', '')])
        else: res[t].append([a['startDate'], float(a['value'])] + ([a['endDate']] if t == 'steps' else []))
    elif s.startswith(b'<Workout '):
        a = A(s)
        cur = None
        if a['startDate'][:10].encode() < sb: continue
        cur = {'type': a['workoutActivityType'].replace('HKWorkoutActivityType', ''), 'src': a.get('sourceName'),
               'start': a['startDate'], 'end': a['endDate'], 'min': float(a.get('duration', 0))}
        res['workouts'].append(cur)
    elif cur is not None and s.startswith(b'<WorkoutStatistics '):
        a = A(s)
        if 'Distance' in a.get('type', '') and 'sum' in a: cur['km'] = float(a['sum']) * (1.609 if a.get('unit') == 'mi' else 1) if a.get('unit') in ('km','mi') else float(a['sum'])/1000
        if 'ActiveEnergy' in a.get('type', '') and 'sum' in a: cur['kcal'] = float(a['sum'])
    elif s.startswith(b'</Workout'):
        cur = None
json.dump(res, open(out, 'w'))
print({k: len(v) for k, v in res.items()})
