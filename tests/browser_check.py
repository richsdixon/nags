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

QA=r'''<script>setTimeout(async()=>{const checks=[];function check(name,ok){checks.push({name,ok});if(!ok)throw new Error(name)}
try{
await document.fonts.load('400 16px Figtree');await document.fonts.load('700 16px Figtree');await document.fonts.load('italic 700 16px Figtree');await document.fonts.ready;
const figtreeFaces=[...document.fonts].filter(face=>face.family.replaceAll('"','')==='Figtree');
const figtree=node=>getComputedStyle(node).fontFamily.replaceAll('"','').replaceAll("'",'')==='Figtree';
check('Figtree upright and italic font files actually loaded',figtreeFaces.length===2&&figtreeFaces.every(face=>face.status==='loaded')&&figtreeFaces.some(face=>face.style==='normal')&&figtreeFaces.some(face=>face.style==='italic'));
check('Figtree is enforced on every HTML element',[...document.querySelectorAll('body *')].every(figtree));
check('Bold headings use an upright Figtree face',getComputedStyle(document.querySelector('h1')).fontStyle==='normal'&&Number(getComputedStyle(document.querySelector('h1')).fontWeight)>=700);
const count=()=>document.querySelectorAll('#card-table tbody [data-horse]').length;
const active=R.length;
const gapOrder=(columns)=>columns.map(([key])=>key).join(',');
check('Card gap columns follow Yes',gapOrder(cols).includes('Index,Factors_in_favour,Gw,Gp,OR'));
check('Relative Card keeps Yes and gaps beside Index',gapOrder(relativeCols).includes('Index,Factors_in_favour,Gw,Gp,Win_chance,Place_chance'));
function cardGapsMatch(rows){const races=new Map();for(const row of rows){if(!races.has(row.race_key))races.set(row.race_key,[]);if(!row.reserve)races.get(row.race_key).push(row)}for(const field of races.values()){field.sort((a,b)=>b.Index-a.Index||String(a.Horse).localeCompare(String(b.Horse)));const places=Number(field[0]?.Places),second=field[1]?.Index,outside=field[places]?.Index;for(const row of field){const gw=row.Rank===1&&second!=null?+(field[0].Index-second).toFixed(2):null,gp=row.Rank<=places&&outside!=null?+(row.Index-outside).toFixed(2):null;if(gw==null?row.Gw!=null:Math.abs(row.Gw-gw)>.001)return false;if(gp==null?row.Gp!=null:Math.abs(row.Gp-gp)>.001)return false}}return rows.filter(r=>r.reserve).every(r=>r.Gw==null&&r.Gp==null)}
check('Tote gaps use the complete active field',cardGapsMatch(R));
document.querySelector('[data-view="stats"]').click();
check('Stats tab opens with independent controls',$('view-stats').classList.contains('active')&&$('filters').hidden);
for(const metric of ['win','place']){const point=$('roi-'+metric).querySelector('.roi-point');check(metric+' ROI chart has six race-type lines',$('roi-'+metric).querySelectorAll('polyline').length===6);point.dispatchEvent(new PointerEvent('pointermove',{bubbles:true,clientX:200,clientY:200}));check(metric+' ROI hover includes race count',!$('heat-tooltip').hidden&&$('heat-tooltip').textContent.includes('races'));$('roi-'+metric).dispatchEvent(new PointerEvent('pointerleave'))}
check('Heatmaps contain all held-out runners',heatRows.length===DATA.report.test.runners);
const heatControls=$('heat-race-menu').parentElement,heatHeight=heatControls.getBoundingClientRect().height;
$('heat-race-menu').open=true;check('Heatmap dropdown does not resize filter row',heatControls.getBoundingClientRect().height===heatHeight);$('heat-race-menu').open=false;
check('Unknown race types excluded',![...$('heat-groups').querySelectorAll('label')].some(x=>/unknown/i.test(x.textContent)));
for(const metric of ['win','place']){const cell=$('heat-'+metric).querySelector('.heat-cell');cell.dispatchEvent(new PointerEvent('pointermove',{bubbles:true,clientX:200,clientY:200}));check(metric+' heatmap custom hover',!$('heat-tooltip').hidden&&$('heat-tooltip').textContent.includes('runners')&&$('heat-tooltip').textContent.includes(metric));check(metric+' heatmap native tooltip removed',!cell.querySelector('title'));$('heat-'+metric).dispatchEvent(new PointerEvent('pointerleave'));check(metric+' hover clears',$('heat-tooltip').hidden)}

check('Heatmap cells obey distinct race minimum',[...document.querySelectorAll('#heat-win .heat-cell,#heat-place .heat-cell')].every(c=>+c.dataset.races>=30));
for(const [mode,pos] of [['index_top',7],['index_places',8],['yes_top',9],['yes_places',10]]){$('heat-rank').querySelectorAll('input').forEach(x=>x.checked=x.value===mode);renderHeatmaps();check('Heatmap rank filter '+mode,heatCells().reduce((n,c)=>n+c.n,0)===heatRows.filter(r=>r[pos]===1&&r[2]!=null&&r[2]>=0&&!/unknown/i.test(heatGroups[r[3]])).length)}
$('heat-reset').click();check('Heatmap Reset restores all ranks',!$('heat-rank').querySelector('input:checked'));
$('heat-rank').querySelectorAll('input').forEach(x=>x.checked=['index_top','yes_top'].includes(x.value));renderHeatmaps();
check('Heatmap rank checkboxes combine with AND',heatCells().reduce((n,c)=>n+c.n,0)===heatRows.filter(r=>r[7]===1&&r[9]===1&&r[2]!=null&&r[2]>=0&&!/unknown/i.test(heatGroups[r[3]])).length);
$('heat-reset').click();
const bg=heatBarGroups();check('Bar comparison has five overlapping groups',bg.length===5&&bg[4].n<=bg[2].n&&bg[4].n<=bg[3].n);$('heat-rank').querySelector('input').checked=true;check('Bar groups ignore rank checkboxes',heatBarGroups().map(g=>g.n).join()===bg.map(g=>g.n).join());$('heat-reset').click();const hc=heatCells();check('Heatmap place counts include wins and low odds',hc.every(c=>c.places>=c.wins)&&heatRows.some(r=>r[2]<5&&r[6]===1));
$('heat-count').value=999999;renderHeatmaps();check('Heatmap minimum removes sparse cells',!document.querySelector('#heat-win .heat-cell,#heat-place .heat-cell'));
$('heat-reset').click();$('heat-low').value=5;$('heat-high').value=12;renderHeatmaps();
check('Heatmap odds filter uses actual runner quotes',heatCells().reduce((s,c)=>s+c.n,0)===heatRows.filter(r=>r[2]!=null&&r[2]>=5&&r[2]<=12&&!/unknown/i.test(heatGroups[r[3]])).length);
$('heat-groups').querySelectorAll('input').forEach(c=>c.checked=false);renderHeatmaps();check('No selected race types gives empty heatmaps',heatCells().length===0);
$('heat-reset').click();document.querySelector('[data-view="card"]').click();

check('initial viewport starts at heading',scrollY===0);
check('active declarations',count()===active);
document.querySelector('[data-view="relative"]').click();
check('Relative Card shows full field',$('relative-table').tBodies[0].rows.length===active);
check('Relative Card has both chances',$('relative-table').tHead.textContent.includes('Win %')&&$('relative-table').tHead.textContent.includes('Place %'));
check('Race win probabilities sum to 100 percent',[...new Set(R.filter(r=>!r.reserve).map(r=>r.race_key))].every(key=>Math.abs(R.filter(r=>r.race_key===key&&!r.reserve).reduce((n,r)=>n+r.Win_chance,0)-100)<.02));
check('Race place probabilities sum to supplied places',[...new Set(R.filter(r=>!r.reserve&&Number.isFinite(r.Places)).map(r=>r.race_key))].every(key=>{const field=R.filter(r=>r.race_key===key&&!r.reserve);return Math.abs(field.reduce((n,r)=>n+r.Place_chance,0)-field[0].Places*100)<.02}));
document.querySelector('[data-view="card"]').click();

check('Course dropdown abbreviates labels but keeps full values',[...$('course').options].filter(o=>o.value).every(o=>o.textContent===o.value.slice(0,8)&&o.title===o.value));
check('Race dropdown shows short course and four-digit time',[...$('race').options].filter(o=>o.value).every(o=>/^.{1,8} \d{4}$/.test(o.textContent)&&o.title.includes(':')));
check('compact card rows',document.querySelector('#card-table tbody tr').getBoundingClientRect().height<=24);
const compactCardHeight=[...$('card-table').tBodies[0].rows].find(row=>!row.classList.contains('race-start')).getBoundingClientRect().height;
check('intro moved off card',document.querySelectorAll('main > .intro').length===0);
if(DATA.bookmakers?.variants){
 check('bookmaker menu starts at Tote',!$('bookmaker-filter').hidden&&$('bookmaker').value==='Tote'&&[...$('bookmaker').options].map(o=>o.value).join(',')==='Tote,Sky Bet,Ladbrokes,William Hill,bet365');
 check('Card has a compact Pl column',$('card-table').tHead.textContent.includes('Pl'));
 const tote=R.map(r=>[r.race_key,r.Horse,r.Places,r.Index]);
 for(const bookie of ['Sky Bet','Ladbrokes','William Hill','bet365']){
  $('bookmaker').value=bookie;$('bookmaker').dispatchEvent(new Event('change'));
  const offers=DATA.bookmakers.variants[bookie].offers;
  check(bookie+' relative win chances remain normalized',[...new Set(R.filter(r=>!r.reserve).map(r=>r.race_key))].every(key=>Math.abs(R.filter(r=>r.race_key===key&&!r.reserve).reduce((n,r)=>n+r.Win_chance,0)-100)<.02));
  check(bookie+' relative place chances reflect offered places',R.filter(r=>offers[r.race_key]&&!r.reserve).every(r=>Number.isFinite(r.Place_chance)));
  check(bookie+' offer places appear in dark red',R.filter(r=>offers[r.race_key]).every(r=>r.Places===offers[r.race_key].places&&r.Offer_Places)&&$('card-table').querySelectorAll('.offer-places').length===R.filter(r=>offers[r.race_key]).length);
  check(bookie+' gaps match its scored Index and places',cardGapsMatch(R));
  check(bookie+' leaves other races at Tote places',R.filter(r=>!offers[r.race_key]).every(r=>r.Places===tote.find(([key,horse])=>key===r.race_key&&horse===r.Horse)[2]));
  document.querySelector('[data-view="scatter"]').click();
  const dot=$('yes-scatter-plot').querySelector('[data-point]');dot.dispatchEvent(new PointerEvent('pointermove',{bubbles:true,clientX:100,clientY:100}));
  check(bookie+' Yes Scatter hover survives switching',!$('scatter-tooltip').hidden&&$('scatter-tooltip').textContent.includes(R[Number(dot.dataset.point)].Horse));
  document.querySelector('[data-view="card"]').click();
 }
 $('bookmaker').value='Tote';$('bookmaker').dispatchEvent(new Event('change'));
 check('Tote switch restores original card',R.every((r,i)=>r.race_key===tote[i][0]&&r.Horse===tote[i][1]&&r.Places===tote[i][2]&&r.Index===tote[i][3])&&$('card-table').querySelectorAll('.offer-places').length===0);
 $('bookmaker').value='Sky Bet';$('bookmaker').dispatchEvent(new Event('change'));$('reset').click();
 check('Card Reset restores Tote places',$('bookmaker').value==='Tote'&&$('card-table').querySelectorAll('.offer-places').length===0);
}
document.querySelector('.sidebar [data-view="about"]').click();
check('about tab contains introduction',$('view-about').textContent.includes('Compare each horse with its rivals')&&$('filters').hidden);
document.querySelector('.sidebar [data-view="explainer"]').click();
const explained=[...$('view-explainer').querySelectorAll('.explainer-table tbody th')].map(x=>x.textContent.trim());
check('Explainer is last sidebar tab and covers both Card tables',document.querySelector('.sidebar nav button:last-child').dataset.view==='explainer'&&$('view-explainer').classList.contains('active')&&$('filters').hidden&&[...new Set([...cols,...relativeCols].map(([,label])=>label))].every(label=>explained.includes(label)));
document.querySelector('[data-view="scatter"]').click();
const plot=$('scatter-plot'), valid=R.filter(r=>Number.isFinite(r.odds_fractional)&&r.odds_fractional>0&&Number.isFinite(r.Index));
check('Both scatters share one sidebar page',document.querySelectorAll('.sidebar [data-view="scatter"]').length===1&&!document.querySelector('.sidebar [data-view="yes-scatter"]')&&$('view-scatter').contains($('yes-scatter-plot')));
check('Scatter charts sit side by side',getComputedStyle($('view-scatter').querySelector('.scatter-grid')).gridTemplateColumns.split(' ').length===2);
check('Scatter axis fonts enlarged',PLOT_STYLE.xTitleFont===18&&PLOT_STYLE.yTitleFont===18&&PLOT_STYLE.xTickFont===14&&PLOT_STYLE.yTickFont===14);
check('scatter marker count',plot.querySelectorAll('.runner-dot').length===valid.length);
check('Scatter axes and labels use Figtree',[...plot.querySelectorAll('text')].every(figtree));
check('hybrid Odds on X and linear Index on Y',plot.dataset.xScale==='hybrid'&&plot.dataset.xMetric==='odds'&&plot.dataset.yMetric==='index'&&plot.dataset.yScale==='linear'&&plot.textContent.includes('Odds (fractional, hybrid scale)'));
check('requested odds ticks',[...plot.querySelectorAll('.x-tick')].map(t=>Number(t.textContent)).join(',')==='1,2,5,8,10,12,14,16,20,25,50');
check('race leaders filled',plot.querySelectorAll('.runner-dot[data-leader="true"]').length===valid.filter(r=>r.Rank===1).length);
check('other markers hollow',[...plot.querySelectorAll('.runner-dot[data-leader="false"]')].every(e=>e.getAttribute('fill')==='none'));
const leader=plot.querySelector('.runner-dot[data-leader="true"]').closest('[data-point]'), horse=R[Number(leader.dataset.point)];
check('native browser tooltips disabled',plot.querySelector('title,[title]')===null);
check('accessible marker details retained',leader.getAttribute('aria-label').includes(horse.Horse)&&leader.getAttribute('aria-label').includes(horse.Jockey)&&leader.getAttribute('aria-label').includes(horse.Trainer));
leader.dispatchEvent(new PointerEvent('pointermove',{bubbles:true,clientX:150,clientY:150}));
check('hover details',$('scatter-tooltip').textContent.includes(horse.Horse)&&$('scatter-tooltip').textContent.includes(horse.Jockey)&&$('scatter-tooltip').textContent.includes(horse.Trainer)&&$('scatter-tooltip').textContent.includes(horse.Course)&&$('scatter-tooltip').textContent.includes('1/'+horse.field_size+'/'+horse.Places));
check('odds scatter has dedicated Odds row',$('scatter-tooltip').querySelector('[data-tooltip-field="odds"]').textContent==='Odds: '+svgNumber(horse.odds_fractional));
const indexMax=Math.max(...valid.map(r=>r.Index)),indexMin=Math.min(...valid.map(r=>r.Index));
check('Index Y range tight',Number(plot.dataset.yMax)>=indexMax&&Number(plot.dataset.yMax)<=indexMax+(indexMax-indexMin)*.031&&Number(plot.dataset.yMin)>=indexMin-(indexMax-indexMin)*.031);
const dot=leader.querySelector('.runner-dot'),expectedX=62+(oddsTransform(horse.odds_fractional)-oddsTransform(Number(plot.dataset.xMin)))/(oddsTransform(Number(plot.dataset.xMax))-oddsTransform(Number(plot.dataset.xMin)))*(plot.viewBox.baseVal.width-82);
check('X positions follow hybrid Odds',Math.abs(Number(dot.getAttribute('cx'))-expectedX)<.001);
check('low odds occupy less space than pure log',(oddsTransform(5)-oddsTransform(.4444444444))/(oddsTransform(200)-oddsTransform(.4444444444))<.65*((Math.log(5)-Math.log(.4444444444))/(Math.log(200)-Math.log(.4444444444))));
check('hybrid scale preserves original odds',[0,.4444444444,1,5,14,50,200].every(value=>Math.abs(oddsInverse(oddsTransform(value))-value)<1e-8));
check('Odds scatter keeps original marker size',[...plot.querySelectorAll('.runner-dot')].every(marker=>Number(marker.getAttribute('r'))===3));
const expectedY=24+(Number(plot.dataset.yMax)-horse.Index)/(Number(plot.dataset.yMax)-Number(plot.dataset.yMin))*(plot.viewBox.baseVal.height-82);
check('Y positions follow linear Index',Math.abs(Number(dot.getAttribute('cy'))-expectedY)<.001);
function zoomButton(prefix,action){return document.querySelector('[data-zoom-plot="'+prefix+'"][data-zoom-action="'+action+'"]')}
function domain(svg){return [Number(svg.dataset.xMin),Number(svg.dataset.xMax),Number(svg.dataset.yMin),Number(svg.dataset.yMax)]}
function sameDomain(a,b){return a.every((value,i)=>Math.abs(value-b[i])<1e-7)}
function plotPointer(svg,type,x,y){const rect=svg.getBoundingClientRect(),vb=svg.viewBox.baseVal;svg.dispatchEvent(new PointerEvent(type,{bubbles:true,pointerId:1,button:0,clientX:rect.left+x/vb.width*rect.width,clientY:rect.top+y/vb.height*rect.height}));}
const fullOddsDomain=domain(plot);
zoomButton('scatter','in').click();
check('zoom in narrows both axes',plot.dataset.zoomed==='true'&&Number(plot.dataset.yMax)-Number(plot.dataset.yMin)<(fullOddsDomain[3]-fullOddsDomain[2])*.51);
check('zoomed dots stay within axes',[...plot.querySelectorAll('.runner-dot')].every(marker=>Number(marker.getAttribute('cx'))>=62&&Number(marker.getAttribute('cx'))<=plot.viewBox.baseVal.width-20&&Number(marker.getAttribute('cy'))>=24&&Number(marker.getAttribute('cy'))<=plot.viewBox.baseVal.height-58));
zoomButton('scatter','out').click();check('zoom out restores full range',sameDomain(domain(plot),fullOddsDomain)&&plot.dataset.zoomed==='false');
zoomButton('scatter','drag').click();
let zg=scatterZoom.scatter.geometry;
plotPointer(plot,'pointerdown',zg.left+zg.pw*.2,zg.top+zg.ph*.2);
plotPointer(plot,'pointermove',zg.left+zg.pw*.7,zg.top+zg.ph*.7);
check('drag selection is visible',plot.querySelector('.zoom-selection')!==null);
plotPointer(plot,'pointerup',zg.left+zg.pw*.7,zg.top+zg.ph*.7);
check('box zoom narrows selected region',plot.dataset.zoomed==='true'&&Math.abs((Number(plot.dataset.yMax)-Number(plot.dataset.yMin))/(fullOddsDomain[3]-fullOddsDomain[2])-.5)<1e-6);
check('hover includes exact Index',scatterLabel(horse).includes('Index: '+horse.Index.toFixed(2)));
zoomButton('scatter','reset').click();check('Reset zoom restores all horses',sameDomain(domain(plot),fullOddsDomain)&&plot.querySelectorAll('.runner-dot').length===valid.length);
zoomButton('scatter','drag').click();zg=scatterZoom.scatter.geometry;
plotPointer(plot,'pointerdown',zg.left+10,zg.top+10);plotPointer(plot,'pointermove',zg.left+80,zg.top+80);
document.dispatchEvent(new KeyboardEvent('keydown',{key:'Escape',bubbles:true}));
check('Escape cancels selection',plot.querySelector('.zoom-selection')===null&&zoomButton('scatter','drag').getAttribute('aria-pressed')==='false'&&sameDomain(domain(plot),fullOddsDomain));
zoomButton('scatter','in').click();plot.dispatchEvent(new MouseEvent('dblclick',{bubbles:true}));
check('double click restores full zoom',sameDomain(domain(plot),fullOddsDomain));
zoomButton('scatter','in').click();
$('course').value=R[0].Course;$('course').dispatchEvent(new Event('change'));
check('changing filters resets zoom',plot.dataset.zoomed==='false');
$('reset').click();

$('course').value=R[0].Course;$('course').dispatchEvent(new Event('change'));$('race').selectedIndex=1;$('race').dispatchEvent(new Event('change'));
check('scatter shares race filters',plot.querySelectorAll('.runner-dot').length===filtered().filter(r=>Number.isFinite(r.odds_fractional)&&r.odds_fractional>0&&Number.isFinite(r.Index)).length);
$('search').value='ZZZ_NO_SUCH_RUNNER_123';$('search').dispatchEvent(new Event('input'));
check('scatter empty state',plot.querySelectorAll('.runner-dot').length===0&&plot.textContent.includes('No plottable runners'));
$('reset').click();document.querySelector('[data-view="scatter"]').click();
const yesPlot=$('yes-scatter-plot'),yesRows=R.filter(r=>Number.isFinite(r.Factors_in_favour)&&Number.isFinite(r.Index));
check('second scatter uses linear Yes and Index axes',yesPlot.dataset.xMetric==='yes'&&yesPlot.dataset.xScale==='linear'&&yesPlot.dataset.yMetric==='index'&&yesPlot.dataset.yScale==='linear');
check('second scatter includes all valid Yes counts',yesPlot.querySelectorAll('.runner-dot').length===yesRows.length);
check('Yes scatter axes and labels use Figtree',[...yesPlot.querySelectorAll('text')].every(figtree));
check('Yes scatter markers are larger',[...yesPlot.querySelectorAll('.runner-dot')].every(marker=>Number(marker.getAttribute('r'))===6&&Number(marker.getAttribute('stroke-width'))===1.6));
check('Yes ticks are integer counts',[...yesPlot.querySelectorAll('.x-tick')].every(t=>Number.isInteger(Number(t.textContent))));
check('odds colour boundaries',oddsBand(4.999).name==='blue'&&oddsBand(5).name==='orange'&&oddsBand(14).name==='orange'&&oddsBand(14.001).name==='red'&&oddsBand(null).name==='unknown');
check('all second-scatter colours and leader fills',[...yesPlot.querySelectorAll('.runner-dot')].every(marker=>{const r=R[Number(marker.parentElement.dataset.point)],band=oddsBand(r.odds_fractional);return marker.getAttribute('stroke')===band.color&&marker.getAttribute('fill')===(r.Rank===1?band.color:'none')}));
const yesLeader=yesPlot.querySelector('.runner-dot[data-leader="true"]').closest('[data-point]'),yr=R[Number(yesLeader.dataset.point)],ydot=yesLeader.querySelector('.runner-dot');
const yesX=62+(yr.Factors_in_favour-Number(yesPlot.dataset.xMin))/(Number(yesPlot.dataset.xMax)-Number(yesPlot.dataset.xMin))*(yesPlot.viewBox.baseVal.width-82);
const yesY=24+(Number(yesPlot.dataset.yMax)-yr.Index)/(Number(yesPlot.dataset.yMax)-Number(yesPlot.dataset.yMin))*(yesPlot.viewBox.baseVal.height-82);
check('second scatter positions are linear',Math.abs(Number(ydot.getAttribute('cx'))-yesX)<.001&&Math.abs(Number(ydot.getAttribute('cy'))-yesY)<.001);
const fullYesDomain=domain(yesPlot);
zoomButton('yes-scatter','in').click();check('Yes scatter zoom works',yesPlot.dataset.zoomed==='true');
document.querySelector('[data-view="scatter"]').click();check('plots have independent zoom',plot.dataset.zoomed==='false');
document.querySelector('[data-view="scatter"]').click();check('zoom persists across tabs',yesPlot.dataset.zoomed==='true');
zoomButton('yes-scatter','reset').click();check('Yes Reset zoom restores full domain',sameDomain(domain(yesPlot),fullYesDomain));
zoomButton('yes-scatter','drag').click();zg=scatterZoom['yes-scatter'].geometry;
const verticalX=zg.left+zg.pw/2;
plotPointer(yesPlot,'pointerdown',verticalX,zg.top+zg.ph*.2);plotPointer(yesPlot,'pointermove',verticalX,zg.top+zg.ph*.6);plotPointer(yesPlot,'pointerup',verticalX,zg.top+zg.ph*.6);
check('vertical drag zooms Index without changing Yes range',Math.abs(Number(yesPlot.dataset.xMin)-fullYesDomain[0])<1e-7&&Math.abs(Number(yesPlot.dataset.xMax)-fullYesDomain[1])<1e-7&&Number(yesPlot.dataset.yMax)-Number(yesPlot.dataset.yMin)<(fullYesDomain[3]-fullYesDomain[2])*.41);
zoomButton('yes-scatter','reset').click();

yesPlot.querySelector('[data-point="'+yesLeader.dataset.point+'"]').dispatchEvent(new PointerEvent('pointermove',{bubbles:true,clientX:150,clientY:150}));
check('second scatter hover includes Yes count',$('scatter-tooltip').textContent.includes(yr.Horse)&&$('scatter-tooltip').textContent.includes('Yes: '+yr.Factors_in_favour));
check('Yes scatter has dedicated Odds row',$('scatter-tooltip').querySelector('[data-tooltip-field="odds"]').textContent==='Odds: '+svgNumber(yr.odds_fractional));
check('second scatter has no native duplicate tooltip',yesPlot.querySelector('title,[title]')===null);
const unknownPoint=[...yesPlot.querySelectorAll('[data-point]')].find(e=>!Number.isFinite(R[Number(e.dataset.point)].odds_fractional));
if(unknownPoint){unknownPoint.dispatchEvent(new PointerEvent('pointermove',{bubbles:true,clientX:150,clientY:150}));check('missing odds remain labelled unavailable',$('scatter-tooltip').textContent.includes('Odds: Unavailable'));}
const bandButtons=[...document.querySelectorAll('[data-yes-band]')];
check('odds bands start enabled',bandButtons.length===4&&bandButtons.every(b=>b.getAttribute('aria-pressed')==='true'));
for(const button of bandButtons){const band=button.dataset.yesBand;button.click();
check('hide odds band '+band,button.getAttribute('aria-pressed')==='false'&&yesPlot.querySelectorAll('.runner-dot[data-odds-band="'+band+'"]').length===0&&yesPlot.querySelectorAll('.runner-dot').length===yesRows.filter(r=>oddsBand(r.odds_fractional).name!==band).length);
button.click();check('restore odds band '+band,button.getAttribute('aria-pressed')==='true'&&yesPlot.querySelectorAll('.runner-dot').length===yesRows.length);}
bandButtons.forEach(b=>b.click());
check('all odds bands can be hidden',yesPlot.querySelectorAll('.runner-dot').length===0&&yesPlot.textContent.includes('selected odds bands'));
document.querySelector('[data-yes-band="blue"]').click();
check('one odds band can be shown alone',yesPlot.querySelectorAll('.runner-dot').length===yesRows.filter(r=>oddsBand(r.odds_fractional).name==='blue').length&&[...yesPlot.querySelectorAll('.runner-dot')].every(d=>d.dataset.oddsBand==='blue'));
document.querySelector('[data-view="scatter"]').click();
check('Yes odds bands do not affect original scatter',$('scatter-plot').querySelectorAll('.runner-dot').length===valid.length);
document.querySelector('[data-view="scatter"]').click();
check('odds selection persists across tabs',document.querySelector('[data-yes-band="red"]').getAttribute('aria-pressed')==='false'&&[...yesPlot.querySelectorAll('.runner-dot')].every(d=>d.dataset.oddsBand==='blue'));
$('within-places').checked=true;$('within-places').dispatchEvent(new Event('change'));
check('odds bands combine with place rank filter',yesPlot.querySelectorAll('.runner-dot').length===yesRows.filter(r=>r.Rank>=1&&r.Rank<=r.Places&&oddsBand(r.odds_fractional).name==='blue').length);
$('reset').click();
check('reset restores all odds bands',bandButtons.every(b=>b.getAttribute('aria-pressed')==='true')&&yesPlot.querySelectorAll('.runner-dot').length===yesRows.length);
zoomButton('yes-scatter','in').click();$('reset').click();check('global Reset also clears zoom',yesPlot.dataset.zoomed==='false'&&scatterZoom.scatter.window===null);
$('leaders').checked=true;$('leaders').dispatchEvent(new Event('change'));
check('top rank filter applies to second scatter',yesPlot.querySelectorAll('.runner-dot').length===yesRows.filter(r=>r.reserve||r.Rank===1).length);
$('within-places').checked=true;$('within-places').dispatchEvent(new Event('change'));
check('place filter applies to second scatter',yesPlot.querySelectorAll('.runner-dot').length===yesRows.filter(r=>r.reserve||(r.Rank>=1&&r.Rank<=r.Places)).length);
$('reset').click();$('course').value=R[0].Course;$('course').dispatchEvent(new Event('change'));$('race').selectedIndex=1;$('race').dispatchEvent(new Event('change'));
check('race filter applies to second scatter',yesPlot.querySelectorAll('.runner-dot').length===filtered().length);
$('search').value='ZZZ_NO_SUCH_RUNNER_123';$('search').dispatchEvent(new Event('input'));
check('second scatter empty state',yesPlot.querySelectorAll('.runner-dot').length===0&&yesPlot.textContent.includes('No plottable runners'));
$('reset').click();document.querySelector('[data-view="card"]').click();
$('course').value=R[0].Course;$('course').dispatchEvent(new Event('change'));
check('course filter',count()===R.filter(r=>r.Course===R[0].Course).length);
$('race').selectedIndex=1;$('race').dispatchEvent(new Event('change'));
check('race filter',count()===R.filter(r=>r.race_key===$('race').value).length);
$('search').value='ZZZ_NO_SUCH_RUNNER_123';$('search').dispatchEvent(new Event('input'));
check('search empty state',count()===0&&$('card-table').textContent.includes('No runners match'));
$('reset').click();check('reset',count()===active);
$('leaders').checked=true;$('leaders').dispatchEvent(new Event('change'));
check('top rank filter',count()===R.filter(r=>r.reserve||r.Rank===1).length);
$('within-places').checked=true;$('within-places').dispatchEvent(new Event('change'));
const placeRanked=R.filter(r=>r.reserve||(Number.isFinite(r.Rank)&&r.Rank>=1&&r.Rank<=r.Places));
check('place rank uses each races places',count()===placeRanked.length);
check('place rank switches off top only',!$('leaders').checked);

check('reserves remain visible alongside place-filtered runners',count()===placeRanked.length);

document.querySelector('[data-view="scatter"]').click();
check('place filter applies to scatter',$('scatter-plot').querySelectorAll('.runner-dot').length===placeRanked.filter(r=>r.odds_fractional>0&&Number.isFinite(r.Index)).length);
document.querySelector('[data-view="card"]').click();
$('leaders').checked=true;$('leaders').dispatchEvent(new Event('change'));
check('top only switches off place rank',!$('within-places').checked&&count()===R.filter(r=>r.reserve||r.Rank===1).length);
$('within-places').checked=true;$('within-places').dispatchEvent(new Event('change'));$('reset').click();
check('reset clears both rank filters',!$('within-places').checked&&!$('leaders').checked&&count()===active);

$('reset').click();$('sort-group-races').checked=false;$('sort-group-races').dispatchEvent(new Event('change'));document.querySelector('[data-sort="Index"]').click();
const values=[...document.querySelectorAll('#card-table tbody .index')].map(e=>Number(e.textContent));
check('numeric sort',values.every((x,i)=>i===0||x>=values[i-1]));
document.querySelector('#card-table [data-horse]').click();
check('horse detail opens',$('details').open&&$('detail-table').tBodies[0].rows.length===factorNames.length);
$('close-detail').click();check('horse detail closes',!$('details').open);
document.querySelector('[data-view="factors"]').click();
check('factor matrix tab',$('view-factors').classList.contains('active'));

const factorTable=$('factor-table');
check('Factors rows match compact Card rows',factorTable.tBodies[0].rows[0].getBoundingClientRect().height<=24&&Math.abs(factorTable.tBodies[0].rows[0].getBoundingClientRect().height-compactCardHeight)<1);
check('Yes count immediately follows Index',factorTable.tHead.rows[0].cells[2].textContent.includes('Index')&&factorTable.tHead.rows[0].cells[3].textContent.trim()==='Yes');
check('Yes counts equal visible positive factors',[...factorTable.tBodies[0].rows].every(row=>Number(row.cells[3].textContent)===[...row.cells].slice(5).filter(cell=>cell.textContent==='Yes').length));
function numericCells(table,key){const index=table.querySelector('[data-sort="'+key+'"]').closest('th').cellIndex;return [...table.tBodies[0].rows].map(row=>row.cells[index].textContent.trim()==='—'?null:Number(row.cells[index].textContent))}
function ordered(values,direction){let missing=false;return values.every((value,i)=>{if(value===null){missing=true;return true}return !missing&&(i===0||direction*(value-values[i-1])>=0)})}
for(const key of ['Index','Factors_in_favour','odds_fractional']){
  $('reset').click();$('sort-group-races').checked=false;$('sort-group-races').dispatchEvent(new Event('change'));if(sortKey!==key||sortDir!==1)factorTable.querySelector('[data-sort="'+key+'"]').click();
  check('Factors numeric ascending '+key,ordered(numericCells(factorTable,key),1)&&factorTable.querySelector('[data-sort="'+key+'"]').closest('th').getAttribute('aria-sort')==='ascending');
  factorTable.querySelector('[data-sort="'+key+'"]').click();
  check('Factors numeric descending '+key,ordered(numericCells(factorTable,key),-1)&&factorTable.querySelector('[data-sort="'+key+'"]').closest('th').getAttribute('aria-sort')==='descending');
}
check('Sorting stays shared between Factors and Card',[...factorTable.querySelectorAll('[data-horse]')].every((button,i)=>button.dataset.horse===$('card-table').querySelectorAll('[data-horse]')[i].dataset.horse));
$('reset').click();
check('Odds range defaults to all rows including missing',count()===active&&$('odds-range-value').textContent.includes('including unavailable'));
const lowOddsIndex=oddsValues.findIndex(value=>value>=5),highOddsIndex=oddsValues.findLastIndex(value=>value<=14);
function moveOdds(id,value){$(id).value=id.startsWith('odds-')?oddsValues[value]:value;$(id).dispatchEvent(new Event('input',{bubbles:true}))}
moveOdds('odds-max',highOddsIndex);moveOdds('odds-min',lowOddsIndex);
const oddsRows=R.filter(r=>Number.isFinite(r.odds_fractional)&&r.odds_fractional>=oddsValues[lowOddsIndex]&&r.odds_fractional<=oddsValues[highOddsIndex]);
check('Odds endpoints filter inclusively',filtered().length===oddsRows.length&&filtered().every(r=>oddsRows.includes(r))&&oddsRows.some(r=>r.odds_fractional===oddsValues[lowOddsIndex])&&oddsRows.some(r=>r.odds_fractional===oddsValues[highOddsIndex]));
check('Odds range display uses actual fractional values',$('odds-range-value').textContent===oddsText(oddsValues[lowOddsIndex])+' to '+oddsText(oddsValues[highOddsIndex]));
check('Odds inputs use one-unit arrow steps',$('odds-min').type==='number'&&$('odds-max').type==='number'&&$('odds-min').step==='1'&&$('odds-max').step==='1');
check('Unused top-panel filters removed',$('group')===null&&$('distance')===null&&$('sort-then')===null&&$('sort-then-dir')===null&&$('sort-group-races').closest('label').textContent.includes('Races Grouped'));
moveOdds('odds-min',oddsValues.indexOf(2.5));moveOdds('odds-max',oddsValues.indexOf(3.5));
check('Fractional odds can be entered',filtered().every(r=>Number.isFinite(r.odds_fractional)&&r.odds_fractional>=2.5&&r.odds_fractional<=3.5));
moveOdds('odds-max',highOddsIndex);moveOdds('odds-min',lowOddsIndex);
check('Odds range filters Factors',factorTable.querySelectorAll('tbody [data-horse]').length===oddsRows.length);
document.querySelector('[data-view="card"]').click();check('Odds range retained on Card',count()===oddsRows.length&&Number($('odds-min').value)===oddsValues[lowOddsIndex]);
$('sort-group-races').checked=false;$('sort-group-races').dispatchEvent(new Event('change'));$('card-table').querySelector('[data-sort="odds_fractional"]').click();check('Card odds sorting works within entered range',ordered(numericCells($('card-table'),'odds_fractional'),sortDir));
document.querySelector('[data-view="scatter"]').click();check('Odds range filters Odds scatter',plot.querySelectorAll('.runner-dot').length===oddsRows.filter(r=>r.odds_fractional>0).length);
document.querySelector('[data-view="scatter"]').click();check('Odds range filters Yes scatter',yesPlot.querySelectorAll('.runner-dot').length===oddsRows.length);
document.querySelector('[data-yes-band="orange"]').click();check('Odds range combines with Yes scatter band toggles',yesPlot.querySelectorAll('.runner-dot').length===0);
document.querySelector('[data-yes-band="orange"]').click();
$('leaders').checked=true;$('leaders').dispatchEvent(new Event('change'));check('Odds range combines with rank filters',filtered().length===oddsRows.filter(r=>r.Rank===1).length);
$('reset').click();check('Reset restores odds range and missing odds',Number($('odds-min').value)===0&&Number($('odds-max').value)===oddsMaximum&&count()===active&&yesPlot.querySelectorAll('.runner-dot').length===yesRows.length);
moveOdds('odds-max',highOddsIndex);moveOdds('odds-min',oddsLast);check('Minimum cannot exceed maximum',Number($('odds-min').value)===oddsValues[highOddsIndex]&&Number($('odds-min').value)<=Number($('odds-max').value));
moveOdds('odds-max',0);check('Maximum cannot fall below minimum',Number($('odds-max').value)===oddsValues[highOddsIndex]);
$('reset').click();document.querySelector('[data-view="factors"]').click();
$('search').value='ZZZ_NO_SUCH_RUNNER_123';$('search').dispatchEvent(new Event('input'));check('Factors empty state includes correct column span',factorTable.querySelectorAll('tbody [data-horse]').length===0&&factorTable.tBodies[0].textContent.includes('No runners match')&&factorTable.tBodies[0].rows[0].cells[0].colSpan===5+factorNames.length);
$('reset').click();

document.querySelector('[data-view="validation"]').click();
check('model tab and controls',$('view-validation').classList.contains('active')&&getComputedStyle($('filters')).display==='none');


document.querySelector('[data-view="success"]').click();
const money=text=>Number(text.replace(/[^0-9.-]/g,''));
const overall=key=>{const cells=$('success-index-summary').querySelectorAll('.success-result-grid>div');return ({selections:cells[7],stake:cells[8],return:cells[9],'profit-pct':cells[11]})[key]};
const sumField=(rows,key)=>rows.reduce((sum,row)=>sum+(row[key]||0),0);
function checkOverall(name,rows){const stake=sumField(rows,'strategy_stake'),returned=sumField(rows,'strategy_return');check(name,Math.abs(money(overall('stake').textContent)-stake)<.011&&Math.abs(money(overall('return').textContent)-returned)<.011&&(!stake?overall('profit-pct').textContent==='—':Math.abs(parseFloat(overall('profit-pct').textContent)-100*(returned-stake)/stake)<.011))}
const packedAudit=DATA.success.observations;
const auditCandidates=packedAudit.values.map(values=>Object.fromEntries(packedAudit.columns.map((key,i)=>[key,values[i]])));
const auditTop=auditCandidates.filter(row=>row.top_pick===1);
const favouriteRows=auditCandidates.filter(row=>row.favourite_pick===1);
check('One unique favourite per race',new Set(favouriteRows.map(row=>row.race_index)).size===favouriteRows.length);
check('Favourite and Index summaries have aligned rows',$('success-index-summary').children.length===24&&$('success-favourite-summary').children.length===24);
check('Favourite summary matches settled selection count',Number($('success-favourite-summary').children[7].textContent.replaceAll(',',''))===favouriteRows.length);
const favouriteCount=()=>Number($('success-favourite-summary').children[7].textContent.replaceAll(',',''));
const originalFavouriteCount=favouriteCount();
$('success-race-type').value=successGroups[0].race_type;$('success-race-type').dispatchEvent(new Event('change'));
check('Race type does not filter Favourite Pick',favouriteCount()===originalFavouriteCount);
$('success-race-type').value='';$('success-race-type').dispatchEvent(new Event('change'));
$('success-odds-max').value=Math.floor(successOddsLast/2);$('success-odds-max').dispatchEvent(new Event('input'));
check('Success odds range filters Favourite Pick',favouriteCount()===favouriteRows.filter(row=>row.odds_fractional<=successOddsValues[Math.floor(successOddsLast/2)]+1e-8).length);
resetSuccessOddsRange();renderSuccess();

const auditMoney=rows=>rows.map(row=>({strategy_stake:row.win_stake+row.place_stake,strategy_return:row.win_return+row.place_return}));
function setSuccessNumber(id,value){$(id).value=value;$(id).dispatchEvent(new Event('input',{bubbles:true}))}
check('Success starts with all races and all handicap types',$('view-success').classList.contains('active')&&!$('filters').hidden&&!$('success-filters').hidden&&$('success-race-type').value===''&&$('success-handicap').value==='');
check('Success class and prize fields are embedded',auditCandidates.every(row=>Object.hasOwn(row,'Class')&&Object.hasOwn(row,'Prize'))&&$('success-class-options').querySelector('input[value="unclassified"]')&&$('success-prize-min').step==='1');
const classChecks=[...$('success-class-options').querySelectorAll('input')];
classChecks.forEach(input=>input.checked=input.value==='unclassified');$('success-class-options').dispatchEvent(new Event('change'));
check('No class can be selected alone',successMatchingSelections().length===auditTop.filter(row=>row.Class==null).length&&favouriteCount()===originalFavouriteCount);
classChecks.forEach(input=>input.checked=input.value==='4');$('success-class-options').dispatchEvent(new Event('change'));
setSuccessNumber('success-prize-min',1000);setSuccessNumber('success-prize-max',10000);
const classPrizeRows=auditTop.filter(row=>row.Class===4&&row.Prize>=1000&&row.Prize<=10000);
check('Class and Prize ranges combine',successMatchingSelections().length===classPrizeRows.length&&favouriteCount()===originalFavouriteCount);
checkOverall('Class and Prize recompute exact returns',auditMoney(classPrizeRows));
$('reset').click();check('Success Reset restores classes and prize',selectedSuccessClasses().size===successClassValues.length&&successBounds('success-prize').join(',')==='0,'+successPrizeMax);
check('Success uses full held-out period',$('success-period').textContent.includes(DATA.success.meta.test_start)&&$('success-period').textContent.includes(DATA.success.meta.test_end)&&DATA.success.meta.top_index_runners===DATA.success.meta.test_races);
const panels=[...document.querySelector('.success-split').children].map(node=>node.getBoundingClientRect());
check('Success Win and Place halves are side by side',panels[1].left>=panels[0].right-1&&Math.abs(panels[0].top-panels[1].top)<1);
check('Success uses integer bands for all recorded prices',$('success-table').querySelectorAll('tbody [data-band]').length===DATA.success.rows.length&&DATA.success.meta.price_count>=DATA.success.rows.length&&DATA.success.rows.some(row=>row.odds_band===0)&&DATA.success.rows.some(row=>row.odds_band===1));
check('Success place half only includes 5/1 and above',[...$('success-place-table').querySelectorAll('tbody [data-band]')].every(row=>Number(row.dataset.band)>=5)&&$('success-place-table').querySelectorAll('tbody [data-band]').length===DATA.success.rows.filter(row=>row.odds_band>=5).length);
check('Success states corrected 50p each-way stake',$('view-success').textContent.includes('50p win + 50p place (£1 total)'));
const successSix=DATA.success.rows.find(row=>row.odds_band===6),sixWin=$('success-table').querySelector('[data-band="6"]'),sixPlace=$('success-place-table').querySelector('[data-band="6"]');
check('Success 6/1 observed and implied percentages',sixWin.querySelector('[data-success="observed"]').textContent===successSix.win_pct.toFixed(2)+'%'&&sixWin.querySelector('[data-success="expected"]').textContent===successSix.expected_win_pct.toFixed(2)+'%');
check('Success 6/1 uses 50p on each leg',Math.abs(money(sixWin.querySelector('[data-success="win-stake"]').textContent)-.5*successSix.settled_bets)<.011&&Math.abs(money(sixPlace.querySelector('[data-success="place-return"]').textContent)-successSix.place_return)<.011&&Math.abs(money(sixPlace.querySelector('[data-success="ew-return"]').textContent)-successSix.ew_return)<.011);
checkOverall('Success overall profit uses total stakes and returns',DATA.success.rows);


check('Success Yes slider starts enabled over the full range',!$('success-yes-min').disabled&&!$('success-yes-max').disabled&&Number($('success-yes-min').value)===0&&Number($('success-yes-max').value)===successYesLimit&&!successYesRangeActive());
moveOdds('success-yes-min',8);moveOdds('success-yes-max',10);
const yesTop=auditTop.filter(row=>row.Factors_in_favour>=8&&row.Factors_in_favour<=10);
check('Success Yes filter includes both endpoints',successMatchingSelections().length===yesTop.length&&successMatchingSelections().every(row=>row.Factors_in_favour>=8&&row.Factors_in_favour<=10)&&yesTop.some(row=>row.Factors_in_favour===8)&&yesTop.some(row=>row.Factors_in_favour===10));
checkOverall('Success Yes slider recomputes stakes and profit',auditMoney(yesTop));
$('success-rank-mode').value='within_places';$('success-rank-mode').dispatchEvent(new Event('change'));
const yesWithin=auditCandidates.filter(row=>Number.isFinite(row.Places)&&row.Rank<=row.Places&&row.Factors_in_favour>=8&&row.Factors_in_favour<=10);
check('Success Yes works with rank within places',successMatchingSelections().length===yesWithin.length&&yesWithin.some(row=>row.Rank>1));
checkOverall('Success within-places Yes profit is weighted correctly',auditMoney(yesWithin));
setSuccessNumber('success-index-min',60);setSuccessNumber('success-chance-min',25);
moveOdds('success-odds-min',successOddsValues.indexOf(5));moveOdds('success-odds-max',successOddsValues.indexOf(14));
const combinedYes=yesWithin.filter(row=>row.Index>=60&&row.place_chance_pct>=25&&row.odds_fractional>=5&&row.odds_fractional<=14);
check('Success Yes combines with Index chance and odds',successMatchingSelections().length===combinedYes.length&&combinedYes.length>0);
checkOverall('Success combined Yes filters retain exact returns',auditMoney(combinedYes));
document.querySelector('[data-view="card"]').click();check('Success Yes does not affect Card',count()===active);
document.querySelector('[data-view="success"]').click();check('Success Yes persists across tabs',Number($('success-yes-min').value)===8&&Number($('success-yes-max').value)===10);
$('reset').click();check('Success Reset restores all Yes values',Number($('success-yes-min').value)===0&&Number($('success-yes-max').value)===successYesLimit&&successMatchingSelections().length===auditTop.length);
moveOdds('success-yes-min',9);moveOdds('success-yes-max',9);const exactYes=auditTop.filter(row=>row.Factors_in_favour===9);
check('Success supports exact Yes counts',successMatchingSelections().length===exactYes.length);checkOverall('Exact Yes uses original individual stakes',auditMoney(exactYes));
moveOdds('success-yes-min',successYesLimit);check('Success Yes handles cannot cross',Number($('success-yes-min').value)===9);
$('reset').click();
check('Success explains pre-test evidence gate',!DATA.success.meta.yes_evidence_uses_test&&$('view-success').textContent.includes('earlier development year'));
check('Model shows complete test year',$('model-content').textContent.includes(DATA.report.test_end));
check('About uses frozen development thresholds',$('view-about').textContent.includes('Development matches / total')&&$('view-about').textContent.includes('Test profit %')&&DATA.success.meta.shortlist_rules.every(row=>row.development_end<DATA.report.test_start));
check('Success rank filter defaults to top only',$('success-rank-mode').value==='top'&&successMatchingSelections().length===DATA.success.meta.top_index_runners);
$('success-rank-mode').value='within_places';$('success-rank-mode').dispatchEvent(new Event('change'));
const withinAudit=auditCandidates.filter(row=>Number.isFinite(row.Places)&&row.Rank>=1&&row.Rank<=row.Places);
check('Success rank within places includes every original qualifying rank',successMatchingSelections().length===withinAudit.length&&withinAudit.length===DATA.success.meta.within_places_runners&&successMatchingSelections().some(row=>row.Rank>1)&&successMatchingSelections().every(row=>row.Rank<=row.Places));
checkOverall('Within places stakes and returns count each qualifying horse',auditMoney(withinAudit));
check('Within places keeps distinct race counts',$('success-period').textContent.includes(new Set(withinAudit.map(row=>row.race_index)).size.toLocaleString()+' selected test races')&&money(overall('selections').textContent)===withinAudit.length);
check('Unpriced selections remain counted but have no stake',withinAudit.filter(row=>!Number.isFinite(row.odds_fractional)||row.odds_fractional<0).every(row=>row.win_stake+row.place_stake===0));
check('Within places selects matching audit downloads',$('success-csv-link').getAttribute('href').startsWith('data:text/csv')&&$('success-audit-link').getAttribute('href')==='tables/test_rank_within_places.csv.gz'&&$('success-type-link').getAttribute('href')==='tables/success_within_places_by_race_type.csv');
setSuccessNumber('success-index-min',50);setSuccessNumber('success-index-max',85);setSuccessNumber('success-chance-min',25);setSuccessNumber('success-chance-max',50);
$('success-race-type').value='Chase';$('success-handicap').value='Handicap';$('success-race-type').dispatchEvent(new Event('change'));
const withinFiltered=withinAudit.filter(row=>{const group=DATA.success.groups[row.group_index];return row.Index>=50&&row.Index<=85&&row.place_chance_pct>=25&&row.place_chance_pct<=50&&group.race_type==='Chase'&&group.handicap_type==='Handicap'});
check('Within places combines with original-rank cutoff filters',successMatchingSelections().length===withinFiltered.length);
checkOverall('Within places combined filters recompute profit',auditMoney(withinFiltered));
document.querySelector('[data-view="card"]').click();check('Success within-places choice does not affect Card ranks',count()===active&&!$('within-places').checked);
document.querySelector('[data-view="success"]').click();check('Success rank mode persists across tabs',$('success-rank-mode').value==='within_places'&&Number($('success-index-min').value)===50);
$('reset').click();check('Success Reset restores top-only mode',$('success-rank-mode').value==='top'&&successMatchingSelections().length===DATA.success.meta.top_index_runners&&$('success-audit-link').getAttribute('href')==='tables/test_top_index.csv.gz');
checkOverall('Top-only returns remain unchanged after switching modes',DATA.success.rows);
check('Index and Yes rank dropdowns show requested options',[...$('success-rank-mode').options].some(o=>o.textContent==='Top Rank')&&[...$('success-yes-rank-mode').options].some(o=>o.textContent==='Place Rank'));
$('success-rank-mode').value='all';$('success-yes-rank-mode').value='top';$('success-yes-rank-mode').dispatchEvent(new Event('change'));
const yesTopAudit=auditCandidates.filter(row=>row.yes_top_pick===1);
check('Yes Top Rank uses one complete-race winner',successMatchingSelections().length===yesTopAudit.length&&yesTopAudit.length===DATA.success.meta.yes_top_runners&&$('success-index-heading').textContent==='Yes Pick');
checkOverall('Yes Top Rank settles original bets',auditMoney(yesTopAudit));
$('success-yes-rank-mode').value='within_places';$('success-yes-rank-mode').dispatchEvent(new Event('change'));
const yesPlaceAudit=auditCandidates.filter(row=>row.yes_within_places===1);
check('Yes Place Rank includes qualifying runners',successMatchingSelections().length===yesPlaceAudit.length&&yesPlaceAudit.length===DATA.success.meta.yes_within_places_runners);
$('success-rank-mode').value='top';$('success-rank-mode').dispatchEvent(new Event('change'));
check('Index and Yes ranks combine',successMatchingSelections().length===yesPlaceAudit.filter(row=>row.top_pick===1).length&&$('success-index-heading').textContent==='Index + Yes Pick');
$('reset').click();check('Reset restores Yes Any rank',$('success-yes-rank-mode').value==='all');

check('Success source data keeps one pound per settled race',Math.abs(DATA.success.meta.totals.strategy_stake-DATA.success.meta.totals.settled_bets)<1e-8&&DATA.success.rows.every(row=>Math.abs(row.ew_stake-row.ew_bets)<1e-8));
check('Success provides audit and race-type downloads',!!($('view-success').querySelector('[href="tables/test_top_index.csv.gz"]')&&$('view-success').querySelector('[href="tables/success_by_race_type.csv"]')));
$('success-race-type').value='Chase';$('success-race-type').dispatchEvent(new Event('change'));
const chaseRows=DATA.success.groups.filter(group=>group.race_type==='Chase').flatMap(group=>group.rows);checkOverall('Success Chase filter recomputes profit',chaseRows);
$('success-handicap').value='Handicap';$('success-handicap').dispatchEvent(new Event('change'));
const chaseHandicap=DATA.success.groups.filter(group=>group.race_type==='Chase'&&group.handicap_type==='Handicap').flatMap(group=>group.rows);checkOverall('Success combined race and handicap filters',chaseHandicap);
check('Success supports every recorded race type',[...new Set(DATA.success.groups.map(group=>group.race_type))].every(value=>[...$('success-race-type').options].some(option=>option.value===value)));
const missingPair=[...$('success-race-type').options].filter(o=>o.value).flatMap(a=>[...$('success-handicap').options].filter(o=>o.value).map(b=>[a.value,b.value])).find(([a,b])=>!DATA.success.groups.some(group=>group.race_type===a&&group.handicap_type===b));
if(missingPair){$('success-race-type').value=missingPair[0];$('success-handicap').value=missingPair[1];$('success-race-type').dispatchEvent(new Event('change'));check('Success empty filter has unavailable ROI',$('success-table').tBodies[0].textContent.includes('No selections match')&&overall('profit-pct').textContent==='—'&&money(overall('stake').textContent)===0)}
$('reset').click();check('Reset restores all Success race filters',$('success-race-type').value===''&&$('success-handicap').value===''&&$('success-table').querySelectorAll('tbody [data-band]').length===DATA.success.rows.length);

check('Success tables and numeric controls use Figtree',[...$('view-success').querySelectorAll('*'),...$('success-filters').querySelectorAll('*')].every(figtree));
check('Success Index and place-chance ranges default to full coverage',successBounds('success-index').join(',')==='0,100'&&successBounds('success-chance').join(',')==='0,100');
setSuccessNumber('success-index-min',70);setSuccessNumber('success-index-max',85);
let cutoffRows=auditTop.filter(row=>row.Index>=70&&row.Index<=85);
check('Success filters the preselected top horses by Index',successMatchingSelections().length===cutoffRows.length&&successMatchingSelections().every(row=>row.Index>=70&&row.Index<=85));
checkOverall('Success Index range recomputes weighted profit',auditMoney(cutoffRows));
setSuccessNumber('success-chance-min',30);setSuccessNumber('success-chance-max',40);
cutoffRows=cutoffRows.filter(row=>row.place_chance_pct>=30&&row.place_chance_pct<=40);
check('Success combines Index and place chance',successMatchingSelections().length===cutoffRows.length&&cutoffRows.length>0);
checkOverall('Success combined ranges recompute returns',auditMoney(cutoffRows));
$('success-race-type').value='Flat';$('success-handicap').value='Handicap';$('success-race-type').dispatchEvent(new Event('change'));
let fullyFiltered=cutoffRows.filter(row=>{const group=DATA.success.groups[row.group_index];return group.race_type==='Flat'&&group.handicap_type==='Handicap'});
checkOverall('Success combines ranges and race type filters',auditMoney(fullyFiltered));
$('reset').click();
const endpoint=auditTop.find(row=>row.place_chance_pct===37.5&&row.Index>50);
setSuccessNumber('success-index-min',endpoint.Index);setSuccessNumber('success-index-max',endpoint.Index);setSuccessNumber('success-chance-min',37.5);setSuccessNumber('success-chance-max',37.5);
const exactRows=auditTop.filter(row=>row.Index===endpoint.Index&&row.place_chance_pct===37.5);
check('Success range endpoints are inclusive',successMatchingSelections().length===exactRows.length&&exactRows.length>0);
checkOverall('Success exact boundaries retain original stakes',auditMoney(exactRows));
$('reset').click();setSuccessNumber('success-index-min',80);setSuccessNumber('success-index-max',70);
check('Success Index range cannot cross',Number($('success-index-max').value)===80);
setSuccessNumber('success-index-max',101);setSuccessNumber('success-index-min',-5);
check('Success Index bounds stay within 0 to 100',successBounds('success-index').join(',')==='0,100');
$('reset').click();setSuccessNumber('success-index-min',70);setSuccessNumber('success-chance-min',35);
document.querySelector('[data-view="card"]').click();
check('Success-only cutoffs leave the Card unchanged',count()===active&&$('success-filters').hidden);
document.querySelector('[data-view="success"]').click();check('Success cutoffs persist across tabs',Number($('success-index-min').value)===70&&Number($('success-chance-min').value)===35);
$('reset').click();check('Reset clears both Success ranges',successBounds('success-index').join(',')==='0,100'&&successBounds('success-chance').join(',')==='0,100');
const missingChance={...successObservations[0],place_chance_pct:null};successObservations.push(missingChance);
check('Full place-chance range retains unavailable values',successMatchingSelections().includes(missingChance));
setSuccessNumber('success-chance-min',1);check('Narrowed place-chance range excludes unavailable values',!successMatchingSelections().includes(missingChance));successObservations.pop();$('reset').click();
moveOdds('success-odds-max',successOddsValues.indexOf(14));moveOdds('success-odds-min',successOddsValues.indexOf(5));
const rangeRows=auditTop.filter(row=>row.odds_fractional>=5&&row.odds_fractional<=14);
check('Success independent odds filter updates both halves',$('success-table').querySelectorAll('tbody [data-band]').length===new Set(rangeRows.map(row=>Math.floor(row.odds_fractional))).size&&$('success-place-table').querySelectorAll('tbody [data-band]').length===new Set(rangeRows.map(row=>Math.floor(row.odds_fractional))).size);
checkOverall('Success independent odds range recomputes weighted profit',auditMoney(rangeRows));
document.querySelector('[data-view="card"]').click();check('Success odds do not filter Card',count()===active&&$('success-filters').hidden&&!$('filters').classList.contains('success-mode')&&Number($('odds-min').value)===0&&Number($('odds-max').value)===oddsMaximum);
document.querySelector('[data-view="success"]').click();$('reset').click();moveOdds('success-odds-max',successOddsValues.indexOf(4));
check('Success below 5/1 has no each-way bets',$('success-place-table').tBodies[0].textContent.includes('No selections at 5/1')&&successTotals(successVisibleRows()).ew_bets===0);
$('reset').click();const third=successOddsValues.indexOf(.33333333);moveOdds('success-odds-max',third);moveOdds('success-odds-min',third);check('Success odds boundary tolerates equivalent fractional precision',successMatchingSelections().length===auditTop.filter(row=>Math.abs(row.odds_fractional-1/3)<1e-8).length&&$('success-table').querySelectorAll('tbody [data-band]').length===1);
$('reset').click();

$('reset').click();document.querySelector('[data-view="card"]').click();
moveOdds('odds-max',oddsValues.indexOf(12));moveOdds('odds-min',oddsValues.indexOf(7));
const cardRangeCount=count();check('Card range has narrowed its own runners',cardRangeCount<active&&filtered().every(row=>row.odds_fractional>=7&&row.odds_fractional<=12));
document.querySelector('[data-view="success"]').click();
check('Card odds do not narrow Success',!successOddsRangeActive()&&successMatchingSelections().length===auditTop.length&&getComputedStyle($('runner-odds-filter')).display==='none');
moveOdds('success-odds-max',successOddsValues.indexOf(14));moveOdds('success-odds-min',successOddsValues.indexOf(5));
checkOverall('Success independent range returns',auditMoney(auditTop.filter(row=>row.odds_fractional>=5&&row.odds_fractional<=14)));
document.querySelector('[data-view="card"]').click();check('Changing Success preserves Card odds',count()===cardRangeCount&&Number($('odds-min').value)===7&&Number($('odds-max').value)===12);
document.querySelector('[data-view="success"]').click();$('reset').click();
check('Success Reset leaves Card range intact',!successOddsRangeActive()&&Number($('odds-min').value)===7&&Number($('odds-max').value)===12);
moveOdds('success-odds-max',successOddsValues.indexOf(14));moveOdds('success-odds-min',successOddsValues.indexOf(5));
document.querySelector('[data-view="card"]').click();$('reset').click();
check('Card Reset leaves Success range intact',count()===active&&successOddsRangeActive()&&Number($('success-odds-min').value)===successOddsValues.indexOf(5)&&Number($('success-odds-max').value)===successOddsValues.indexOf(14));
document.querySelector('[data-view="success"]').click();$('reset').click();
document.querySelector('[data-view="card"]').click();$('reset').click();
check('reserve toggle',count()===R.length);



const meta=DATA.success.meta.candidates;
const countCandidates=()=>[...$('view-candidates').querySelectorAll('[id^=candidate-table-] tbody [data-horse]')].length;
check('Relative Card follows Card',[...document.querySelectorAll('.sidebar [data-view]')].slice(0,2).map(node=>node.dataset.view).join(',')==='card,relative');
check('Test cannot change candidate eligibility',meta.thresholds_use_test===false&&meta.qualification_uses_test===false);
$('reset').click();document.querySelector('.sidebar [data-view="candidates"]').click();
check('Win and each-way sections are present',Boolean($('candidate-table-win')&&$('candidate-table-each_way')));
check('Candidate count matches data',countCandidates()===meta.count);
check('Unsupported standouts appear in a separate review table',$('standout-table').querySelectorAll('tbody .review-horse').length===meta.standouts_to_review.length);
check('Review names appear on card without red candidate styling',meta.standouts_to_review.every(w=>R.some(r=>r.race_key===w.race_key&&r.Horse===w.Horse&&candidateClass(r)==='review-horse')));
check('Candidates show historical bet counts and returns', $('candidate-table-each_way').tHead.textContent.includes('Test bets')&&$('candidate-table-win').tHead.textContent.includes('Test profit %'));
const originalSort=sortKey,originalDirection=sortDir;
$('candidate-table-win').querySelector('[data-sort="odds_fractional"]').click();
check('Candidate sorting remains separate from Card',sortKey===originalSort&&sortDir===originalDirection);
$('search').value='ZZZ_NO_BET_CANDIDATE';$('search').dispatchEvent(new Event('input'));
check('Search filters both candidate sections',countCandidates()===0);
$('reset').click();check('Reset restores both sections',countCandidates()===meta.count&&candidateSortKey==='Candidate_rank');
check('No explanations on Card',!$('view-card').querySelector('.footnote')&&!$('candidate-legend'));
check('The detail table shows the threshold next to the factor contribution',$('detail-table').tHead.textContent.includes('Yes threshold'));
check('About shows the side-by-side Yes comparison',$('view-about').textContent.includes('Same betting screens, two Yes definitions'));
check('About explains the withheld year and both strategies',$('view-about').textContent.includes('reserved for testing')&&$('view-about').textContent.includes('50p win plus 50p place'));
for(const row of R.filter(r=>r.Is_candidate).slice(0,3)){
 const button=[...$('view-candidates').querySelectorAll('[data-horse]')].find(x=>x.dataset.horse===row.Horse&&x.dataset.race===String(row.RaceID));
 check('Candidate name red '+row.Horse,getComputedStyle(button).color==='rgb(161, 36, 50)');
}

$('reset').click();document.querySelector('[data-view="card"]').click();
check('Reserve toggle removed',$('reserves')===null);
const leaderBox=$('leaders').closest('label').getBoundingClientRect(),placeBox=$('within-places').closest('label').getBoundingClientRect();
check('Rank filters stacked vertically',placeBox.top>=leaderBox.bottom&&Math.abs(placeBox.left-leaderBox.left)<1);
check('Default hierarchy is time then odds',$('sort-group-races').checked&&$('sort-race').value==='Time'&&$('sort-race-dir').value==='1'&&sortKey==='odds_fractional'&&sortDir===1&&$('sort-then')===null);
const baseRow=R[0];
const fakeRows=[
 {...baseRow,race_key:'qa-late',Course:'B',Time:1400,Horse:'late-cheap',odds_fractional:1,Index:60},
 {...baseRow,race_key:'qa-early',Course:'A',Time:1100,Horse:'early-expensive',odds_fractional:3,Index:90},
 {...baseRow,race_key:'qa-early',Course:'A',Time:1100,Horse:'early-low',odds_fractional:2,Index:60},
 {...baseRow,race_key:'qa-early',Course:'A',Time:1100,Horse:'early-high',odds_fractional:2,Index:80},
 {...baseRow,race_key:'qa-late',Course:'B',Time:1400,Horse:'late-missing',odds_fractional:null,Index:90}];
check('Hierarchy keeps race blocks and uses horse name for equal odds',fakeRows.slice().sort(compareTableRows).map(row=>row.Horse).join(',')==='early-high,early-low,early-expensive,late-cheap,late-missing');
$('sort-race').value='Course';$('sort-race-dir').value='-1';$('sort-race').dispatchEvent(new Event('change'));
check('Race hierarchy direction is configurable',fakeRows.slice().sort(compareTableRows)[0].race_key==='qa-late');
$('sort-group-races').checked=false;$('sort-group-races').dispatchEvent(new Event('change'));
check('Whole-card sort available',fakeRows.slice().sort(compareTableRows)[0].Horse==='late-cheap');
$('reset').click();
const orderedRows=filtered(),seenRaceKeys=new Set();let previousRace=null;
for(const row of orderedRows){if(row.race_key!==previousRace){check('Race block remains contiguous '+row.race_key,!seenRaceKeys.has(row.race_key));seenRaceKeys.add(row.race_key);previousRace=row.race_key}}
const starts=orderedRows.filter((row,i)=>i===0||row.race_key!==orderedRows[i-1].race_key);
check('Card defaults to chronological races',starts.every((row,i)=>i===0||Number(row.Time)>=Number(starts[i-1].Time)));
check('Odds ascend within each race',orderedRows.every((row,i)=>i===0||row.race_key!==orderedRows[i-1].race_key||row.odds_fractional==null||orderedRows[i-1].odds_fractional!=null&&row.odds_fractional>=orderedRows[i-1].odds_fractional));
$('card-table').querySelector('[data-sort="Index"]').click();
check('Index heading changes runner level without dropping grouping',$('sort-group-races').checked&&$('sort-race').value==='Time'&&$('sort-runner').value==='Index');
$('card-table').querySelector('[data-sort="Course"]').click();
check('Course heading changes race level',$('sort-race').value==='Course'&&$('sort-runner').value==='Index');
$('reset').click();
check('Reset restores chronological odds hierarchy',$('sort-race').value==='Time'&&sortKey==='odds_fractional'&&sortDir===1&&$('sort-group-races').checked);
const knots=DATA.display.index_values;
check('Historical Index reference has full percentile knots',knots.length===99&&DATA.display.reference_runners===DATA.report.test.runners);
check('Index endpoint and median bars',indexBarWidth(knots[0])===0&&Math.abs(indexBarWidth(knots[49])-50)<1e-6&&indexBarWidth(knots[98])===100&&indexBarWidth(-1)===0&&indexBarWidth(101)===100);
const midKnot=(knots[23]+knots[24])/2;
check('Index bar is linear between percentile knots',Math.abs(historicalIndexPercentile(midKnot)-24.5)<1e-6);
const scoreHolder=document.createElement('div');scoreHolder.innerHTML=scoreMarkup({Factors_in_favour:0},'Factors_in_favour');
check('Zero Yes has no blue bar',scoreHolder.querySelector('.score-fill').hidden&&parseFloat(scoreHolder.querySelector('.score-fill').style.width)===0);
scoreHolder.innerHTML=scoreMarkup({Factors_in_favour:DATA.display.yes_max},'Factors_in_favour');
check('All Yes families give full bar',parseFloat(scoreHolder.querySelector('.score-fill').style.width)===100&&DATA.display.yes_max===factorNames.length);
scoreHolder.innerHTML=scoreMarkup({Factors_in_favour:DATA.display.yes_max/2},'Factors_in_favour');
check('Half Yes families give half bar',parseFloat(scoreHolder.querySelector('.score-fill').style.width)===50);
check('Card and Factors show blue score bars',$('card-table').querySelectorAll('[data-score="Index"]').length===R.length&&$('factor-table').querySelectorAll('[data-score="Factors_in_favour"]').length===R.length);
check('Index cell uses bar rather than solid blue background',getComputedStyle($('card-table').querySelector('.index')).backgroundColor!=='rgb(14, 134, 200)'&&getComputedStyle($('card-table').querySelector('.score-fill:not([hidden])')).backgroundColor==='rgb(82, 169, 219)');
const reserveDemo=R.find(row=>!row.reserve&&Number.isFinite(row.odds_fractional)&&row.odds_fractional>0),reserveBackup={...reserveDemo};
reserveDemo.reserve=true;reserveDemo.Rank=null;reserveDemo.Is_candidate=false;render();
const reserveButton=table=>[...$(table).querySelectorAll('[data-horse]')].find(button=>button.dataset.horse===reserveDemo.Horse&&button.dataset.race===String(reserveDemo.RaceID));
check('Reserve names grey on Card',getComputedStyle(reserveButton('card-table')).color==='rgb(112, 112, 112)');
$('leaders').checked=true;$('leaders').dispatchEvent(new Event('change'));
check('Reserves remain visible alongside top-ranked horses',reserveButton('card-table')!==undefined&&filtered().includes(reserveDemo));
$('within-places').checked=true;$('within-places').dispatchEvent(new Event('change'));
check('Reserves remain visible alongside place-ranked horses',reserveButton('card-table')!==undefined&&reserveDemo.Rank===null);
document.querySelector('[data-view="factors"]').click();check('Reserve names grey on Factors',getComputedStyle(reserveButton('factor-table')).color==='rgb(112, 112, 112)');
reserveButton('factor-table').click();check('Reserve name grey in details',getComputedStyle($('detail-title').querySelector('span')).color==='rgb(112, 112, 112)');$('close-detail').click();
for(const tab of ['scatter','yes-scatter']){document.querySelector('[data-view="scatter"]').click();const point=$(tab+'-plot').querySelector('[data-point="'+runnerIds.get(reserveDemo)+'"]');point.dispatchEvent(new PointerEvent('pointermove',{bubbles:true,clientX:160,clientY:160}));check('Reserve grey hover '+tab,getComputedStyle($('scatter-tooltip').querySelector('[data-tooltip-field="horse"]')).color==='rgb(112, 112, 112)')}
Object.assign(reserveDemo,reserveBackup);document.querySelector('[data-view="card"]').click();$('reset').click();
check('About documents reserves and percentile bars',$('view-about').textContent.includes('mid-grey')&&$('view-about').textContent.includes('half-full at the median'));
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
        run=subprocess.run([chrome,'--headless','--no-sandbox','--disable-gpu','--disable-dev-shm-usage','--disable-background-networking','--window-size=1500,1100','--virtual-time-budget=2000',f'--user-data-dir={tmp}/profile','--dump-dom',path.as_uri()],capture_output=True,text=True,timeout=60)
        match=re.search(r'<pre id="qa-results">(.*?)</pre>',run.stdout,re.S)
        if not match:raise SystemExit('Browser did not complete checks: '+run.stderr[-1500:])
        checks=json.loads(html.unescape(match.group(1)))
        print(json.dumps(checks,indent=2))
        if not all(c['ok'] for c in checks):raise SystemExit(1)


if __name__=='__main__':main()
