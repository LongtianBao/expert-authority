"""Build the standalone public report from the release JSON only (Python 3)."""
import json
from pathlib import Path
here=Path(__file__).resolve().parent
root=here.parent
def read(p):return json.loads(p.read_text())
studies=read(root/'results/studies.json')
for study in studies:study['rows']=read(root/study['rows_file'])
tables={n:read(root/f'results/{n}.json') for n in ['groups','screen','transfer','endpoints','contrasts']}
payload=json.dumps({'studies':studies,'tables':tables},ensure_ascii=False,separators=(',',':')).replace('<','\\u003c')
(here/'index.html').write_text((here/'template.html.in').read_text().replace('<!--DATA-->',payload))
