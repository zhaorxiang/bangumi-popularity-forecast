"""Independent delivery checks: package caches, raw predictions and source hashes."""
import csv, hashlib, json, os, re, zipfile, xml.etree.ElementTree as ET
from pathlib import Path
import numpy as np
ROOT=Path(os.environ.get('BANGUMI_PRESENTATION_ROOT',Path(__file__).resolve().parents[1]))
EXP=ROOT.parent/'bangumi_forecast/experiments/004_capacity_robustness'
DECK=ROOT/'slides/Bangumi_时间序列结课汇报_学术简洁版.pptx'
def csvrows(p):
    with p.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
D=json.loads((ROOT/'data/briefing.json').read_text(encoding='utf-8'))
M=json.loads((ROOT/'data/deck_manifest.json').read_text(encoding='utf-8'))
assert all(sha(Path(p))==v for p,v in D['source_sha256'].items())
assert M['main_slides']==14 and M['slide_count']==20 and M['talk_seconds']==555
pred=csvrows(EXP/'report/predictions.csv');pooled=csvrows(EXP/'report/quarterly_pooled.csv')
groups=0
for model in ['Current_rating','Ridge_full_history','Ensemble_TF','Ensemble_DDPM']:
    for origin in [3,4]:
        r=[r for r in pred if r['model']==model and int(r['origin'])==origin and r['fold'] in ['2026Q1','2026Q2','2026Q3']]
        assert len(r)==len({r['subject_id'] for r in r})==346
        e=np.array([abs(float(r['prediction'])-float(r['actual'])) for r in r])
        target=next(r for r in pooled if r['model']==model and int(r['origin'])==origin)
        assert abs(e.mean()-float(target['MAE']))<1e-12
        assert abs(np.mean(e<=.5+1e-12)-float(target['hit_within_0_5']))<1e-12
        groups+=1
ns={'c':'http://schemas.openxmlformats.org/drawingml/2006/chart','a':'http://schemas.openxmlformats.org/drawingml/2006/main','p':'http://schemas.openxmlformats.org/presentationml/2006/main'}
with zipfile.ZipFile(DECK) as z:
    slides=sorted([n for n in z.namelist() if re.fullmatch(r'ppt/slides/slide\d+\.xml',n)],key=lambda v:int(re.search(r'(\d+)\.xml',v).group(1)))
    assert len(slides)==20
    assert len([n for n in z.namelist() if re.fullmatch(r'ppt/notesSlides/notesSlide\d+\.xml',n)])==20
    all_text='\n'.join(''.join(ET.fromstring(z.read(n)).itertext()) for n in slides)
    assert not any(x.lower() in all_text.lower() for x in ['Lorem ipsum','TODO','Insert text','储能','ASSUME'])
    charts=sorted([n for n in z.namelist() if re.fullmatch(r'ppt/charts/chart\d+\.xml',n)],key=lambda v:int(re.search(r'(\d+)\.xml',v).group(1)))
    assert len(charts)==len(M['charts'])==5
    cache_values=0
    for n,chart in zip(charts,M['charts']):
        tree=ET.fromstring(z.read(n));caches=tree.findall('.//c:numCache',ns)
        actual=[float(v.text) for cache in caches for v in cache.findall('c:pt/c:v',ns)]
        expected=[float(v) for series in chart['series'] for v in series['values']]
        assert len(actual)==len(expected),(n,len(actual),len(expected))
        assert np.allclose(actual,expected,rtol=0,atol=1e-12),n
        cache_values+=len(actual)
    for slide_id,t in [(12,'0.339'),(13,'2,497'),(17,'84.4%')]:
        text=''.join(ET.fromstring(z.read(f'ppt/slides/slide{slide_id}.xml')).itertext());assert t in text
    # A number cache for x and y is preserved for every scatter point.
assert sum(D['histogram']['counts'])==346
assert sum(D['example']['distribution']['counts'])==600
assert abs(D['example']['models']['Ensemble_DDPM']['prediction']-D['example']['distribution']['q50'])<1e-12
result={'all_passed':True,'source_hashes_checked':len(D['source_sha256']),'point_metric_groups_recomputed':groups,'native_chart_numbers_checked':cache_values,'slides':20,'speaker_notes':20,'main_slides':14,'talk_seconds':555,'deck_sha256':sha(DECK),'source_experiment_audit':D['experiment_audit'],'template_style':'Native PowerPoint re-layout inspired by Pascal Michaillat minimalist academic template; original source and MIT license retained locally.'}
(ROOT/'data/delivery_audit.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(result,ensure_ascii=False))
