const roiRows=DATA.roi_curves||[];
const roiGroups=[['Ch','Chase handicap','#0072b2'],['Cnh','Chase non-handicap','#56b4e9'],
  ['Fh','Flat handicap','#d55e00'],['Fnh','Flat non-handicap','#e69f00'],
  ['Hh','Hurdle handicap','#7b3294'],['Hnh','Hurdle non-handicap','#009e73']];

function renderRoiCurve(metric){
  const chart=$('roi-'+metric),points=roiRows.filter(r=>r.metric===metric&&r.races>=30&&r.roi_pct!=null);
  if(!points.length){chart.textContent='No held-out results available.';return}
  const width=640,height=365,left=62,right=20,top=20,bottom=65;
  const maxX=Math.max(10,Math.ceil(Math.max(...points.map(r=>r.threshold_pct))/10)*10);
  const lo=Math.floor(Math.min(0,...points.map(r=>r.roi_pct))/20)*20;
  const hi=Math.ceil(Math.max(0,...points.map(r=>r.roi_pct))/20)*20;
  const minY=lo===hi?lo-20:lo,maxY=lo===hi?hi+20:hi;
  const px=x=>left+(width-left-right)*x/maxX;
  const py=y=>top+(height-top-bottom)*(maxY-y)/(maxY-minY);
  let svg='<svg viewBox="0 0 '+width+' '+height+'" style="width:100%;font-family:Figtree" role="img" aria-label="'+(metric==='win'?'Win':'Place')+' bet ROI by minimum predicted chance and race type">';
  for(let y=minY;y<=maxY;y+=20){const yy=py(y);svg+='<line x1="'+left+'" y1="'+yy+'" x2="'+(width-right)+'" y2="'+yy+'" stroke="'+(y===0?'#536577':'#dce4ea')+'" stroke-width="'+(y===0?1.5:1)+'"/><text x="'+(left-8)+'" y="'+(yy+4)+'" text-anchor="end" font-size="12">'+y+'%</text>'}
  for(let x=0;x<=maxX;x+=10){const xx=px(x);svg+='<line x1="'+xx+'" y1="'+top+'" x2="'+xx+'" y2="'+(height-bottom)+'" stroke="#edf0f3"/><text x="'+xx+'" y="'+(height-bottom+19)+'" text-anchor="middle" font-size="12">'+x+'%</text>'}
  for(const [key,label,color] of roiGroups){const rows=points.filter(r=>r.race_group===key).sort((a,b)=>a.threshold_pct-b.threshold_pct);if(!rows.length)continue;
    svg+='<polyline fill="none" stroke="'+color+'" stroke-width="2.5" stroke-linejoin="round" stroke-linecap="round" points="'+rows.map(r=>px(r.threshold_pct)+','+py(r.roi_pct)).join(' ')+'"/>';
    for(const r of rows){const x=px(r.threshold_pct),y=py(r.roi_pct);
      const tip=label+' · '+metric+' chance ≥ '+r.threshold_pct+'% · ROI '+r.roi_pct.toFixed(1)+'% · '+r.bets.toLocaleString()+' bets · '+r.races.toLocaleString()+' races';
      svg+='<circle cx="'+x+'" cy="'+y+'" r="3.5" fill="'+color+'"/>';
      svg+='<circle class="roi-point" cx="'+x+'" cy="'+y+'" r="10" fill="transparent" tabindex="0" data-tooltip="'+esc(tip)+'" aria-label="'+esc(tip)+'"/>';
    }
  }
  svg+='<text x="'+((left+width-right)/2)+'" y="'+(height-13)+'" text-anchor="middle" font-size="13">Minimum binned '+metric+' chance</text>';
  svg+='<text transform="translate(16 '+((top+height-bottom)/2)+') rotate(-90)" text-anchor="middle" font-size="13">Bet ROI</text></svg>';
  const legend='<div class="roi-legend">'+roiGroups.map(([,label,color])=>'<span><i style="background:'+color+'"></i>'+label+'</span>').join('')+'</div>';
  chart.innerHTML=svg+legend;
  chart.addEventListener('pointermove',e=>{const point=e.target.closest('.roi-point');if(point)showHeatTip(point,e.clientX,e.clientY);else heatTip.hidden=true});
  chart.addEventListener('pointerleave',()=>heatTip.hidden=true);
  chart.addEventListener('focusin',e=>{if(e.target.matches('.roi-point')){const r=e.target.getBoundingClientRect();showHeatTip(e.target,r.right,r.top)}});
  chart.addEventListener('focusout',()=>heatTip.hidden=true);
}
renderRoiCurve('win');renderRoiCurve('place');
