"""Build a compact comparison table and preserve numeric measurements for all runs."""
import statistics as stat,csv,collections,sys,json,math
from pathlib import Path
root=Path('.cache/perf')
runs=sys.argv[1:]
def rows(label):
    return list(csv.DictReader((root/(label+'.csv')).open()))
def read(r,k):
    if not r[k]:raise ValueError((r,k))
    return float(r[k])
def pair(r):
    return '/'.join(str(round(read(r,k))) for k in ['median','p95'])
def signed(x):return f'{x:+.1f}%'
def times(x):return f'{stat.median(x):.0f}/{sorted(x)[math.ceil(.95*len(x))-1]:.0f}'
def data(r):return '/'.join(f'{read(r,k)/1e6:.3f}' for k in ['display_encoded','display_decoded'])
def idx(r):return r['device'],r['warm'],r['query']
measures={}
for label in runs:
    for r in rows(label):
        measures[label,int(r['version']),idx(r)]=r
        assert r['failed']=='0' and int(r['ok'])>=20,r
def comparison(label,version,idx):
    return measures[label,version,idx]
def switches(label):
    result=collections.defaultdict(list)
    for line in (root/(label+'-switch.jsonl')).read_text().splitlines():
        dev,i,v,t=json.loads(line)
        result[dev,v].append(t)
    return result
def table():
    print('## Mafの単独計測\n')
    print('各セルは中央値 / p95（ミリ秒）。同時実行を避けた20回の試験。比較ごとに同時期の基準版を併記した。データ量は圧縮後 / 展開後（MB）。\n')
    print('| 端末 | キャッシュ | 基準 | 第1段階 | 基準再測 | 第2段階 | 基準再測比 | 第1段階比 | 第2段階データ量 |')
    print('|---|---|---:|---:|---:|---:|---:|---:|---:|')
    for d in ['pc','mobile']:
        for w in ['False','True']:
            k=(d,w,'Maf')
            a,b,c,e=[comparison(label,v,k) for label in ['s1solo','s2solo'] for v in [0,1]]
            print('|',d,'|','再訪' if w=='True' else '初回','|',pair(a),'|',pair(b),'|',pair(c),'|',pair(e),'|',
                  signed(100*(read(e,'median')/read(c,'median')-1)),'|',signed(100*(read(e,'median')/read(b,'median')-1)),'|',data(e),'|')
    print('\n## 検索種別の比較\n')
    print('同時に最大8件を実行した負荷試験。各セルは中央値 / p95（ミリ秒）。各版各条件で20回成功、失敗0回。差は中央値の変化。再測定は別表。\n')
    print('| 端末 | キャッシュ | 検索 | 基準 | 第1段階 | 基準再測 | 第2段階 | 基準再測比 | 第1段階比 |')
    print('|---|---|---|---:|---:|---:|---:|---:|---:|')
    for a in rows('s1'):
        if a['version']!='0':continue
        k=idx(a)
        d,w,q=k
        b,c,e=comparison('s1',1,k),comparison('s2',0,k),comparison('s2',1,k)
        print('|',d,'|','再訪' if w=='True' else '初回','|',q,'|',pair(a),'|',pair(b),'|',pair(c),'|',pair(e),'|',
             signed(100*(read(e,'median')/read(c,'median')-1)),'|',signed(100*(read(e,'median')/read(b,'median')-1)),'|')
    print('\n## 未検査の初回切り替え\n')
    print('Mafを開いてからチェック欄を有効にする試験。最大4並列、各20回。単位はミリ秒。\n')
    print('| 端末 | 基準 | 第1段階 | 基準再測 | 第2段階 |\n|---|---:|---:|---:|---:|')
    for d in ['pc','mobile']:
        print('|',d,'|',' | '.join(times(switches(label)[d,v]) for label in ['s1','s2'] for v in [0,1]),'|')
    print('\n## 再測定\n')
    print('| 試験 | 端末 | キャッシュ | 検索 | 基準 | 試作 | 中央値の差 | p95の差 |\n|---|---|---|---|---:|---:|---:|---:|')
    for label in runs:
        if not label.endswith('r'):continue
        for a in rows(label):
            if a['version']!='0':continue
            k=idx(a)
            d,w,q=k
            b=comparison(label,1,k)
            print('|',label,'|',d,'|','再訪' if w=='True' else '初回','|',q,'|',pair(a),'|',pair(b),'|',
                 signed(100*(read(b,'median')/read(a,'median')-1)),'|',signed(100*(read(b,'p95')/read(a,'p95')-1)),'|')
if 's2solo' in runs:
    with (root/'tables.md').open('w',encoding='utf8') as f:
        import contextlib
        with contextlib.redirect_stdout(f):table()
for label in ['s1','s2']:
    if label in runs:
        print(label,'untested',[(d,v,times(a)) for (d,v),a in sorted(switches(label).items())])
for label in ['base','s1','s2']:
    path=root/(label+'-profile.json')
    if path.exists():
        records=json.loads(path.read_text())[:3]
        print(label,{k:round(stat.median(e['phases'][k] for _,e in records),1) for k in records[0][1]['phases']})
