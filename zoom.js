// Zoom domains use the chart's transformed X coordinates and raw Index Y values.
const scatterZoom = Object.fromEntries(['scatter','yes-scatter'].map(prefix=>[prefix,
    {base:null,window:null,signature:null,geometry:null,dragEnabled:false,drag:null}]));
const axisNumber = value => Number(Number(value).toPrecision(8)).toString();

function clampZoomWindow(requested,base){
    const result={};
    for(const axis of ['x','y']){
        const lo=axis+'0',hi=axis+'1',full=base[hi]-base[lo];
        const span=Math.max(full/100000,Math.min(full,requested[hi]-requested[lo]));
        result[lo]=Math.max(base[lo],Math.min(base[hi]-span,requested[lo]));
        result[hi]=result[lo]+span;
    }
    const coversBase=['x','y'].every(axis=>Math.abs((result[axis+'1']-result[axis+'0'])/(base[axis+'1']-base[axis+'0'])-1)<1e-9);
    return coversBase?null:result;
}

function syncScatterZoomControls(prefix){
    const state=scatterZoom[prefix],svg=$(prefix+'-plot');
    for(const button of document.querySelectorAll('[data-zoom-plot="'+prefix+'"]')){
        const action=button.dataset.zoomAction;
        button.disabled=action==='reset'?(!state.window&&!state.dragEnabled):!state.base||(action==='out'&&!state.window);
        if(action==='drag')button.setAttribute('aria-pressed',state.dragEnabled?'true':'false');
    }
    svg.classList.toggle('zoom-drag',state.dragEnabled);
    $(prefix+'-zoom-status').textContent=state.dragEnabled?'Drag to select; Esc cancels':state.window?'Zoomed view':'Full view';
}

function scatterViewport(prefix,base,signature){
    const state=scatterZoom[prefix];
    if(signature!==state.signature){state.window=null;state.drag=null;state.signature=signature;}
    state.base=base;
    if(!base){state.window=null;state.drag=null;state.dragEnabled=false;state.geometry=null;}
    if(state.window)state.window=clampZoomWindow(state.window,base);
    syncScatterZoomControls(prefix);
    return state.window||base;
}

function redrawScatter(prefix){renderScatter(filtered(),prefix==='yes-scatter'?'yes':'odds');}

function resetScatterZoom(prefix,redraw=true){
    const state=scatterZoom[prefix];
    state.window=null;state.drag=null;state.dragEnabled=false;
    $(prefix+'-plot').querySelector('.zoom-selection')?.remove();
    syncScatterZoomControls(prefix);
    if(redraw)redrawScatter(prefix);
}

function resetAllScatterZoom(){for(const prefix of Object.keys(scatterZoom))resetScatterZoom(prefix,false);}

function zoomScatter(prefix,factor){
    const state=scatterZoom[prefix];if(!state.base)return;
    const current=state.window||state.base,requested={};
    for(const axis of ['x','y']){
        const lo=axis+'0',hi=axis+'1',mid=(current[lo]+current[hi])/2,half=(current[hi]-current[lo])*factor/2;
        requested[lo]=mid-half;requested[hi]=mid+half;
    }
    state.window=clampZoomWindow(requested,state.base);state.drag=null;
    redrawScatter(prefix);
}

function scatterPointerPosition(svg,event){
    const bounds=svg.getBoundingClientRect(),box=svg.viewBox.baseVal;
    return {x:(event.clientX-bounds.left)/bounds.width*box.width,y:(event.clientY-bounds.top)/bounds.height*box.height};
}

function cancelScatterDrag(prefix){
    const state=scatterZoom[prefix];state.drag=null;state.dragEnabled=false;
    $(prefix+'-plot').querySelector('.zoom-selection')?.remove();syncScatterZoomControls(prefix);
}

function initScatterZoom(prefix){
    const svg=$(prefix+'-plot'),state=scatterZoom[prefix];
    document.querySelectorAll('[data-zoom-plot="'+prefix+'"]').forEach(button=>button.addEventListener('click',()=>{
        switch(button.dataset.zoomAction){
            case 'in':zoomScatter(prefix,.5);break;
            case 'out':zoomScatter(prefix,2);break;
            case 'reset':resetScatterZoom(prefix);break;
            case 'drag':state.dragEnabled=!state.dragEnabled;state.drag=null;svg.querySelector('.zoom-selection')?.remove();syncScatterZoomControls(prefix);break;
        }
        $('scatter-tooltip').hidden=true;
    }));
    svg.addEventListener('pointerdown',event=>{
        if(!state.dragEnabled||!state.geometry||event.button!==0)return;
        const p=scatterPointerPosition(svg,event),g=state.geometry;
        if(p.x<g.left||p.x>g.W-g.right||p.y<g.top||p.y>g.H-g.bottom)return;
        state.drag={start:p,end:p,geometry:{...g}};
        $('scatter-tooltip').hidden=true;event.preventDefault();
        try{svg.setPointerCapture(event.pointerId);}catch{}
    });
    svg.addEventListener('pointermove',event=>{
        if(!state.drag)return;
        const g=state.drag.geometry,p=scatterPointerPosition(svg,event);
        state.drag.end={x:Math.max(g.left,Math.min(g.W-g.right,p.x)),y:Math.max(g.top,Math.min(g.H-g.bottom,p.y))};
        const a=state.drag.start,b=state.drag.end;
        let box=svg.querySelector('.zoom-selection');
        if(!box){box=document.createElementNS('http://www.w3.org/2000/svg','rect');box.classList.add('zoom-selection');svg.append(box);}
        for(const [key,value] of Object.entries({x:Math.min(a.x,b.x),y:Math.min(a.y,b.y),width:Math.abs(a.x-b.x),height:Math.abs(a.y-b.y)}))box.setAttribute(key,value);
        $('scatter-tooltip').hidden=true;
    });
    svg.addEventListener('pointerup',event=>{
        if(!state.drag)return;
        const drag=state.drag,g=drag.geometry,a=drag.start,b=drag.end;
        state.drag=null;svg.querySelector('.zoom-selection')?.remove();
        try{svg.releasePointerCapture(event.pointerId);}catch{}
        const dx=Math.abs(a.x-b.x),dy=Math.abs(a.y-b.y);
        if(dx<6&&dy<6)return;
        const fromX=value=>g.loX+(value-g.left)/g.pw*(g.hiX-g.loX);
        const fromY=value=>g.hiY-(value-g.top)/g.ph*(g.hiY-g.loY);
        state.window=clampZoomWindow({x0:dx<6?g.loX:fromX(Math.min(a.x,b.x)),x1:dx<6?g.hiX:fromX(Math.max(a.x,b.x)),
            y0:dy<6?g.loY:fromY(Math.max(a.y,b.y)),y1:dy<6?g.hiY:fromY(Math.min(a.y,b.y))},state.base);
        state.dragEnabled=false;redrawScatter(prefix);
    });
    svg.addEventListener('pointercancel',()=>cancelScatterDrag(prefix));
    svg.addEventListener('dblclick',()=>resetScatterZoom(prefix));
}

document.addEventListener('keydown',event=>{
    if(event.key==='Escape'){
        for(const prefix of Object.keys(scatterZoom))if(scatterZoom[prefix].dragEnabled||scatterZoom[prefix].drag)cancelScatterDrag(prefix);
        $('scatter-tooltip').hidden=true;
    }
});
