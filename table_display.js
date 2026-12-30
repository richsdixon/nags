// Display ordering and score bars only: no model scores or eligibility are changed.
const raceOrderFields=[['Time','Time'],['Course','Course'],['Class','Class'],['Prize','Prize'],['distance_furlongs','Distance'],['DistGroup','Distance band'],['Race Group','Race group']];
const raceOrderKeys=new Set(raceOrderFields.map(([key])=>key));
const raceRepresentatives=new Map();R.forEach(row=>{if(!raceRepresentatives.has(row.race_key))raceRepresentatives.set(row.race_key,row)});
function fillOrderOptions(id,entries){for(const [key,label] of entries){const option=document.createElement('option');option.value=key;option.textContent=label;$(id).append(option)}}
fillOrderOptions('sort-race',raceOrderFields);fillOrderOptions('sort-runner',cols);fillOrderOptions('sort-then',[['','None'],...cols]);
function syncOrdering(){
 $('sort-runner').value=sortKey;$('sort-runner-dir').value=String(sortDir);
 $('sort-race').disabled=$('sort-race-dir').disabled=!$('sort-group-races').checked;
}
function resetOrdering(){
 $('sort-group-races').checked=true;$('sort-race').value='Time';$('sort-race-dir').value='1';
 sortKey='odds_fractional';sortDir=1;$('sort-then').value='Index';$('sort-then-dir').value='-1';syncOrdering();
}
function orderValue(row,key){
 const value=row[key];if(value==null||value==='')return null;
 if(key==='Time'){const text=String(value).replace(':','');return Number.isFinite(Number(text))?Number(text):null}
 if(numeric.has(key)||['Class','Prize','distance_furlongs'].includes(key)){const parsed=Number(value);return Number.isFinite(parsed)?parsed:null}
 return String(value);
}
function compareValue(a,b,key,direction){
 const av=orderValue(a,key),bv=orderValue(b,key);if(av==null&&bv==null)return 0;if(av==null)return 1;if(bv==null)return -1;
 return direction*(typeof av==='number'&&typeof bv==='number'?av-bv:String(av).localeCompare(String(bv)));
}
function raceFallback(a,b){return compareValue(a,b,'Course',1)||compareValue(a,b,'Time',1)||String(a.race_key).localeCompare(String(b.race_key))}
function compareTableRows(a,b){
 const grouped=$('sort-group-races').checked;
 if(grouped&&a.race_key!==b.race_key){const ar=raceRepresentatives.get(a.race_key)||a,br=raceRepresentatives.get(b.race_key)||b;
  return compareValue(ar,br,$('sort-race').value,Number($('sort-race-dir').value))||raceFallback(ar,br)}
 const then=$('sort-then').value;
 return compareValue(a,b,sortKey,sortDir)||(then&&then!==sortKey?compareValue(a,b,then,Number($('sort-then-dir').value)):0)||raceFallback(a,b)||compareValue(a,b,'Horse',1);
}
function tableHeaderState(key){
 if($('sort-group-races').checked&&raceOrderKeys.has(key))return {selected:$('sort-race').value===key,direction:Number($('sort-race-dir').value)};
 return {selected:sortKey===key,direction:sortDir};
}
function handleTableSort(key){
 if($('sort-group-races').checked&&raceOrderKeys.has(key)){
  $('sort-race-dir').value=$('sort-race').value===key?String(-Number($('sort-race-dir').value)):'1';$('sort-race').value=key;
 }else{sortDir=sortKey===key?-sortDir:1;sortKey=key;if($('sort-then').value===key)$('sort-then').value=''}
 syncOrdering();
}
for(const id of ['sort-group-races','sort-race','sort-race-dir','sort-runner','sort-runner-dir','sort-then','sort-then-dir'])$(id).addEventListener('change',()=>{
 sortKey=$('sort-runner').value;sortDir=Number($('sort-runner-dir').value);syncOrdering();render();
});
resetOrdering();
function historicalIndexPercentile(value){
 const knots=DATA.display?.index_values||[];if(!Number.isFinite(value)||knots.length!==99)return null;
 if(value<=knots[0])return 1;if(value>=knots[98])return 99;
 let right=1;while(right<99&&knots[right]<value)right++;
 const left=right-1,gap=knots[right]-knots[left];return left+1+(gap?(value-knots[left])/gap:0);
}
function indexBarWidth(value){const percentile=historicalIndexPercentile(value);return percentile==null?0:Math.max(0,Math.min(100,100*(percentile-1)/98))}
function scoreMarkup(row,key,decimals=1){
 const value=row[key];if(!Number.isFinite(value))return '—';
 const maximum=DATA.display?.yes_max||factorNames.length;
 const width=key==='Index'?indexBarWidth(value):Math.max(0,Math.min(100,100*value/maximum));
 const percentile=key==='Index'?historicalIndexPercentile(value):null;
 const label=key==='Index'?'Index '+value.toFixed(2)+(percentile==null?'; historical reference unavailable':'; historical percentile '+percentile.toFixed(1)):'Yes '+value+' of '+maximum+' factor families';
 const text=key==='Index'?value.toFixed(decimals):String(value);
 return '<span class="score-display" data-score="'+key+'" data-score-value="'+value+'" aria-label="'+esc(label)+'"><span class="score-value">'+text+'</span><span class="score-track" aria-hidden="true"><i class="score-fill" data-width="'+width.toFixed(6)+'" style="width:'+width.toFixed(6)+'%"'+(width===0?' hidden':'')+'></i></span></span>';
}
