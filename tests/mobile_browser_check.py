"""Chrome smoke check for the standalone sortable mobile card."""
import html
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

source=Path(sys.argv[1] if len(sys.argv)>1 else 'dildex2_mob.html').resolve()
qa='''<script>setTimeout(()=>{const issues=[],body=document.querySelector('tbody'),grouped=document.getElementById('grouped');
function verify(test,name){if(!test)issues.push(name)}
const original=[...body.rows],keys=[...document.querySelectorAll('thead button')].map(x=>x.dataset.sort);
verify(keys.join(',')==='course,time,horse,odds,ind,yes,win,place','headings');
verify(!document.querySelector('header').textContent.includes('Win and place chances')&&!document.querySelector('header').textContent.includes('Full site'),'no extra intro');
verify(grouped.checked,'grouped default');
verify(document.querySelector('thead th:nth-child(3)').getBoundingClientRect().width<=document.querySelector('table').getBoundingClientRect().width*.25,'horse column compact');verify([...document.querySelectorAll('thead th:nth-child(n+4) button')].every(b=>b.getBoundingClientRect().height>=30),'numeric sort tap areas');
verify(document.querySelector('table').scrollWidth<=document.querySelector('.wrap').clientWidth+1,'all columns fit viewport');verify(body.rows[0].getBoundingClientRect().height<=21,'compact row height');
const bookie=document.getElementById('bookie');if(bookie){verify(bookie.value==='Tote','Tote default');const name=[...bookie.options].map(o=>o.value).find(v=>v!=='Tote');const sample=Object.entries(variants[name]).find(([key,v])=>{const r=original.find(r=>r.dataset.race+'|'+r.dataset.horse===key);return r&&v[2]!=null&&Math.abs(Number(r.dataset.place)-v[3])>.01});if(sample){const row=original.find(r=>r.dataset.race+'|'+r.dataset.horse===sample[0]);bookie.value=name;bookie.dispatchEvent(new Event('change'));verify(Math.abs(Number(row.dataset.place)-sample[1][3])<.001,'bookie updates place chance');verify(row.cells[7].textContent===String(Math.round(sample[1][3])),'bookie display updates')}else verify(false,'offer changes a place chance')}
function checkDefault(){const rows=[...body.rows],raceKeys=[...new Set(rows.map(r=>r.dataset.race))],starts=raceKeys.map(k=>rows.find(r=>r.dataset.race===k));verify(starts.every((r,i)=>i===0||Number(starts[i-1].dataset.time)<=Number(r.dataset.time)),'time order');verify(raceKeys.every(k=>{const x=rows.filter(r=>r.dataset.race===k&&!r.classList.contains('reserve')).map(r=>r.dataset.odds===''?Infinity:Number(r.dataset.odds));return x.every((v,i)=>i===0||x[i-1]<=v)}),'odds within race')}
checkDefault();const firstInd=original[0].dataset.ind;document.querySelector('[data-sort=ind]').click();verify(document.querySelector('[data-sort=ind]').closest('th').getAttribute('aria-sort')==='ascending','index sort');
grouped.checked=false;grouped.dispatchEvent(new Event('change'));verify(!body.rows[0].classList.contains('start'),'ungrouped');
document.querySelector('[data-sort=yes]').click();verify(document.querySelector('[data-sort=yes]').closest('th').getAttribute('aria-sort')==='ascending','global yes sort');
document.getElementById('reset').click();checkDefault();verify(grouped.checked,'reset grouped');if(bookie){verify(bookie.value==='Tote','reset Tote');verify(original[0].dataset.ind===firstInd,'reset original runner values')}verify(body.rows.length===original.length,'row count');
const out=document.createElement('pre');out.id='qa-mobile';out.textContent=JSON.stringify(issues);document.body.append(out)},500)</script>'''
with tempfile.TemporaryDirectory() as tmp:
    page=Path(tmp)/'mobile.html'
    page.write_text(source.read_text().replace('</body>',qa+'</body>'))
    chrome=shutil.which('google-chrome') or shutil.which('chromium')
    run=subprocess.run([chrome,'--headless','--no-sandbox','--disable-gpu','--disable-dev-shm-usage','--disable-background-networking','--window-size=390,840','--virtual-time-budget=2000',f'--user-data-dir={tmp}/profile','--dump-dom',page.as_uri()],capture_output=True,text=True,timeout=60)
    match=re.search(r'<pre id="qa-mobile">(.*?)</pre>',run.stdout,re.S)
    if not match:raise SystemExit(f'Browser check did not finish: {run.stderr[-300:]}')
    result=html.unescape(match.group(1))
    print(result)
    if result!='[]':raise SystemExit(1)
