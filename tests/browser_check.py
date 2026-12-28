"""Optional Chrome integration check: python tests/browser_check.py dildex2.html.

Uses the local Chrome executable, without any third-party browser/test packages.
"""
import html
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

QA=r'''<script>setTimeout(()=>{const checks=[];function check(name,ok){checks.push({name,ok});if(!ok)throw new Error(name)}
try{
const count=()=>document.querySelectorAll('#card-table tbody [data-horse]').length;
const active=R.filter(r=>!r.reserve).length;
check('initial viewport starts at heading',scrollY===0);
check('active declarations',count()===active);
$('course').value=R[0].Course;$('course').dispatchEvent(new Event('change'));
check('course filter',count()===R.filter(r=>!r.reserve&&r.Course===R[0].Course).length);
$('race').selectedIndex=1;$('race').dispatchEvent(new Event('change'));
check('race filter',count()===R.filter(r=>!r.reserve&&r.race_key===$('race').value).length);
$('search').value='ZZZ_NO_SUCH_RUNNER_123';$('search').dispatchEvent(new Event('input'));
check('search empty state',count()===0&&$('card-table').textContent.includes('No runners match'));
$('reset').click();check('reset',count()===active);
$('leaders').checked=true;$('leaders').dispatchEvent(new Event('change'));
check('top rank filter',count()===R.filter(r=>!r.reserve&&r.Rank===1).length);
$('reset').click();document.querySelector('[data-sort="Index"]').click();
const values=[...document.querySelectorAll('#card-table tbody .index')].map(e=>Number(e.textContent));
check('numeric sort',values.every((x,i)=>i===0||x>=values[i-1]));
document.querySelector('#card-table [data-horse]').click();
check('horse detail opens',$('details').open&&$('detail-table').tBodies[0].rows.length===factorNames.length);
$('close-detail').click();check('horse detail closes',!$('details').open);
document.querySelector('[data-view="factors"]').click();
check('factor matrix tab',$('view-factors').classList.contains('active'));
document.querySelector('[data-view="validation"]').click();
check('model tab and controls',$('view-validation').classList.contains('active')&&getComputedStyle($('filters')).display==='none');
document.querySelector('[data-view="card"]').click();$('reset').click();$('reserves').checked=true;$('reserves').dispatchEvent(new Event('change'));
check('reserve toggle',count()===R.length);
}catch(error){checks.push({name:'exception',ok:false,message:error.message})}
const node=document.createElement('pre');node.id='qa-results';node.textContent=JSON.stringify(checks);document.body.append(node);
},500);</script>'''


def main():
    chrome=shutil.which('google-chrome') or shutil.which('chromium') or shutil.which('chromium-browser')
    if not chrome:raise SystemExit('Chrome/Chromium is required for this optional check')
    card=Path(sys.argv[1] if len(sys.argv)>1 else 'dildex2.html').resolve()
    with tempfile.TemporaryDirectory(prefix='nags-browser-') as tmp:
        path=Path(tmp)/'check.html'
        content=card.read_text().replace('</body>',QA+'</body>')
        path.write_text(content)
        run=subprocess.run([chrome,'--headless','--no-sandbox','--disable-gpu','--disable-dev-shm-usage','--disable-background-networking','--virtual-time-budget=2000',f'--user-data-dir={tmp}/profile','--dump-dom',path.as_uri()],capture_output=True,text=True,timeout=60)
        match=re.search(r'<pre id="qa-results">(.*?)</pre>',run.stdout,re.S)
        if not match:raise SystemExit('Browser did not complete checks: '+run.stderr[-1500:])
        checks=json.loads(html.unescape(match.group(1)))
        print(json.dumps(checks,indent=2))
        if not all(c['ok'] for c in checks):raise SystemExit(1)


if __name__=='__main__':main()
