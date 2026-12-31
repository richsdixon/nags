// Font sizes and marker size can be adjusted here without changing the model.
const PLOT_STYLE = {titleFont:18,legendFont:14,xTitleFont:18,yTitleFont:18,xTickFont:14,yTickFont:14,pointRadius:3,yesPointRadius:6};
// Smooth linear-to-log transition around fractional odds of 5.
const ODDS_SCALE_OFFSET = 5;
const oddsTransform = value => Math.log1p(value / ODDS_SCALE_OFFSET);
const oddsInverse = value => ODDS_SCALE_OFFSET * Math.expm1(value);
const ODDS_TICKS = [1,2,5,8,10,12,14,16,20,25,50];
const runnerIds = new Map(R.map((r,i)=>[r,i]));
const svgNumber = value => Number(Number(value).toPrecision(4)).toString();

function scatterLabel(r){
    return r.Horse+' · '+timeText(r.Time)+' · '+r.Course+' · Jockey: '+r.Jockey+' · Trainer: '+r.Trainer+
        ' · Odds: '+(Number.isFinite(r.odds_fractional)?svgNumber(r.odds_fractional):'Unavailable')+' · Index: '+r.Index.toFixed(2)+' · Yes: '+r.Factors_in_favour+' · Rank/runners/places: '+(r.Rank??'—')+'/'+r.field_size+'/'+r.Places+(candidateLabel(r)?' · '+candidateLabel(r):'');
}

function oddsBand(odds){
    if(!Number.isFinite(odds)||odds<0)return {name:'unknown',color:'#788898'};
    if(odds<5)return {name:'blue',color:'#0e86c8'};
    if(odds<=14)return {name:'orange',color:'#ff9914'};
    return {name:'red',color:'#d73027'};
}

const yesOddsBands=new Set(['blue','orange','red','unknown']);
function syncYesOddsLegend(){
    document.querySelectorAll('[data-yes-band]').forEach(button=>button.setAttribute('aria-pressed',yesOddsBands.has(button.dataset.yesBand)?'true':'false'));
}
function resetYesOddsBands(){
    yesOddsBands.clear();['blue','orange','red','unknown'].forEach(band=>yesOddsBands.add(band));syncYesOddsLegend();
}
$('yes-scatter-legend').addEventListener('click',event=>{
    const button=event.target.closest('[data-yes-band]');if(!button)return;
    const band=button.dataset.yesBand;
    if(yesOddsBands.has(band))yesOddsBands.delete(band);else yesOddsBands.add(band);
    renderScatter(filtered(),'yes');
});

function renderScatter(runners,mode='odds'){
    const yesMode=mode==='yes',prefix=yesMode?'yes-scatter':'scatter',id=part=>prefix+'-'+part;
    const svg=$(id('plot')), host=$(id('wrap'));
    const xValue=r=>yesMode?r.Factors_in_favour:r.odds_fractional;
    $(id('title')).style.fontSize=PLOT_STYLE.titleFont+'px';
    $(id('legend')).style.fontSize=PLOT_STYLE.legendFont+'px';
    const eligible=runners.filter(r=>Number.isFinite(xValue(r))&&(yesMode?xValue(r)>=0:xValue(r)>0)&&Number.isFinite(r.Index));
    const points=yesMode?eligible.filter(r=>yesOddsBands.has(oddsBand(r.odds_fractional).name)):eligible;
    if(yesMode)syncYesOddsLegend();
    $('scatter-tooltip').hidden=true;
    const messages=[];
    if(eligible.length<runners.length)messages.push((runners.length-eligible.length)+(yesMode?' without a Yes count or an available index':' without positive odds or an available index'));
    if(points.length<eligible.length)messages.push((eligible.length-points.length)+' hidden by odds bands');
    $(id('status')).textContent=points.length+' plotted'+(messages.length?' · '+messages.join(' · '):'');
    if(!points.length){scatterViewport(prefix,null,'empty');$(id('range')).textContent='';const message=yesMode&&eligible.length?'No runners in the selected odds bands. Switch a band on above.':'No plottable runners match these filters.';svg.innerHTML='<text x="50%" y="50%" text-anchor="middle" fill="#536577">'+message+'</text>';return;}
    const W=Math.max(300,host.clientWidth),H=Math.max(360,Math.min(600,window.innerHeight*.62));
    const left=62,right=20,top=24,bottom=58,pw=W-left-right,ph=H-top-bottom;
    const minX=Math.min(...points.map(xValue)),maxX=Math.max(...points.map(xValue));
    const scaledMin=yesMode?0:oddsTransform(minX),scaledMax=yesMode?0:oddsTransform(maxX),pad=Math.max((scaledMax-scaledMin)*.03,.012);
    const baseLoX=yesMode?Math.max(0,minX-.5):Math.max(0,scaledMin-pad),baseHiX=yesMode?maxX+.5:scaledMax+pad;
    const minY=Math.min(...points.map(r=>r.Index)),maxY=Math.max(...points.map(r=>r.Index));
    const yPad=Math.max((maxY-minY)*.03,.05),baseLoY=Math.max(0,minY-yPad),baseHiY=maxY+yPad;
    const signature=points.map(r=>runnerIds.get(r)).sort((a,b)=>a-b).join(',');
    const viewport=scatterViewport(prefix,{x0:baseLoX,x1:baseHiX,y0:baseLoY,y1:baseHiY},signature);
    const {x0:loX,x1:hiX,y0:loY,y1:hiY}=viewport;
    const visiblePoints=points.filter(r=>{const value=yesMode?xValue(r):oddsTransform(xValue(r));return value>=loX&&value<=hiX&&r.Index>=loY&&r.Index<=hiY;});
    const zoomed=!!scatterZoom[prefix].window;
    scatterZoom[prefix].geometry={W,H,left,right,top,bottom,pw,ph,loX,hiX,loY,hiY};
    const x=v=>left+((yesMode?v:oddsTransform(v))-loX)/(hiX-loX)*pw,y=v=>top+(hiY-v)/(hiY-loY)*ph;
    svg.setAttribute('viewBox','0 0 '+W+' '+H);svg.setAttribute('height',H);
    svg.dataset.xMin=yesMode?loX:oddsInverse(loX);svg.dataset.xMax=yesMode?hiX:oddsInverse(hiX);svg.dataset.xScale=yesMode?'linear':'hybrid';svg.dataset.oddsOffset=ODDS_SCALE_OFFSET;svg.dataset.xMetric=yesMode?'yes':'odds';svg.dataset.yMin=loY;svg.dataset.yMax=hiY;svg.dataset.yMetric='index';svg.dataset.yScale='linear';svg.dataset.zoomed=zoomed?'true':'false';
    const base=Math.pow(10,Math.floor(Math.log10((hiY-loY)/6)));
    const step=[1,2,5,10].map(v=>v*base).find(v=>v>=(hiY-loY)/6);
    let ticks=yesMode?Array.from({length:Math.floor(hiX)-Math.ceil(loX)+1},(_,i)=>Math.ceil(loX)+i):ODDS_TICKS.filter(v=>oddsTransform(v)>=loX&&oddsTransform(v)<=hiX);
    // A very narrow filtered range can contain fewer than two prescribed ticks.
    if(ticks.length<2&&!yesMode)ticks=[...new Set([...ticks,oddsInverse(loX),oddsInverse(hiX)])].sort((a,b)=>a-b);
    let markup='<desc>'+(yesMode?'Yes count on a linear horizontal axis. Marker colour shows the odds band.':'Odds on a hybrid horizontal axis, linear-like at low odds and logarithmic-like at high odds.')+' Index on the linear vertical axis. Filled circles are top-ranked horses within their race.</desc>';
    for(const tick of ticks){const cx=x(tick);markup+='<line x1="'+cx+'" x2="'+cx+'" y1="'+top+'" y2="'+(H-bottom)+'" stroke="#dce6ed"/><text class="x-tick" x="'+cx+'" y="'+(H-bottom+23)+'" text-anchor="middle" font-size="'+PLOT_STYLE.xTickFont+'">'+axisNumber(tick)+'</text>';}
    for(let tick=Math.ceil(loY/step)*step;tick<=hiY+step*1e-6;tick+=step){const cy=y(tick);markup+='<line x1="'+left+'" x2="'+(W-right)+'" y1="'+cy+'" y2="'+cy+'" stroke="#edf2f6"/><text x="'+(left-10)+'" y="'+(cy+4)+'" text-anchor="end" font-size="'+PLOT_STYLE.yTickFont+'">'+axisNumber(tick)+'</text>';}
    markup+='<path d="M '+left+' '+top+' V '+(H-bottom)+' H '+(W-right)+'" fill="none" stroke="#75899b"/>';
    markup+='<text x="'+(left+pw/2)+'" y="'+(H-12)+'" text-anchor="middle" font-size="'+PLOT_STYLE.xTitleFont+'">'+(yesMode?'Yes count':'Odds (fractional, hybrid scale)')+'</text>';
    markup+='<text transform="translate(18 '+(top+ph/2)+') rotate(-90)" text-anchor="middle" font-size="'+PLOT_STYLE.yTitleFont+'">Index</text>';
    const pointRadius=yesMode?PLOT_STYLE.yesPointRadius:PLOT_STYLE.pointRadius;
    markup+='<defs><clipPath id="'+prefix+'-clip"><rect x="'+left+'" y="'+top+'" width="'+pw+'" height="'+ph+'"/></clipPath></defs><g clip-path="url(#'+prefix+'-clip)">';
    // Paint race leaders last so their filled markers remain visible in clusters.
    for(const r of visiblePoints.slice().sort((a,b)=>Number(a.Rank===1)-Number(b.Rank===1))){
        const cx=x(xValue(r)),cy=y(r.Index),leader=r.Rank===1,band=yesMode?oddsBand(r.odds_fractional):{name:'blue',color:'#0e86c8'};
        markup+='<g class="scatter-point" data-point="'+runnerIds.get(r)+'" tabindex="0" role="img" aria-label="'+esc(scatterLabel(r))+'"><circle cx="'+cx+'" cy="'+cy+'" r="'+Math.max(8,pointRadius+3)+'" fill="transparent"/><circle class="runner-dot" data-leader="'+leader+'" data-odds-band="'+band.name+'" cx="'+cx+'" cy="'+cy+'" r="'+pointRadius+'" fill="'+(leader?band.color:'none')+'" stroke="'+band.color+'" stroke-width="'+(yesMode?1.6:1.2)+'"/></g>';
    }
    markup+='</g>';
    if(!visiblePoints.length)markup+='<text x="'+(left+pw/2)+'" y="'+(top+ph/2)+'" text-anchor="middle" font-size="14">No horses in this area. Reset zoom to see all.</text>';
    svg.innerHTML=markup;
    $(id('status')).textContent=(zoomed?visiblePoints.length+' shown of '+points.length+' (zoomed)':points.length+' plotted')+(messages.length?' · '+messages.join(' · '):'');
    $(id('range')).textContent=(yesMode?'Yes ':'Odds ')+axisNumber(zoomed?(yesMode?loX:oddsInverse(loX)):minX)+'–'+axisNumber(zoomed?(yesMode?hiX:oddsInverse(hiX)):maxX)+(yesMode?' · linear scales':' · hybrid X scale')+' · Index '+axisNumber(zoomed?loY:minY)+'–'+axisNumber(zoomed?hiY:maxY);
}

function showScatterTooltip(point,event){
    const r=R[Number(point.dataset.point)],tip=$('scatter-tooltip');
    tip.innerHTML='<strong class="'+candidateClass(r)+'" data-tooltip-field="horse">'+esc(r.Horse)+'</strong><div>'+esc(timeText(r.Time))+' · '+esc(r.Course)+'</div><div>Jockey: '+esc(r.Jockey)+'</div><div>Trainer: '+esc(r.Trainer)+'</div><div data-tooltip-field="odds">Odds: <strong>'+esc(Number.isFinite(r.odds_fractional)?svgNumber(r.odds_fractional):'Unavailable')+'</strong></div><div>Index: '+r.Index.toFixed(2)+' · Yes: '+esc(r.Factors_in_favour)+'</div><div>Rank / runners / places: <strong>'+esc((r.Rank??'—')+'/'+r.field_size+'/'+r.Places)+'</strong></div>';
    if(candidateLabel(r))tip.innerHTML+='<div class="'+candidateClass(r)+'">'+esc(candidateLabel(r))+'</div>';
    tip.hidden=false;
    const box=point.getBoundingClientRect(),px=event?.clientX??box.right,py=event?.clientY??box.top;
    tip.style.left=Math.max(8,Math.min(px+14,window.innerWidth-tip.offsetWidth-8))+'px';
    tip.style.top=Math.max(8,Math.min(py+14,window.innerHeight-tip.offsetHeight-8))+'px';
}

for(const prefix of ['scatter','yes-scatter']){
    const svg=$(prefix+'-plot');
    svg.addEventListener('pointermove',event=>{if(scatterZoom[prefix].drag){$('scatter-tooltip').hidden=true;return;}const point=event.target.closest('[data-point]');if(point)showScatterTooltip(point,event);else $('scatter-tooltip').hidden=true;});
    svg.addEventListener('pointerleave',()=>$('scatter-tooltip').hidden=true);
    svg.addEventListener('focusin',event=>{const point=event.target.closest('[data-point]');if(point)showScatterTooltip(point);});
    svg.addEventListener('focusout',()=>$('scatter-tooltip').hidden=true);
    initScatterZoom(prefix);
    new ResizeObserver(()=>{if(view==='scatter')renderScatter(filtered(),prefix==='yes-scatter'?'yes':'odds');}).observe($(prefix+'-wrap'));
}
