"""Identify any slower median or p95, preserving individual counts and IDs."""
import csv,sys,collections
from pathlib import Path
root=Path('.cache/perf')
for label in sys.argv[1:]:
    pairs=collections.defaultdict(dict)
    for r in csv.DictReader((root/(label+'.csv')).open()):
        pairs[(r['device'],r['warm'],r['query'])][int(r['version'])]=r
    slow=set()
    for key,vs in pairs.items():
        if len(vs)<2:continue
        a,b=vs[0],vs[1]
        if not a['median'] or not b['median']:print('missing',key);continue
        delta=lambda k:round((float(b[k])/float(a[k])-1)*100,2)
        d,p=delta('median'),delta('p95')
        if d>0 or p>0:
            slow.add(key[2])
            print(label,*key,d,p)
    print('repeat',','.join(sorted(slow)))
