"""raw.json (da extract.py) -> dashboard.json: righe giornaliere, settimanali, allenamenti.
Fonte di riferimento per ogni metrica (vedi baseline): HRV, FC riposo, sonno, FC allenamento = Zepp."""
import json, sys, collections, statistics as st
from datetime import datetime, timedelta, date
from zoneinfo import ZoneInfo
import os
# ---- configurazione (variabili d'ambiente, nessun dato personale nel codice)
TZ = ZoneInfo(os.environ.get('DASH_TZ', 'Europe/Rome'))
HRMAX = int(os.environ.get('DASH_HRMAX', '190'))            # FC massima per le zone: usa la TUA (test o stima)
START = date.fromisoformat(os.environ.get('DASH_START', '2026-04-13'))  # lunedì della prima settimana da analizzare
raw = json.load(open(sys.argv[1])); out = sys.argv[2]
P = lambda s: datetime.strptime(s, '%Y-%m-%d %H:%M:%S %z').astimezone(TZ)
r1 = lambda x, n=1: None if x is None else round(x, n)

# ---- sonno: segmenti -> sessioni -> notte principale (data = giorno del risveglio)
segs = sorted((P(a), P(b), v) for a, b, v in raw['sleep'])
sessions, cur = [], []
for s in segs:
    if cur and (s[0] - max(x[1] for x in cur)) > timedelta(minutes=90): sessions.append(cur); cur = []
    cur.append(s)
if cur: sessions.append(cur)
nights = {}
for ses in sessions:
    asleep = [x for x in ses if x[2] not in ('Awake', 'InBed')]
    if not asleep: continue
    start = min(x[0] for x in asleep); end = max(x[1] for x in asleep)
    mins = sum((x[1] - x[0]).total_seconds() / 60 for x in asleep)
    if not (3 <= end.hour + end.minute / 60 <= 14) or mins < 120: continue  # solo sonno notturno
    d = end.date()
    if d not in nights or mins > nights[d]['mins']:
        nights[d] = {'start': start, 'end': end, 'mins': mins,
                     'deep': sum((x[1]-x[0]).total_seconds()/60 for x in asleep if x[2] == 'AsleepDeep')}
# ---- HRV: media dei campioni Zepp dentro la notte principale
hrv = collections.defaultdict(list)
for t, v in raw['hrv']:
    t = P(t)
    for d in (t.date(), t.date() + timedelta(days=1)):
        n = nights.get(d)
        if n and n['start'] - timedelta(minutes=30) <= t <= n['end'] + timedelta(minutes=15): hrv[d].append(v); break
rhr = {}
for t, v in raw['rhr']: rhr[P(t).date()] = v
steps = collections.Counter()
for t, v, *_ in raw['steps']: steps[P(t).date()] += v
# ---- FC al minuto (Zepp)
hrmin = collections.defaultdict(list)
for t, v in raw['hr']:
    hrmin[t[:16]].append(v)  # chiave minuto nel fuso dell'export, coerente con gli allenamenti
hrmin = {k: sum(v) / len(v) for k, v in hrmin.items()}
# ---- allenamenti: dedup (Zepp > Watch > Runna)
prio = {'Zepp': 0, 'Runna': 2}
ws = sorted(raw['workouts'], key=lambda w: (prio.get(w['src'], 1), w['start']))
kept = []
for w in ws:
    a, b = P(w['start']), P(w['end'])
    if w['min'] < 5: continue
    if any(min(b, k['_b']) - max(a, k['_a']) > (b - a) * 0.5 for k in kept): continue
    w['_a'], w['_b'] = a, b; kept.append(w)
TYPES = {'Running': 'Corsa', 'TraditionalStrengthTraining': 'Forza', 'FunctionalStrengthTraining': 'Forza',
         'Cycling': 'Bici', 'HighIntensityIntervalTraining': 'HIIT', 'Other': 'Altro'}
ZW = [(0.5, 0), (0.6, 1), (0.7, 2), (0.8, 3), (0.9, 4), (9, 5)]  # Edwards TRIMP
def zone(h):
    p = h / HRMAX
    if p < 0.6: return 1
    if p < 0.7: return 2
    if p < 0.8: return 3
    if p < 0.9: return 4
    return 5
workouts = []
for w in sorted(kept, key=lambda w: w['_a']):
    a0 = datetime.strptime(w['start'], '%Y-%m-%d %H:%M:%S %z')
    hs = []
    for i in range(int(w['min']) + 1):
        k = (a0 + timedelta(minutes=i)).strftime('%Y-%m-%d %H:%M')
        if k in hrmin: hs.append(hrmin[k])
    cov = len(hs) / max(1, int(w['min']))
    z = collections.Counter(zone(h) for h in hs)
    trimp = sum(next(wt for lim, wt in ZW if h / HRMAX < lim) for h in hs)
    if hs and cov < 0.9: trimp *= w['min'] / len(hs)  # scala se mancano minuti
    avg = st.mean(hs) if len(hs) >= 5 else None
    km = w.get('km')
    pace = (w['min'] / km) if km and km > 0.5 and w['type'] == 'Running' else None
    workouts.append({'date': w['_a'].date().isoformat(), 'ora': w['_a'].strftime('%H:%M'), 'tipo': TYPES.get(w['type'], 'Altro'),
        'min': round(w['min']), 'km': r1(km, 2) if km else None, 'passo': (f"{int(pace)}:{round(pace % 1 * 60):02d}" if pace else None),
        'passo_min': r1(pace, 2), 'fc_media': r1(avg, 0), 'fc_max': r1(max(hs), 0) if hs else None,
        'min_170': sum(1 for h in hs if h >= 170), 'carico': round(trimp) if hs else None,
        'z1': z[1], 'z2': z[2], 'z3': z[3], 'z4': z[4], 'z5': z[5], 'fonte': w['src'].strip() if w['src'].strip() != 'Not a smartphone' else 'Apple Watch',
        'facile': bool(w['type'] == 'Running' and avg and avg < 150)})
# ---- giornaliero
last = max(list(nights) + [P(t).date() for t, _ in raw['rhr']])
days, d = [], START
load_day = collections.Counter(); 
for w in workouts: load_day[w['date']] += w['carico'] or 0
while d <= last:
    n = nights.get(d)
    bt = None
    if n: bt = (n['start'].hour + n['start'].minute / 60); bt = bt - 24 if bt >= 12 else bt  # ore dopo mezzanotte (23:30 -> -0.5)
    days.append({'date': d.isoformat(), 'dow': d.isoweekday(), 'hrv': r1(st.mean(hrv[d])) if hrv.get(d) else None,
        'rhr': rhr.get(d), 'sonno_h': r1(n['mins'] / 60, 2) if n else None, 'addormentamento': r1(bt, 2),
        'addormentamento_txt': n['start'].strftime('%H:%M') if n else None, 'passi': int(steps[d]) if steps[d] else None,
        'carico': load_day.get(d.isoformat(), 0)})
    d += timedelta(days=1)
# ---- settimanale (lun-dom; notti feriali = risveglio lun-ven)
def med(x): x = [v for v in x if v is not None]; return st.median(x) if x else None
def mean(x): x = [v for v in x if v is not None]; return st.mean(x) if x else None
weeks = collections.OrderedDict()
for r in days:
    dd = date.fromisoformat(r['date']); ws_ = (dd - timedelta(days=dd.weekday())).isoformat()
    weeks.setdefault(ws_, []).append(r)
MESI = ['gen','feb','mar','apr','mag','giu','lug','ago','set','ott','nov','dic']
wrows = []
for ws_, rs in weeks.items():
    wd = [r for r in rs if r['dow'] <= 5]
    ww = [w for w in workouts if ws_ <= w['date'] <= (date.fromisoformat(ws_) + timedelta(days=6)).isoformat()]
    runs = [w for w in ww if w['tipo'] == 'Corsa']
    sl = [r['sonno_h'] for r in rs if r['sonno_h']]
    bts = [r['addormentamento'] for r in wd if r['addormentamento'] is not None]
    btm = mean(bts)
    d0 = date.fromisoformat(ws_)
    wrows.append({'settimana': ws_, 'etichetta': f"{d0.day} {MESI[d0.month-1]}", 'giorni': len(rs), 'parziale': len(rs) < 7 or ws_ > (last - timedelta(days=6)).isoformat(),
        'hrv_media': r1(mean([r['hrv'] for r in rs])), 'hrv_feriale': r1(med([r['hrv'] for r in wd])),
        'fc_riposo': r1(mean([r['rhr'] for r in rs])), 'sonno_h': r1(mean(sl), 2),
        'notti_sotto_6h': sum(1 for v in sl if v < 6), 'notti': len(sl),
        'addormentamento_feriale': r1(btm, 2), 'addormentamento_feriale_txt': (f"{int((btm % 24)//1) if btm>=0 else int((24+btm)//1):02d}:{round(((btm % 1) * 60)) % 60:02d}" if btm is not None else None),
        'sedute': len(ww), 'minuti': sum(w['min'] for w in ww), 'carico': sum(w['carico'] or 0 for w in ww),
        'z1': sum(w['z1'] for w in ww), 'z2': sum(w['z2'] for w in ww), 'z3': sum(w['z3'] for w in ww), 'z4': sum(w['z4'] for w in ww), 'z5': sum(w['z5'] for w in ww),
        'corse': len(runs), 'corse_facili': sum(1 for w in runs if w['facile']), 'km_corsa': r1(sum(w['km'] or 0 for w in runs)),
        'min_170': sum(w['min_170'] for w in ww),
        'forza': sum(1 for w in ww if w['tipo'] == 'Forza'), 'altro': sum(1 for w in ww if w['tipo'] in ('Altro', 'HIIT', 'Bici')),
        'passi_media': round(mean([r['passi'] for r in rs]) or 0)})
# carico cronico: media delle 4 settimane precedenti
for i, w in enumerate(wrows):
    prev = [x['carico'] for x in wrows[max(0, i-4):i]]
    w['carico_4sett'] = round(sum(prev) / len(prev)) if len(prev) == 4 else None
    w['rapporto_carico'] = r1(w['carico'] / w['carico_4sett'], 2) if w['carico_4sett'] and not w['parziale'] else None
# ---- riepilogo: ultimi 7 giorni fino all'ultimo giorno di dati, confrontati con i 28 giorni precedenti
def window(d_end, n):
    d_start = d_end - timedelta(days=n - 1)
    rs = [r for r in days if d_start.isoformat() <= r['date'] <= d_end.isoformat()]
    ww = [w for w in workouts if d_start.isoformat() <= w['date'] <= d_end.isoformat()]
    wd = [r for r in rs if r['dow'] <= 5]
    sl = [r['sonno_h'] for r in rs if r['sonno_h']]
    runs = [w for w in ww if w['tipo'] == 'Corsa']
    return {'da': d_start.isoformat(), 'a': d_end.isoformat(),
            'hrv_feriale': med([r['hrv'] for r in wd]), 'hrv_media': mean([r['hrv'] for r in rs]),
            'hrv_weekend': mean([r['hrv'] for r in rs if r['dow'] >= 6]),
            'fc_riposo': mean([r['rhr'] for r in rs]), 'sonno_h': mean(sl), 'notti_sotto_6h': sum(1 for v in sl if v < 6),
            'addormentamento_feriale': mean([r['addormentamento'] for r in wd]),
            'carico': sum(w['carico'] or 0 for w in ww), 'sedute': len(ww), 'minuti': sum(w['min'] for w in ww),
            'corse': len(runs), 'corse_facili': sum(1 for w in runs if w['facile']), 'km_corsa': sum(w['km'] or 0 for w in runs),
            'min_170': sum(w['min_170'] for w in ww), 'duro_min': sum(w['z4'] + w['z5'] for w in ww),
            'passi_media': mean([r['passi'] for r in rs])}
cur = window(last, 7)
prev = [window(last - timedelta(days=7 * k), 7) for k in range(1, 5)]
def pavg(f):
    v = [p[f] for p in prev if p[f] is not None]
    return sum(v) / len(v) if v else None
def hhmm(h):
    if h is None: return None
    m = round((h % 24) * 60) % 1440
    return f"{m // 60:02d}:{m % 60:02d}"
rie = {'da': cur['da'], 'a': cur['a'], 'etichetta': f"{date.fromisoformat(cur['da']).day} {MESI[date.fromisoformat(cur['da']).month-1]} - {last.day} {MESI[last.month-1]}"}
for f in ('hrv_feriale', 'hrv_media', 'hrv_weekend', 'fc_riposo', 'sonno_h', 'addormentamento_feriale', 'passi_media'):
    rie[f] = r1(cur[f], 2 if f in ('sonno_h', 'addormentamento_feriale') else 1)
    rie['p_' + f] = r1(pavg(f), 2 if f in ('sonno_h', 'addormentamento_feriale') else 1)
for f in ('carico', 'sedute', 'minuti', 'corse', 'corse_facili', 'min_170', 'duro_min', 'notti_sotto_6h'):
    rie[f] = cur[f]; rie['p_' + f] = r1(pavg(f), 1)
rie['km_corsa'] = r1(cur['km_corsa']); rie['p_km_corsa'] = r1(pavg('km_corsa'))
rie['addormentamento_feriale_txt'] = hhmm(cur['addormentamento_feriale'])
rie['sonno_txt'] = (lambda m: f"{m // 60}h{m % 60:02d}")(round(cur['sonno_h'] * 60)) if cur['sonno_h'] else None
rie['rapporto_carico'] = r1(cur['carico'] / pavg('carico'), 2) if pavg('carico') else None
rie['d_hrv_feriale'] = r1(cur['hrv_feriale'] - pavg('hrv_feriale')) if cur['hrv_feriale'] is not None and pavg('hrv_feriale') else None
rie['d_fc_riposo'] = r1(cur['fc_riposo'] - pavg('fc_riposo')) if cur['fc_riposo'] is not None and pavg('fc_riposo') else None
rie['d_sonno_min'] = round((cur['sonno_h'] - pavg('sonno_h')) * 60) if cur['sonno_h'] and pavg('sonno_h') else None
rie['d_addormentamento_min'] = round((cur['addormentamento_feriale'] - pavg('addormentamento_feriale')) * 60) if cur['addormentamento_feriale'] is not None and pavg('addormentamento_feriale') is not None else None
rie['corse_totali_da_aprile'] = sum(1 for w in workouts if w['tipo'] == 'Corsa' and w['date'] >= START.isoformat())
rie['corse_facili_da_aprile'] = sum(1 for w in workouts if w['tipo'] == 'Corsa' and w['facile'] and w['date'] >= START.isoformat())

import os
here = os.path.dirname(os.path.abspath(__file__))
code = [{'label': n, 'value': open(os.path.join(here, n)).read(), 'type': 'code', 'lang': 'python'} for n in ('extract.py', 'compute.py')]
info = [{'label': 'Input', 'value': os.path.basename(sys.argv[3]) if len(sys.argv) > 3 else 'export Apple Salute (dati Zepp sincronizzati)'},
        {'label': 'Dati fino a', 'value': last.isoformat()}, {'label': 'Calcolato il', 'value': datetime.now(TZ).strftime('%Y-%m-%d %H:%M')},
        {'label': 'FC max usata per le zone', 'value': str(HRMAX)}]
os.makedirs(out, exist_ok=True)
for name, rows in (('settimane', wrows), ('giorni', days), ('allenamenti', workouts), ('riepilogo', [rie])):
    json.dump({'rows': rows, 'meta': info + code}, open(os.path.join(out, name + '.json'), 'w'), ensure_ascii=False)
print(len(wrows), 'settimane', len(days), 'giorni', len(workouts), 'allenamenti; dati fino a', last)
