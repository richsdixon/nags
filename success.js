// Sum settlement amounts before computing percentages: never average cohort ROIs.
const successCountKeys=['settled_bets','win_only_bets','ew_bets','placed','quarter_bets','fifth_bets','all_to_win_bets','excluded_bets'];
const successSumKeys=['top_index_runners','races','wins',...successCountKeys,'win_stake','win_return','place_stake','place_return','ew_stake','ew_return','strategy_stake','strategy_return'];
$('filters').insertAdjacentHTML('afterbegin','<div class="success-filters" id="success-filters" hidden><label>Race type<select id="success-race-type"><option value="">All race types</option></select></label><label>Handicap<select id="success-handicap"><option value="">All handicap types</option></select></label></div>');
const successGroups=DATA.success?.groups||[];
options('success-race-type',[...new Set(successGroups.map(group=>group.race_type))].sort());
options('success-handicap',[...new Set(successGroups.map(group=>group.handicap_type))].sort());
function resetSuccessFilters(){$('success-race-type').value='';$('success-handicap').value=''}
['success-race-type','success-handicap'].forEach(id=>$(id).addEventListener('change',renderSuccess));
function successSelectedGroups(){return successGroups.filter(group=>(!$('success-race-type').value||group.race_type===$('success-race-type').value)&&(!$('success-handicap').value||group.handicap_type===$('success-handicap').value))}
function successDecorate(row){
    row.win_pct=row.top_index_runners?100*row.wins/row.top_index_runners:null;
    row.place_pct=row.ew_bets?100*row.placed/row.ew_bets:null;
    for(const prefix of ['win','place','ew','strategy']){row[prefix+'_profit']=row[prefix+'_return']-row[prefix+'_stake'];row[prefix+'_profit_pct']=row[prefix+'_stake']?100*row[prefix+'_profit']/row[prefix+'_stake']:null}
    row.sample=row.top_index_runners<30?'Small sample':'30+ runners';
    return row;
}
function successTotals(rows){const total=Object.fromEntries(successSumKeys.map(key=>[key,0]));for(const row of rows)for(const key of successSumKeys)total[key]+=row[key]||0;return successDecorate(total)}
function successVisibleRows(){
    const prices=new Map();
    for(const group of successSelectedGroups())for(const row of group.rows){
        if(!matchesOdds(row))continue;
        if(!prices.has(row.odds_fractional))prices.set(row.odds_fractional,{price:row.price,odds_fractional:row.odds_fractional,expected_win_pct:row.expected_win_pct,...Object.fromEntries(successSumKeys.map(key=>[key,0]))});
        const merged=prices.get(row.odds_fractional);for(const key of successSumKeys)merged[key]+=row[key]||0;
    }
    return [...prices.values()].sort((a,b)=>a.odds_fractional-b.odds_fractional).map(successDecorate);
}
function renderSuccess(){
    const meta=DATA.success?.meta||{},rows=successVisibleRows(),total=successTotals(rows),ewRows=rows.filter(row=>row.odds_fractional>=5);
    const cash=value=>value==null?'—':Number(value).toLocaleString('en-GB',{style:'currency',currency:'GBP'});
    const pct=value=>value==null?'—':Number(value).toFixed(2)+'%';
    const n=value=>Number(value||0).toLocaleString('en-GB');
    const cell=(value,field)=>'<td class="num"'+(field?' data-success="'+field+'"':'')+'>'+value+'</td>';
    const price=row=>'<th scope="row">'+esc(row.price)+(row.top_index_runners<30?'<span class="success-small" title="Fewer than 30 selections"> *</span>':'')+'</th>';
    $('success-period').textContent=meta.test_races?meta.test_start+' to '+meta.test_end+' · '+n(total.races)+' selected test races · one top-index horse per race':'';
    const cards=[['Selections',n(total.top_index_runners),'selections'],['Staked',cash(total.strategy_stake),'stake'],['Returned',cash(total.strategy_return),'return'],['Profit',cash(total.strategy_profit),'profit'],['Profit %',pct(total.strategy_profit_pct),'profit-pct']];
    $('success-overall').innerHTML=cards.map(([label,value,key])=>'<div><span>'+label+'</span><strong data-overall="'+key+'"'+(key.startsWith('profit')?' class="'+(total.strategy_profit<0?'loss':'gain')+'"':'')+'>'+value+'</strong></div>').join('');
    $('success-table').tBodies[0].innerHTML=rows.map(row=>'<tr data-price="'+row.odds_fractional+'">'+price(row)+cell(n(row.top_index_runners),'runners')+cell(n(row.wins),'wins')+cell(pct(row.win_pct),'observed')+cell(pct(row.expected_win_pct),'expected')+cell(cash(row.win_stake),'win-stake')+cell(cash(row.win_return),'win-return')+cell(pct(row.win_profit_pct),'win-profit')+'</tr>').join('')||'<tr><td colspan="8" class="empty">No selections match these filters.</td></tr>';
    $('success-place-table').tBodies[0].innerHTML=ewRows.map(row=>{const terms=[[row.quarter_bets,'¼'],[row.fifth_bets,'⅕'],[row.all_to_win_bets,'Win']].filter(([count])=>count).map(([count,label])=>label+' × '+n(count)).join(' · ');return '<tr data-price="'+row.odds_fractional+'">'+price(row)+cell(n(row.ew_bets),'ew-bets')+cell(n(row.placed),'placed')+cell(pct(row.place_pct),'place-pct')+cell(row.ew_bets?cash(row.place_return):'—','place-return')+cell(row.ew_bets?cash(row.ew_return):'—','ew-return')+cell(pct(row.ew_profit_pct),'ew-profit')+'<td class="success-terms">'+esc(terms||'Unverified')+'</td></tr>'}).join('')||'<tr><td colspan="8" class="empty">No selections at 5/1 or above match these filters.</td></tr>';
    $('success-win-totals').textContent='Win component: '+cash(total.win_stake)+' staked · '+cash(total.win_return)+' returned · '+pct(total.win_profit_pct)+' profit.';
    $('success-place-totals').textContent='Place component: '+cash(total.place_stake)+' staked · '+cash(total.place_return)+' returned · '+pct(total.place_profit_pct)+' profit. Each-way total: '+cash(total.ew_stake)+' staked · '+cash(total.ew_return)+' returned · '+pct(total.ew_profit_pct)+' profit.';
    const unpriced=successSelectedGroups().reduce((sum,group)=>sum+group.totals.top_index_runners-group.rows.reduce((count,row)=>count+row.top_index_runners,0),0);
    $('success-coverage').textContent=n(total.win_only_bets)+' £1 win bets below 5/1; '+n(total.ew_bets)+' 50p each-way bets at 5/1 or above. '+n(total.excluded_bets)+' displayed selections excluded from returns because settlement terms are unverified. '+n(unpriced)+' unpriced selections in the selected race types are excluded. All '+n(rows.length)+' displayed prices are exact recorded prices. * Fewer than 30 selections.';
}
