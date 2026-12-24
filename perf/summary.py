"""Aggregate all planned attempts, p95 uses nearest rank. Timeouts stay in denominator."""
import sys,json,math,statistics as s,collections,csv
from pathlib import Path
root=Path('.cache/perf')
for name in sys.argv[1:]:
 rows=[json.loads(l) for l in (root/(name+'.jsonl')).open()]
 groups=collections.defaultdict(list)
 for r in rows:groups[(r['version'],r['device'],r['warm'],r['key'])].append(r)
 with (root/(name+'.csv')).open('w',newline='') as file:
    w=csv.writer(file)
    w.writerow(['version','device','warm','query','ok','failed','median','p95','all_ms','heap','active']+[k+f for k in ['display','end'] for f in ['_requests','_encoded','_decoded','_wire','_cached']])
    for key,attempts in sorted(groups.items()):
        good=[r for r in attempts if 'error' not in r]
        record=[*key,len(good),len(attempts)-len(good)]
        if good:
            times=sorted(r['ms'] for r in good)
            record.extend([s.median(times),times[math.ceil(len(times)*.95)-1],s.median(r['all_ms'] for r in good),s.median(r['heap'] for r in good),s.median(len(r['active']) for r in good)])
            for title in ['visible','full']:record.extend(map(s.median,zip(*(r[title] for r in good))))
        w.writerow(record)
        if key[-1]=='Maf' or record[5]:print(name,record[:16])
 print('attempts',len(rows),'errors',sum('error'in r for r in rows))
