// Sum settlement amounts before computing percentages: never average cohort ROIs.
const successCountKeys=['settled_bets','win_only_bets','ew_bets','placed','quarter_bets','fifth_bets','all_to_win_bets','excluded_bets'];
const successSumKeys=['top_index_runners','races','wins',...successCountKeys,'win_stake','win_return','place_stake','place_return','ew_stake','ew_return','strategy_stake','strategy_return','implied_win_pct_sum'];
function successRangeMarkup(prefix,label){return '<fieldset class="success-number-filter"><legend>'+label+'</legend><div><label>Minimum<input id="'+prefix+'-min" type="number" min="0" max="100" step="1" value="0" aria-label="Minimum '+label+'"></label><label>Maximum<input id="'+prefix+'-max" type="number" min="0" max="100" step="1" value="100" aria-label="Maximum '+label+'"></label></div></fieldset>'}
$('filters').insertAdjacentHTML('afterbegin','<div class="success-filters" id="success-filters" hidden><label>Race type<select id="success-race-type"><option value="">All race types</option></select></label><label>Handicap<select id="success-handicap"><option value="">All handicap types</option></select></label><details class="success-class-filter" id="success-class-filter"><span class="success-class-label">Race class</span><summary id="success-class-summary">All classes</summary><div id="success-class-options"></div></details><label>Index Rank<select id="success-rank-mode"><option value="top">Top Rank</option><option value="within_places">Place Rank</option><option value="all">Any rank</option></select></label><label>Yes Rank<select id="success-yes-rank-mode"><option value="all">Any rank</option><option value="top">Top Rank</option><option value="within_places">Place Rank</option></select></label>'+successRangeMarkup('success-index','Index (0–100)')+successRangeMarkup('success-prize','Prize (£)')+'<fieldset class="odds-filter"><legend>Yes count</legend><div class="odds-sliders"><label>Minimum<input id="success-yes-min" type="range" min="0" step="1" aria-label="Minimum Success Yes count"></label><label>Maximum<input id="success-yes-max" type="range" min="0" step="1" aria-label="Maximum Success Yes count"></label></div><output id="success-yes-value" for="success-yes-min success-yes-max" aria-live="polite"></output></fieldset>'+successRangeMarkup('success-chance','Place chance (%)')+'<fieldset class="odds-filter"><legend>Success odds range (fractional)</legend><div class="odds-sliders"><label>Minimum<input id="success-odds-min" type="range" min="0" step="1" aria-label="Minimum Success fractional odds"></label><label>Maximum<input id="success-odds-max" type="range" min="0" step="1" aria-label="Maximum Success fractional odds"></label></div><output id="success-odds-value" for="success-odds-min success-odds-max" aria-live="polite"></output></fieldset></div>');
const successGroups=DATA.success?.groups||[];
const successOddsValues=[...new Set((DATA.success?.meta?.price_values||[]).filter(Number.isFinite).map(value=>Number(value.toFixed(8))))].sort((a,b)=>a-b);
const successOddsLast=Math.max(0,successOddsValues.length-1);
['success-odds-min','success-odds-max'].forEach(id=>{$(id).max=successOddsLast;$(id).disabled=successOddsValues.length<2});
function successOddsRangeActive(){return Number($('success-odds-min').value)>0||Number($('success-odds-max').value)<successOddsLast}
function updateSuccessOddsRange(){const low=successOddsValues[Number($('success-odds-min').value)],high=successOddsValues[Number($('success-odds-max').value)];$('success-odds-value').textContent=!successOddsValues.length?'Historical odds unavailable':successOddsRangeActive()?oddsText(low)+' to '+oddsText(high):'All historical odds (including unavailable)';$('success-odds-min').setAttribute('aria-valuetext',successOddsValues.length?oddsText(low):'Unavailable');$('success-odds-max').setAttribute('aria-valuetext',successOddsValues.length?oddsText(high):'Unavailable')}
function resetSuccessOddsRange(){$('success-odds-min').value=0;$('success-odds-max').value=successOddsLast;updateSuccessOddsRange()}
['success-odds-min','success-odds-max'].forEach(id=>$(id).addEventListener('input',()=>{if(Number($('success-odds-min').value)>Number($('success-odds-max').value))$(id).value=$(id==='success-odds-min'?'success-odds-max':'success-odds-min').value;updateSuccessOddsRange();renderSuccess()}));
resetSuccessOddsRange();
const successYesLimit=Number(DATA.success?.meta?.yes_factor_count||16);
const successYesAvailable=DATA.success?.meta?.yes_available===true;
['success-yes-min','success-yes-max'].forEach(id=>{$(id).max=successYesLimit;$(id).disabled=!successYesAvailable});
function successYesRangeActive(){return Number($('success-yes-min').value)>0||Number($('success-yes-max').value)<successYesLimit}
function updateSuccessYesRange(){const low=Number($('success-yes-min').value),high=Number($('success-yes-max').value);$('success-yes-value').textContent=!successYesAvailable?'Historical Yes counts unavailable':low+' to '+high+(successYesRangeActive()?' Yes':' Yes (all)');$('success-yes-min').setAttribute('aria-valuetext',low+' Yes');$('success-yes-max').setAttribute('aria-valuetext',high+' Yes')}
function resetSuccessYesRange(){$('success-yes-min').value=0;$('success-yes-max').value=successYesLimit;updateSuccessYesRange()}
['success-yes-min','success-yes-max'].forEach(id=>$(id).addEventListener('input',()=>{if(Number($('success-yes-min').value)>Number($('success-yes-max').value))$(id).value=$(id==='success-yes-min'?'success-yes-max':'success-yes-min').value;updateSuccessYesRange();renderSuccess()}));
resetSuccessYesRange();
const successObservationData=DATA.success?.observations||{columns:[],values:[]};
const successObservations=successObservationData.values.map(values=>Object.fromEntries(successObservationData.columns.map((column,i)=>[column,values[i]])));
const successClassValues=[...new Set(successObservations.map(row=>row.Class==null?'unclassified':String(row.Class)))].sort((a,b)=>a==='unclassified'?1:b==='unclassified'?-1:Number(a)-Number(b));
$('success-class-options').innerHTML=successClassValues.map(value=>'<label><input type="checkbox" value="'+value+'" checked> '+(value==='unclassified'?'No class':'Class '+value)+'</label>').join('');
const successPrizeMax=Math.ceil(successObservations.reduce((max,row)=>Number.isFinite(row.Prize)?Math.max(max,row.Prize):max,0));
for(const side of ['min','max'])$('success-prize-'+side).max=successPrizeMax;
$('success-prize-max').value=successPrizeMax;
function selectedSuccessClasses(){return new Set([...$('success-class-options').querySelectorAll('input:checked')].map(input=>input.value))}
function updateSuccessClassSummary(){const count=selectedSuccessClasses().size;$('success-class-summary').textContent=count===successClassValues.length?'All classes':count+' of '+successClassValues.length+' classes'}
$('success-class-options').addEventListener('change',()=>{updateSuccessClassSummary();renderSuccess()});
options('success-race-type',[...new Set(successGroups.map(group=>group.race_type))].sort());
options('success-handicap',[...new Set(successGroups.map(group=>group.handicap_type))].sort());
function successBounds(prefix){return [$(prefix+'-min').value===''?0:Number($(prefix+'-min').value),$(prefix+'-max').value===''?(prefix==='success-prize'?successPrizeMax:100):Number($(prefix+'-max').value)]}
function resetSuccessFilters(){resetSuccessYesRange();$('success-race-type').value='';$('success-handicap').value='';$('success-rank-mode').value='top';$('success-yes-rank-mode').value='all';$('success-class-options').querySelectorAll('input').forEach(input=>input.checked=true);updateSuccessClassSummary();for(const prefix of ['success-index','success-chance','success-prize']){$(prefix+'-min').value=0;$(prefix+'-max').value=prefix==='success-prize'?successPrizeMax:100}}
for(const prefix of ['success-index','success-chance','success-prize'])for(const side of ['min','max']){
    const input=$(prefix+'-'+side);
    function updateRange(){if(input.value==='')return;let value=Number(input.value);if(!Number.isFinite(value))return;const maximum=prefix==='success-prize'?successPrizeMax:100;input.value=Math.min(maximum,Math.max(0,value));const [low,high]=successBounds(prefix);if(low>high)input.value=side==='min'?high:low;renderSuccess()}
    input.addEventListener('input',updateRange);input.addEventListener('change',()=>{if(input.value==='')input.value=side==='min'?0:prefix==='success-prize'?successPrizeMax:100;updateRange()});
}
function successMatchingSelections(){
    const [lowIndex,highIndex]=successBounds('success-index'),[lowChance,highChance]=successBounds('success-chance'),[lowPrize,highPrize]=successBounds('success-prize');
    const lowYes=Number($('success-yes-min').value),highYes=Number($('success-yes-max').value),yesActive=successYesRangeActive();
    const prizeActive=lowPrize>0||highPrize<successPrizeMax,classes=selectedSuccessClasses(),chanceActive=lowChance>0||highChance<100,indexMode=$('success-rank-mode').value,yesMode=$('success-yes-rank-mode').value;
    const raceType=$('success-race-type').value,handicap=$('success-handicap').value,oddsActive=successOddsRangeActive();
    const lowOdds=successOddsValues[Number($('success-odds-min').value)],highOdds=successOddsValues[Number($('success-odds-max').value)];
    return successObservations.filter(row=>{const group=successGroups[row.group_index];const indexOK=indexMode==='all'||(indexMode==='within_places'?row.within_places===1:row.top_pick===1);const yesOK=yesMode==='all'||(yesMode==='within_places'?row.yes_within_places===1:row.yes_top_pick===1);return indexOK&&yesOK&&group&&classes.has(row.Class==null?'unclassified':String(row.Class))&&(!prizeActive||(Number.isFinite(row.Prize)&&row.Prize>=lowPrize-1e-8&&row.Prize<=highPrize+1e-8))&&(!yesActive||(Number.isInteger(row.Factors_in_favour)&&row.Factors_in_favour>=lowYes&&row.Factors_in_favour<=highYes))&&(!raceType||group.race_type===raceType)&&(!handicap||group.handicap_type===handicap)&&row.Index>=lowIndex-1e-8&&row.Index<=highIndex+1e-8&&(!chanceActive||(Number.isFinite(row.place_chance_pct)&&row.place_chance_pct>=lowChance-1e-8&&row.place_chance_pct<=highChance+1e-8))&&(!oddsActive||(Number.isFinite(row.odds_fractional)&&row.odds_fractional>=lowOdds-1e-8&&row.odds_fractional<=highOdds+1e-8))});
}
['success-race-type','success-handicap','success-rank-mode','success-yes-rank-mode'].forEach(id=>$(id).addEventListener('change',renderSuccess));
function successSelectedGroups(){return successGroups.filter(group=>(!$('success-race-type').value||group.race_type===$('success-race-type').value)&&(!$('success-handicap').value||group.handicap_type===$('success-handicap').value))}
function successDecorate(row){
    row.win_pct=row.top_index_runners?100*row.wins/row.top_index_runners:null;
    row.place_pct=row.ew_bets?100*row.placed/row.ew_bets:null;
    row.expected_win_pct=row.top_index_runners?row.implied_win_pct_sum/row.top_index_runners:null;
    for(const prefix of ['win','place','ew','strategy']){row[prefix+'_profit']=row[prefix+'_return']-row[prefix+'_stake'];row[prefix+'_profit_pct']=row[prefix+'_stake']?100*row[prefix+'_profit']/row[prefix+'_stake']:null}
    row.sample=row.top_index_runners<30?'Small sample':'30+ runners';
    return row;
}
function successTotals(rows){const total=Object.fromEntries(successSumKeys.map(key=>[key,0]));for(const row of rows)for(const key of successSumKeys)total[key]+=row[key]||0;return successDecorate(total)}
function successVisibleRows(selections=successMatchingSelections()){
    const bands=new Map(),raceSets=new Map();
    for(const row of selections){
        if(!Number.isFinite(row.odds_fractional)||row.odds_fractional<0)continue;
        const band=Math.floor(row.odds_fractional),ew=row.place_stake>0,returned=row.win_return+row.place_return,stake=row.win_stake+row.place_stake;
        if(!bands.has(band))bands.set(band,{price:band+'–<'+(band+1),odds_band:band,...Object.fromEntries(successSumKeys.map(key=>[key,0]))});
        const values={top_index_runners:1,races:1,wins:row.win,settled_bets:row.settled_bets,win_only_bets:row.settled_bets&&!ew?1:0,ew_bets:ew?1:0,placed:row.placed,win_stake:row.win_stake,win_return:row.win_return,place_stake:row.place_stake,place_return:row.place_return,ew_stake:ew?stake:0,ew_return:ew?returned:0,strategy_stake:stake,strategy_return:returned,quarter_bets:ew&&row.place_fraction===.25?1:0,fifth_bets:ew&&row.place_fraction===.2?1:0,all_to_win_bets:ew&&row.place_fraction===1?1:0,excluded_bets:row.settled_bets?0:1,implied_win_pct_sum:100/(1+row.odds_fractional)};
        if(!raceSets.has(band))raceSets.set(band,new Set());raceSets.get(band).add(row.race_index);
        const merged=bands.get(band);for(const key of successSumKeys)merged[key]+=values[key]||0;
    }
    for(const [band,row] of bands)row.races=raceSets.get(band).size;
    return [...bands.values()].sort((a,b)=>a.odds_band-b.odds_band).map(successDecorate);
}
function renderSuccess(){
    const selections=successMatchingSelections(),meta=DATA.success?.meta||{},rows=successVisibleRows(selections),total=successTotals(rows),ewRows=rows.filter(row=>row.odds_band>=5);
    const indexMode=$('success-rank-mode').value,yesMode=$('success-yes-rank-mode').value,within=indexMode==='within_places';
    total.races=new Set(selections.map(row=>row.race_index)).size;
    total.top_index_runners=selections.length;
    const exportFields=['price','top_index_runners','wins','win_stake','win_return','place_stake','place_return','strategy_stake','strategy_return'];
    $('success-csv-link').href='data:text/csv;charset=utf-8,'+encodeURIComponent(exportFields.join(',')+'\n'+rows.map(row=>exportFields.map(field=>row[field]??'').join(',')).join('\n'));
    $('success-csv-link').download='success_filtered_by_odds.csv';
    $('success-audit-link').href='tables/'+(yesMode==='all'?(indexMode==='top'?'test_top_index.csv.gz':within?'test_rank_within_places.csv.gz':'test_success_candidates.csv.gz'):indexMode==='all'?(yesMode==='top'?'test_top_yes.csv.gz':'test_yes_rank_within_places.csv.gz'):'test_success_candidates.csv.gz');
    $('success-type-link').href='tables/'+(within?'success_within_places_by_race_type.csv':'success_by_race_type.csv');
    $('success-type-link').textContent='Baseline Index results by race type and price';
    const cash=value=>value==null?'—':Number(value).toLocaleString('en-GB',{style:'currency',currency:'GBP'});
    const pct=value=>value==null?'—':Number(value).toFixed(2)+'%';
    const n=value=>Number(value||0).toLocaleString('en-GB');
    const cell=(value,field)=>'<td class="num"'+(field?' data-success="'+field+'"':'')+'>'+value+'</td>';
    const price=row=>'<th scope="row">'+esc(row.price)+(row.top_index_runners<30?'<span class="success-small" title="Fewer than 30 selections"> *</span>':'')+'</th>';
    const rankText=(indexMode==='all'?'':indexMode==='top'?'Index Top Rank':'Index Place Rank')+(yesMode==='all'?'':(indexMode==='all'?'':' + ')+(yesMode==='top'?'Yes Top Rank':'Yes Place Rank'));
    $('success-index-heading').textContent=indexMode==='all'&&yesMode!=='all'?'Yes Pick':yesMode==='all'?'Index Pick':'Index + Yes Pick';
    $('success-period').textContent=meta.test_races?meta.test_start+' to '+meta.test_end+' · '+n(total.races)+' selected test races · '+n(total.top_index_runners)+' selections · '+(rankText||'Any rank'):'';
    const favouriteOddsActive=successOddsRangeActive();
    const favouriteLow=successOddsValues[Number($('success-odds-min').value)];
    const favouriteHigh=successOddsValues[Number($('success-odds-max').value)];
    const favouriteSelections=successObservations.filter(row=>row.favourite_pick===1&&(!favouriteOddsActive||(row.odds_fractional>=favouriteLow-1e-8&&row.odds_fractional<=favouriteHigh+1e-8)));
    const favouriteTotal=successTotals(successVisibleRows(favouriteSelections));
    function summaryGrid(target,summary){
        const headings=['Bet','Selections','Staked','Returned','Profit','Profit %'];
        const categories=[['All',summary.top_index_runners,summary.strategy_stake,summary.strategy_return],
            ['Win',summary.win_only_bets,summary.strategy_stake-summary.ew_stake,summary.strategy_return-summary.ew_return],
            ['Place (E/W)',summary.ew_bets,summary.ew_stake,summary.ew_return]];
        $(target).innerHTML=headings.map(label=>'<div class="success-grid-head">'+label+'</div>').join('')+
            categories.map(([label,count,stake,returned])=>{
                const profit=returned-stake,rate=stake?100*profit/stake:null;
                const values=[n(count),cash(stake),cash(returned),cash(profit),pct(rate)];
                return '<div class="success-grid-label">'+label+'</div>'+values.map((value,i)=>'<div><strong'+(i>=3?' class="'+(profit<0?'loss':'gain')+'"':'')+'>'+value+'</strong></div>').join('');
            }).join('');
    }
    summaryGrid('success-index-summary',total);
    summaryGrid('success-favourite-summary',favouriteTotal);
    $('success-table').tBodies[0].innerHTML=rows.map(row=>'<tr data-band="'+row.odds_band+'">'+price(row)+cell(n(row.top_index_runners),'runners')+cell(n(row.wins),'wins')+cell(pct(row.win_pct),'observed')+cell(pct(row.expected_win_pct),'expected')+cell(cash(row.win_stake),'win-stake')+cell(cash(row.win_return),'win-return')+cell(pct(row.win_profit_pct),'win-profit')+'</tr>').join('')||'<tr><td colspan="8" class="empty">No selections match these filters.</td></tr>';
    $('success-place-table').tBodies[0].innerHTML=ewRows.map(row=>{const terms=[[row.quarter_bets,'1/4'],[row.fifth_bets,'1/5'],[row.all_to_win_bets,'Win']].filter(([count])=>count).map(([count,label])=>label+' × '+n(count)).join(' · ');return '<tr data-band="'+row.odds_band+'">'+price(row)+cell(n(row.ew_bets),'ew-bets')+cell(n(row.placed),'placed')+cell(pct(row.place_pct),'place-pct')+cell(row.ew_bets?cash(row.place_return):'—','place-return')+cell(row.ew_bets?cash(row.ew_return):'—','ew-return')+cell(pct(row.ew_profit_pct),'ew-profit')+'<td class="success-terms">'+esc(terms||'Unverified')+'</td></tr>'}).join('')||'<tr><td colspan="8" class="empty">No selections at 5/1 or above match these filters.</td></tr>';
    $('success-win-totals').textContent='Win component: '+cash(total.win_stake)+' staked · '+cash(total.win_return)+' returned · '+pct(total.win_profit_pct)+' profit.';
    $('success-place-totals').textContent='Place component: '+cash(total.place_stake)+' staked · '+cash(total.place_return)+' returned · '+pct(total.place_profit_pct)+' profit. Each-way total: '+cash(total.ew_stake)+' staked · '+cash(total.ew_return)+' returned · '+pct(total.ew_profit_pct)+' profit.';
    const unpriced=selections.filter(row=>!Number.isFinite(row.odds_fractional)||row.odds_fractional<0).length;
    $('success-coverage').textContent=n(total.win_only_bets)+' £1 win bets below 5/1; '+n(total.ew_bets)+' 50p each-way bets at 5/1 or above. '+n(total.excluded_bets)+' displayed selections excluded from returns because settlement terms are unverified. '+n(unpriced)+' unpriced selections matching these filters are excluded. '+n(rows.length)+' integer odds bands displayed; actual prices determine payouts. * Fewer than 30 selections.';
}
