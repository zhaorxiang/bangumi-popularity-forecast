"""Download public presentation templates and their license for local reference."""
import hashlib, json, os, urllib.request, zipfile
from pathlib import Path
ROOT=Path(os.environ.get('BANGUMI_PRESENTATION_ROOT',Path(__file__).resolve().parents[1]))/'design_references'
ROOT.mkdir(exist_ok=True)
items=[
 ('michaillat_template.zip','https://codeload.github.com/pmichaillat/latex-presentation/zip/refs/heads/main'),
 ('michaillat_widescreen_demo.pdf','https://pascalmichaillat.org/cw.pdf'),
 ('MIT_LICENSE_michaillat.md','https://raw.githubusercontent.com/pmichaillat/latex-presentation/main/LICENSE.md'),
 ('SlidesGratis_Minimalist_Thesis_Defense.pptx','https://slidesgratis.org/download/SG70001/'),
]
results=[]
for filename,url in items:
    try:
        request=urllib.request.Request(url,headers={'User-Agent':'Mozilla/5.0'})
        with urllib.request.urlopen(request,timeout=35) as r:
            data=r.read(); final=r.url; content_type=r.headers.get('Content-Type','')
        dest=ROOT/filename;dest.write_bytes(data)
        if dest.suffix in ['.zip','.pptx']:
            assert zipfile.is_zipfile(dest), 'Expected an Office/ZIP archive'
        if dest.suffix=='.pdf':assert data.startswith(b'%PDF')
        results.append({'filename':filename,'source':url,'resolved_url':final,'bytes':len(data),'sha256':hashlib.sha256(data).hexdigest(),'content_type':content_type,'ok':True})
    except Exception as e:
        results.append({'filename':filename,'source':url,'ok':False,'error':str(e)})
(ROOT/'download_manifest.json').write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(results,ensure_ascii=False))
