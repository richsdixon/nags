// Font sizes and marker size can be adjusted here without changing the model.
const PLOT_STYLE = {titleFont:18,legendFont:14,xTitleFont:16,yTitleFont:16,xTickFont:12,yTickFont:12,pointRadius:3};
const ODDS_TICKS = [1,2,5,8,10,12,14,16,20,25,50];
const runnerIds = new Map(R.map((r,i)=>[r,i]));
const svgNumber = value => Number(Number(value).toPrecision(4)).toString();

function scatterLabel(r){
    return r.Horse+' · '+timeText(r.Time)+' · '+r.Course+' · Jockey: '+r.Jockey+' · Trainer: '+r.Trainer+
        ' · Index: '+r.Index.toFixed(1)+' · Rank/runners/places: '+(r.Rank??'—')+'/'+r.field_size+'/'+r.Places;
}

function renderScatter(runners){
    const svg=$('scatter-plot'), host=$('scatter-wrap');
    $('scatter-title').style.fontSize=PLOT_STYLE.titleFont+'px';
    $('scatter-legend').style.fontSize=PLOT_STYLE.legendFont+'px';
    const points=runners.filter(r=>Number.isFinite(r.odds_fractional)&&r.odds_fractional>0&&Number.isFinite(r.Index));
    $('scatter-tooltip').hidden=true;
    $('scatter-status').textContent=points.length+' plotted'+(points.length<runners.length?' · '+(runners.length-points.length)+' without positive odds or an available index':'');
    if(!points.length){$('scatter-range').textContent='';svg.innerHTML='<text x="50%" y="50%" text-anchor="middle" fill="#536577">No plottable runners match these filters.</text>';return;}
    const W=Math.max(300,host.clientWidth),H=Math.max(360,Math.min(600,window.innerHeight*.62));
    const left=62,right=20,top=24,bottom=58,pw=W-left-right,ph=H-top-bottom;
    const minX=Math.min(...points.map(r=>r.odds_fractional)),maxX=Math.max(...points.map(r=>r.odds_fractional));
    const logMin=Math.log(minX),logMax=Math.log(maxX),pad=Math.max((logMax-logMin)*.03,.012);
    const loX=logMin-pad,hiX=logMax+pad;
    const minY=Math.min(...points.map(r=>r.Index)),maxY=Math.max(...points.map(r=>r.Index));
    const yPad=Math.max((maxY-minY)*.03,.05),loY=Math.max(0,minY-yPad),hiY=maxY+yPad;
    const x=v=>left+(Math.log(v)-loX)/(hiX-loX)*pw,y=v=>top+(hiY-v)/(hiY-loY)*ph;
    svg.setAttribute('viewBox','0 0 '+W+' '+H);svg.setAttribute('height',H);
    svg.dataset.xMin=Math.exp(loX);svg.dataset.xMax=Math.exp(hiX);svg.dataset.xScale='log';svg.dataset.xMetric='odds';svg.dataset.yMin=loY;svg.dataset.yMax=hiY;svg.dataset.yMetric='index';svg.dataset.yScale='linear';
    const base=Math.pow(10,Math.floor(Math.log10((hiY-loY)/6)));
    const step=[1,2,5,10].map(v=>v*base).find(v=>v>=(hiY-loY)/6);
    let ticks=ODDS_TICKS.filter(v=>Math.log(v)>=loX&&Math.log(v)<=hiX);
    // A very narrow filtered range can contain fewer than two prescribed ticks.
    if(ticks.length<2)ticks=[...new Set([...ticks,minX,maxX])].sort((a,b)=>a-b);
    let markup='<title>Odds versus index</title><desc>Odds on a logarithmic horizontal axis. Index on the linear vertical axis. Filled circles are top-ranked horses within their race.</desc>';
    for(const tick of ticks){const cx=x(tick);markup+='<line x1="'+cx+'" x2="'+cx+'" y1="'+top+'" y2="'+(H-bottom)+'" stroke="#dce6ed"/><text class="x-tick" x="'+cx+'" y="'+(H-bottom+23)+'" text-anchor="middle" font-size="'+PLOT_STYLE.xTickFont+'">'+svgNumber(tick)+'</text>';}
    for(let tick=Math.ceil(loY/step)*step;tick<=hiY+step*1e-6;tick+=step){const cy=y(tick);markup+='<line x1="'+left+'" x2="'+(W-right)+'" y1="'+cy+'" y2="'+cy+'" stroke="#edf2f6"/><text x="'+(left-10)+'" y="'+(cy+4)+'" text-anchor="end" font-size="'+PLOT_STYLE.yTickFont+'">'+svgNumber(tick)+'</text>';}
    markup+='<path d="M '+left+' '+top+' V '+(H-bottom)+' H '+(W-right)+'" fill="none" stroke="#75899b"/>';
    markup+='<text x="'+(left+pw/2)+'" y="'+(H-12)+'" text-anchor="middle" font-size="'+PLOT_STYLE.xTitleFont+'">Odds (fractional, log scale)</text>';
    markup+='<text transform="translate(18 '+(top+ph/2)+') rotate(-90)" text-anchor="middle" font-size="'+PLOT_STYLE.yTitleFont+'">Index</text>';
    // Paint race leaders last so their filled markers remain visible in clusters.
    for(const r of points.slice().sort((a,b)=>Number(a.Rank===1)-Number(b.Rank===1))){
        const cx=x(r.odds_fractional),cy=y(r.Index),leader=r.Rank===1;
        markup+='<g class="scatter-point" data-point="'+runnerIds.get(r)+'" tabindex="0" role="img" aria-label="'+esc(scatterLabel(r))+'"><title>'+esc(scatterLabel(r))+'</title><circle cx="'+cx+'" cy="'+cy+'" r="8" fill="transparent"/><circle class="runner-dot" data-leader="'+leader+'" cx="'+cx+'" cy="'+cy+'" r="'+PLOT_STYLE.pointRadius+'" fill="'+(leader?'#0e86c8':'none')+'" stroke="#0e86c8" stroke-width="1.2"/></g>';
    }
    svg.innerHTML=markup;
    $('scatter-range').textContent='Odds '+svgNumber(minX)+'–'+svgNumber(maxX)+' · log X scale · Index '+minY.toFixed(1)+'–'+maxY.toFixed(1);
}

function showScatterTooltip(point,event){
    const r=R[Number(point.dataset.point)],tip=$('scatter-tooltip');
    tip.innerHTML='<strong>'+esc(r.Horse)+'</strong><div>'+esc(timeText(r.Time))+' · '+esc(r.Course)+'</div><div>Jockey: '+esc(r.Jockey)+'</div><div>Trainer: '+esc(r.Trainer)+'</div><div>Odds: '+esc(svgNumber(r.odds_fractional))+' · Index: '+r.Index.toFixed(1)+'</div><div>Rank / runners / places: <strong>'+esc((r.Rank??'—')+'/'+r.field_size+'/'+r.Places)+'</strong></div>';
    tip.hidden=false;
    const box=point.getBoundingClientRect(),px=event?.clientX??box.right,py=event?.clientY??box.top;
    tip.style.left=Math.max(8,Math.min(px+14,window.innerWidth-tip.offsetWidth-8))+'px';
    tip.style.top=Math.max(8,Math.min(py+14,window.innerHeight-tip.offsetHeight-8))+'px';
}

$('scatter-plot').addEventListener('pointermove',event=>{const point=event.target.closest('[data-point]');if(point)showScatterTooltip(point,event);else $('scatter-tooltip').hidden=true;});
$('scatter-plot').addEventListener('pointerleave',()=>$('scatter-tooltip').hidden=true);
$('scatter-plot').addEventListener('focusin',event=>{const point=event.target.closest('[data-point]');if(point)showScatterTooltip(point);});
$('scatter-plot').addEventListener('focusout',()=>$('scatter-tooltip').hidden=true);
new ResizeObserver(()=>{if(view==='scatter')renderScatter(filtered());}).observe($('scatter-wrap'));
