'use strict';
let D=window.CALIBRATION_DATA;
const $=id=>document.getElementById(id), teal='#087f82',orange='#d17a3a',NS='http://www.w3.org/2000/svg';
const fmt=(n,d=3)=>Number(n).toFixed(d);
function el(tag,attrs={},text){const e=document.createElementNS(NS,tag);Object.entries(attrs).forEach(([k,v])=>e.setAttribute(k,v));if(text!==undefined)e.textContent=text;return e;}
function tip(e,text){const t=$('tooltip');t.textContent=text;t.style.display='block';t.style.left=Math.min(e.clientX+12,window.innerWidth-240)+'px';t.style.top=Math.max(8,Math.min(e.clientY+12,window.innerHeight-110))+'px';}
function chart(id,series,opt={}){
 const host=$(id);host.replaceChildren();const W=opt.width||900,H=opt.height||290,L=66,R=22,T=16,B=49;
 const svg=el('svg',{viewBox:`0 0 ${W} ${H}`});host.append(svg);
 const points=series.flatMap(s=>s.points).filter(p=>Number.isFinite(p.x)&&Number.isFinite(p.y));if(!points.length)return;
 const xmin=opt.xmin??Math.min(...points.map(p=>p.x)),xmax=opt.xmax??Math.max(...points.map(p=>p.x));
 const ymin=opt.ymin??Math.min(0,...points.map(p=>p.y)),ymax=opt.ymax??Math.max(...points.map(p=>p.y))*1.08;
 const X=x=>L+(x-xmin)/(xmax-xmin||1)*(W-L-R),Y=y=>H-B-(y-ymin)/(ymax-ymin||1)*(H-T-B);
 for(let i=0;i<=4;i++){const y=ymin+(ymax-ymin)*i/4;svg.append(el('line',{x1:L,x2:W-R,y1:Y(y),y2:Y(y),stroke:'#e5ebe5'}));svg.append(el('text',{x:L-10,y:Y(y)+4,'text-anchor':'end'},Math.abs(y)>10?Math.round(y).toLocaleString():fmt(y,2)));}
 const ticks=opt.ticks||Array.from({length:6},(_,i)=>({x:xmin+(xmax-xmin)*i/5,label:fmt(xmin+(xmax-xmin)*i/5,0)}));
 ticks.forEach(t=>svg.append(el('text',{x:X(t.x),y:H-B+23,'text-anchor':'middle'},t.label)));
 svg.append(el('text',{x:L,y:12},opt.ylabel||''));svg.append(el('text',{x:(L+W-R)/2,y:H-5,'text-anchor':'middle'},opt.xlabel||''));
 series.forEach(s=>{
  if(s.line!==false)svg.append(el('path',{d:s.points.map((p,i)=>`${i?'L':'M'}${X(p.x).toFixed(2)},${Y(p.y).toFixed(2)}`).join(' '),fill:'none',stroke:s.color,'stroke-width':s.width||2,'stroke-dasharray':s.dash||'',opacity:s.opacity??1}));
  if(s.dots)s.points.forEach(p=>svg.append(el('circle',{cx:X(p.x),cy:Y(p.y),r:s.radius||2.5,fill:s.color,opacity:s.opacity??.6})));
 });
 const capture=el('rect',{tabindex:0,role:'graphics-symbol','aria-label':'Interactive chart. Use left and right arrows to read values.',x:L,y:T,width:W-L-R,height:H-T-B,fill:'transparent'});svg.append(capture);
 let focusIndex=0;
 const readable=series.filter(s=>!s.noTip).flatMap(s=>s.points);
 const focusTip=()=>{const box=svg.getBoundingClientRect(),p=readable[focusIndex];if(p)tip({clientX:box.left+X(p.x)/W*box.width,clientY:box.top+Y(p.y)/H*box.height},p.tip||`${fmt(p.x)}: ${fmt(p.y)}`);};
 capture.addEventListener('focus',focusTip);
 capture.addEventListener('keydown',e=>{if(e.key==='ArrowRight'||e.key==='ArrowLeft'){e.preventDefault();focusIndex=Math.max(0,Math.min(readable.length-1,focusIndex+(e.key==='ArrowRight'?1:-1)));focusTip();}});
 capture.addEventListener('blur',()=>$('tooltip').style.display='none');
 capture.addEventListener('pointermove',e=>{const box=svg.getBoundingClientRect(),mx=(e.clientX-box.left)/box.width*W,my=(e.clientY-box.top)/box.height*H;let nearest=null,dist=Infinity;
  series.filter(s=>!s.noTip).forEach(s=>s.points.forEach(p=>{const dd=(X(p.x)-mx)**2+(opt.nearestXY?(Y(p.y)-my)**2:0);if(dd<dist){dist=dd;nearest=p;}}));
  if(nearest)tip(e,nearest.tip||`${fmt(nearest.x)}: ${fmt(nearest.y)}`);
 });capture.addEventListener('pointerleave',()=>$('tooltip').style.display='none');
}
function selected(){return D.candidates[0];}
function hydro(){const c=selected(),year=$('year').value,res=$('resolution').value;let rows=D.days.map((d,i)=>({d,r:D.referenceDaily[i],s:c.daily[i]})).filter(x=>year==='all'||x.d.startsWith(year));
 if(res==='monthly'){const buckets={};rows.forEach(x=>{const k=x.d.slice(0,7);(buckets[k]??=[]).push(x);});rows=Object.entries(buckets).map(([d,a])=>({d:d+'-01',r:a.reduce((s,x)=>s+x.r,0)/a.length,s:a.reduce((s,x)=>s+x.s,0)/a.length}));}
 const points=k=>rows.map((v,i)=>({x:i,y:v[k],tip:`${v.d}${res==='monthly'?' · monthly mean':''}\nGRRR: ${fmt(v.r,1)} m³/s\nLISFLOOD: ${fmt(v.s,1)} m³/s`}));
 const indices=[...new Set(Array.from({length:6},(_,i)=>Math.round((rows.length-1)*i/5)))];
 chart('hydro',[{points:points('r'),color:teal},{points:points('s'),color:orange,width:1.7}],{ymin:0,ylabel:'Discharge (m³/s)',ticks:indices.map(i=>({x:i,label:rows[i].d.slice(0,7)}))});
}
function metricCards(id,c){
 const rows=[['KGE',c.kge,'Ideal 1'],['Correlation r',c.r,'Ideal 1'],['Mean ratio β',c.beta,'Ideal 1'],['CV ratio γ',c.gamma,'Ideal 1'],['Mean bias',fmt(c.biasPercent,1)+'%','(sim − ref) / ref'],['RMSE',fmt(c.rmse,1),'m³/s · ideal 0']];
 $(id).replaceChildren();rows.forEach(([label,v,hint])=>{const box=document.createElement('div');box.className='metric';const b=document.createElement('b');b.textContent=typeof v==='number'?fmt(v):v;const span=document.createElement('span');span.textContent=label;const sm=document.createElement('small');sm.textContent=hint;box.append(b,span,sm);$(id).append(box);});
}
function datedHydro(id,days,series,year='all',resolution='monthly'){
 let rows=days.map((date,i)=>({date,values:series.map(s=>s.values[i])})).filter(row=>year==='all'||row.date.startsWith(year));
 if(resolution==='monthly'){const groups={};rows.forEach(row=>(groups[row.date.slice(0,7)]??=[]).push(row));rows=Object.entries(groups).map(([date,a])=>({date:date+'-01',values:series.map((_,i)=>a.reduce((sum,row)=>sum+row.values[i],0)/a.length)}));}
 const points=i=>rows.map((row,x)=>({x,y:row.values[i],tip:row.date+(resolution==='monthly'?' · monthly mean':'')+'\n'+series.map((s,j)=>s.label+': '+fmt(row.values[j],1)+' m³/s').join('\n')}));
 const indices=[...new Set(Array.from({length:6},(_,i)=>Math.round((rows.length-1)*i/5)))];
 chart(id,series.map((s,i)=>({points:points(i),color:s.color,width:i===0?2:1.7})),{ymin:0,ylabel:'Discharge (m³/s)',ticks:indices.map(i=>({x:i,label:rows[i].date.slice(0,7)}))});
}
function previousHydro(){const p=D.previous;datedHydro('previousHydro',p.days,[{values:p.referenceDaily,label:'GRRR',color:teal},{values:p.daily,label:'Previous run',color:orange}],$('previousYear').value,$('previousResolution').value);}
function historicalComparison(){
 const p=D.previous,c=D.comparison,change=D.channelChange;
 $('previousHeadline').textContent=fmt(p.metrics.kge,4);
 $('previousDeficit').textContent=`Mean discharge ${fmt(p.metrics.meanSim,1)} m³/s vs GRRR ${fmt(p.metrics.meanRef,1)} m³/s — ${fmt(Math.abs(p.metrics.biasPercent),1)}% lower.`;
 $('previousOptimizer').textContent=`Archived optimizer maximum: ${fmt(p.optimizerMax,4)}. The saved selected simulation shown here recalculates to ${fmt(p.metrics.kge,4)}.`;
 metricCards('previousMetrics',p.metrics);
 $('previousYear').replaceChildren(new Option('All historical evaluation years','all'));[...new Set(p.days.map(d=>d.slice(0,4)))].forEach(y=>$('previousYear').add(new Option(y,y)));previousHydro();
 $('previousMaskCoverage').textContent=`${change.originalCells.toLocaleString()} / ${change.activeCells.toLocaleString()} cells · ${fmt(100*change.originalCells/change.activeCells,1)}% coverage`;
 $('currentMaskCoverage').textContent=`${change.activeCells.toLocaleString()} / ${change.activeCells.toLocaleString()} cells · 100% coverage`;
 $('channelOnlyTest').textContent=`At unchanged archived parameters and dates, correcting channel inputs changed KGE from ${fmt(change.pairedBaseline.kge,4)} to ${fmt(change.pairedCorrected.kge,4)}. Mean-flow ratio changed from ${fmt(change.pairedBaseline.beta)} to ${fmt(change.pairedCorrected.beta)}.`;
 $('comparisonRows').replaceChildren();
 const signed=(v,d=3)=>(v>=0?'+':'')+fmt(v,d);
 [['KGE','kge',4],['Correlation r','r',3],['Mean ratio β','beta',3],['CV ratio γ','gamma',3],['Mean bias (%)','biasPercent',1],['RMSE (m³/s)','rmse',1]].forEach(([label,key,digits])=>{
  const tr=document.createElement('tr');const delta=key==='biasPercent'?`Absolute bias ${signed(Math.abs(c.current[key])-Math.abs(c.previous[key]),1)} percentage points`:signed(c.current[key]-c.previous[key],digits);
  [label,fmt(c.previous[key],digits),fmt(c.current[key],digits),delta].forEach(v=>{const td=document.createElement('td');td.textContent=v;tr.append(td);});$('comparisonRows').append(tr);
 });
 datedHydro('comparisonHydro',c.days,[{values:c.referenceDaily,label:'GRRR',color:teal},{values:c.previousDaily,label:'Previous run',color:'#8a9290'},{values:c.currentDaily,label:'Current run',color:orange}]);
}
function componentBars(id,reference,simulation,label){
 const host=$(id);host.replaceChildren();const W=350,H=255,L=52,R=14,T=32,B=45,max=Math.max(reference,simulation)*1.25;
 const svg=el('svg',{viewBox:`0 0 ${W} ${H}`});host.append(svg);
 const Y=v=>H-B-v/max*(H-T-B);
 svg.append(el('text',{x:L,y:14},label));
 for(let i=0;i<=4;i++){const v=max*i/4;svg.append(el('line',{x1:L,x2:W-R,y1:Y(v),y2:Y(v),stroke:'#e5ebe5'}));svg.append(el('text',{x:L-8,y:Y(v)+4,'text-anchor':'end'},fmt(v,max>10?0:2)));}
 [[reference,'GRRR',teal,105],[simulation,'LISFLOOD',orange,250]].forEach(([v,name,color,x])=>{const bar=el('rect',{x:x-28,y:Y(v),width:56,height:H-B-Y(v),fill:color,rx:3});bar.append(el('title',{},`${name}: ${fmt(v,3)}`));svg.append(bar,el('text',{x,y:Y(v)-8,'text-anchor':'middle'},fmt(v,2)),el('text',{x,y:H-20,'text-anchor':'middle'},name));});
}
function kgeComponents(c){
 const stats=a=>{const mean=a.reduce((s,v)=>s+v,0)/a.length;const sd=Math.sqrt(a.reduce((s,v)=>s+(v-mean)**2,0)/a.length);return{mean,sd,cv:sd/mean};};
 const ref=stats(D.referenceDaily),sim=stats(c.daily);
 $('rValue').textContent=fmt(c.r);$('betaValue').textContent=fmt(c.beta);$('gammaValue').textContent=fmt(c.gamma);
 const points=c.daily.map((v,i)=>({x:(D.referenceDaily[i]-ref.mean)/ref.sd,y:(v-sim.mean)/sim.sd,tip:`${D.days[i]}\nGRRR: ${fmt(D.referenceDaily[i],1)} m³/s\nLISFLOOD: ${fmt(v,1)} m³/s`}));
 const lo=Math.floor(Math.min(...points.flatMap(p=>[p.x,p.y]))),hi=Math.ceil(Math.max(...points.flatMap(p=>[p.x,p.y])));
 chart('kgeCorrelation',[{points:[{x:lo,y:lo},{x:hi,y:hi}],color:'#9caaa2',dash:'5 5',noTip:true},{points,color:teal,line:false,dots:true,radius:1.5,opacity:.3}],{width:350,height:255,xmin:lo,xmax:hi,ymin:lo,ymax:hi,nearestXY:true,ylabel:'LISFLOOD · standardized',xlabel:'GRRR · standardized',ticks:[lo,0,hi].map(x=>({x,label:String(x)}))});
 componentBars('kgeMean',ref.mean,sim.mean,'Mean discharge (m³/s)');
 componentBars('kgeVariability',ref.cv,sim.cv,'CV · unitless');
 $('betaMeaning').textContent=`Mean flow is ${fmt(Math.abs((c.beta-1)*100),1)}% ${c.beta>=1?'higher':'lower'} than GRRR.`;
 $('gammaMeaning').textContent=`Relative variability is ${fmt(Math.abs((c.gamma-1)*100),1)}% ${c.gamma>=1?'higher':'lower'} than GRRR.`;
}
const kgeGuide={
 kge:'KGE combines correlation, mean-flow bias and relative variability into one score; 1 is ideal and scores can be negative.',
 r:'r measures how closely daily flows rise and fall together; 1 means perfect positive correlation.',
 beta:'β = simulated mean / reference mean; above 1 means excess average flow and below 1 means a deficit.',
 gamma:'γ = simulated CV / reference CV, where CV = standard deviation / mean; above 1 means greater relative variability.'
};
function kgeTrend(){
 const c=selected(),key=$('kgeMeasure').value;
 const stats=a=>{const mean=a.reduce((sum,v)=>sum+v,0)/a.length;return {mean,sd:Math.sqrt(a.reduce((sum,v)=>sum+(v-mean)**2,0)/a.length)};};
 const years=[...new Set(D.days.map(d=>d.slice(0,4)))];
 const points=years.map(year=>{
  const indices=D.days.flatMap((d,i)=>d.startsWith(year)?[i]:[]),ref=indices.map(i=>D.referenceDaily[i]),sim=indices.map(i=>c.daily[i]);
  const a=stats(ref),b=stats(sim),r=ref.reduce((sum,v,i)=>sum+(v-a.mean)*(sim[i]-b.mean),0)/(ref.length*a.sd*b.sd),beta=b.mean/a.mean,gamma=(b.sd/b.mean)/(a.sd/a.mean);
  const values={r,beta,gamma,kge:1-Math.hypot(r-1,beta-1,gamma-1)};
  return {x:Number(year),y:values[key],tip:`${year} · ${indices.length} daily pairs\n${key==='kge'?'KGE':key}: ${fmt(values[key],4)}\nIdeal: 1`};
 });
 $('kgeTrendExplain').textContent=kgeGuide[key];
 $('kgeTrendSummary').textContent=`Full 2006–2015 period · ${key==='kge'?'KGE':key}: ${fmt(c[key],4)} · ideal 1`;
 $('kgeTrend').setAttribute('aria-label',`Annual ${key} scores from daily discharge, 2006–2015`);
 chart('kgeTrend',[{points:[{x:points[0].x,y:1},{x:points.at(-1).x,y:1}],color:'#8a9290',dash:'5 5',noTip:true},{points,color:orange,dots:true,radius:4}],{ymin:Math.min(0,...points.map(p=>p.y))-.05,ymax:Math.max(1,...points.map(p=>p.y))+.08,ylabel:key==='kge'?'KGE':key,xlabel:'Calibration year',ticks:points.map(p=>({x:p.x,label:String(p.x)}))});
}
const parameterGuide={
 UpperZoneTimeConstant:{label:'Upper groundwater release',unit:'days',meaning:'How quickly the upper groundwater store feeds the river.',effect:'Higher → slower release; lower → faster response.'},
 LowerZoneTimeConstant:{label:'Slow groundwater release',unit:'days',meaning:'How slowly the lower groundwater store sustains river flow between rains.',effect:'Higher → slower drainage and longer-lasting flow.'},
 GwPercValue:{label:'Recharge to lower groundwater',unit:'mm/day',meaning:'Maximum daily transfer from upper to lower groundwater storage.',effect:'Higher → allows more water to move into the slower store.'},
 LZThreshold:{label:'Groundwater flow cutoff',unit:'mm',meaning:'Lower groundwater storage below which its flow to the river stops.',effect:'Higher → flow stops at a higher remaining storage.'},
 b_Xinanjiang:{label:'Soaking in vs. surface runoff',unit:'unitless',meaning:'Controls how soil wetness limits the water that can soak into the ground.',effect:'Higher → less infiltration and more surface runoff at the same wetness.'},
 PowerPrefFlow:{label:'Direct flow to groundwater',unit:'unitless',meaning:'Controls water bypassing the soil and reaching groundwater directly.',effect:'Higher → less bypass flow unless the soil is nearly saturated.'},
 CalChanMan1:{label:'River-channel resistance',unit:'multiplier',meaning:'Scales the riverbed roughness that resists water movement.',effect:'Higher → more resistance and slower routing; 1 keeps the base roughness.'}
};
function diagnostics(){const c=selected();
 const metrics=[['KGE',c.kge,'Ideal 1'],['Correlation r',c.r,'Ideal 1'],['Mean ratio β',c.beta,'Ideal 1'],['CV ratio γ',c.gamma,'Ideal 1'],['Mean bias',fmt(c.biasPercent,1)+'%','(sim − ref) / ref'],['RMSE',fmt(c.rmse,1),'m³/s · ideal 0']];
 $('metrics').replaceChildren();metrics.forEach(([label,v,hint])=>{const box=document.createElement('div');box.className='metric';const b=document.createElement('b');b.textContent=typeof v==='number'?fmt(v):v;const s=document.createElement('span');s.textContent=label;const sm=document.createElement('small');sm.textContent=hint;box.append(b,s,sm);$('metrics').append(box);});
 hydro();
 kgeComponents(c);
 kgeTrend();
 const max=Math.max(...D.referenceDaily,...c.daily)*1.04;
 chart('scatter',[{points:[{x:0,y:0},{x:max,y:max}],color:'#9caaa2',dash:'5 5',noTip:true},{points:c.daily.map((y,i)=>({x:D.referenceDaily[i],y,tip:`${D.days[i]}\nGRRR ${fmt(D.referenceDaily[i],1)} m³/s\nLISFLOOD ${fmt(y,1)} m³/s`})),color:teal,line:false,dots:true,radius:2,opacity:.35}],{xmin:0,ymin:0,xmax:max,ymax:max,nearestXY:true,ylabel:'LISFLOOD (m³/s)',xlabel:'GRRR reference (m³/s)',height:330});
 $('trialLabel').textContent=`Trial ${c.id} · KGE ${fmt(c.kge,4)}`;
 $('parameterRows').replaceChildren();D.parameters.forEach(p=>{const tr=document.createElement('tr'),value=c.parameters[p.ParameterName];const guide=parameterGuide[p.ParameterName],name=document.createElement('td');name.className='parameter-name';const title=document.createElement('strong'),code=document.createElement('small');title.textContent=guide?.label||p.ParameterName;code.textContent=p.ParameterName;name.append(title,code);tr.append(name);const description=document.createElement('td');description.className='parameter-description';const meaning=document.createElement('span'),effect=document.createElement('small');meaning.textContent=guide?.meaning||'Description not available for this parameter.';effect.textContent=guide?.effect||'';description.append(meaning,effect);tr.append(description);[guide?.unit||'—',`${p.MinValue} – ${p.MaxValue}`,p.DefaultValue,fmt(value,4)].forEach(v=>{const td=document.createElement('td');td.textContent=v;tr.append(td);});const td=document.createElement('td'),bar=document.createElement('div'),dot=document.createElement('i');bar.className='range';dot.style.left=(100*(value-p.MinValue)/(p.MaxValue-p.MinValue))+'%';bar.append(dot);td.append(bar);tr.append(td);$('parameterRows').append(tr);});
}
function render(){const best=D.candidates[0],last=Math.max(...D.history.map(x=>x.generation));
 historicalComparison();
 $('currentCandidate').textContent=`Best completed candidate · ${best.id}`;
 $('stamp').textContent='Snapshot · '+new Date(D.capturedAt).toLocaleString('en-IN',{timeZone:'Asia/Kolkata',dateStyle:'medium',timeStyle:'short'})+' IST';
 $('status').textContent=D.calibrationComplete?'CALIBRATION COMPLETE':'PRELIMINARY · SEARCH IN PROGRESS';$('headline').textContent=fmt(best.kge,4);
 $('improvement').textContent=`KGE ${fmt(D.comparison.previous.kge,4)} → ${fmt(D.comparison.current.kge,4)} (+${fmt(D.comparison.current.kge-D.comparison.previous.kge,4)}) over the shared dates.`;
 const progress=D.progress;
 let progressText=`${D.history.length} completed evaluations · latest completed candidate generation ${last}`;
 if(progress){
  progressText=`${D.history.length} completed evaluations · generation ${progress.currentGeneration}${D.calibrationComplete?' finished':' underway'}`;
  if(progress.elapsedHours!==null&&Number.isFinite(progress.elapsedHours)){const minutes=Math.floor(progress.elapsedHours*60);progressText+=` · runtime ${Math.floor(minutes/60)}h ${minutes%60}m at snapshot`;}
  if(progress.workers)progressText+=` · ${progress.workers} configured workers`;
 }
 $('progressText').textContent=progressText;
 $('year').replaceChildren(new Option('All calibration years','all'));[...new Set(D.days.map(d=>d.slice(0,4)))].forEach(y=>$('year').add(new Option(y,y)));
 const sorted=[...D.history].sort((a,b)=>a.generation-b.generation||a.run-b.run);let running=-Infinity;
 const count=g=>g===0?48:32;
 const pts=sorted.map(v=>({x:v.generation+(v.run-1)/count(v.generation)*.83,y:v.kge,tip:`Trial ${v.id}\nKGE ${fmt(v.kge,4)}`}));
 const line=pts.map(p=>({x:p.x,y:running=Math.max(running,p.y),tip:`Best so far ${fmt(running,4)}`}));
 chart('convergence',[{points:pts,color:'#90aaa1',line:false,dots:true},{points:line,color:teal,width:2.7}],{ylabel:'KGE',xlabel:'Generation',ymin:Math.min(...pts.map(p=>p.y))-.04,ymax:Math.max(...pts.map(p=>p.y))+.04,ticks:Array.from({length:last+1},(_,i)=>({x:i,label:String(i)}))});
 $('takeaway').textContent=`Compared on the same 1,278 daily dates, KGE increased from ${fmt(D.comparison.previous.kge,4)} in the previous run to ${fmt(D.comparison.current.kge,4)} in the revised run. The revised setup includes channel coverage, land-fraction, initialization and calibration changes. Current candidate ${best.id} has full 2006–2015 KGE ${fmt(best.kge,4)} after ${D.history.length} evaluations; held-out validation remains pending.`;
 $('components').textContent=`For the best candidate, correlation is ${fmt(best.r)}, mean discharge is ${fmt(Math.abs(best.biasPercent),1)}% ${best.biasPercent>=0?'higher':'lower'} than GRRR, and the relative-variability ratio is ${fmt(best.gamma)} (ideal 1).`;
 $('provenance').textContent=`Run: ${D.run}. Sources: archived selected streamflow CSV and front_history.csv; paired channel diagnostic manifest/results; current paramsHistory.csv, candidate dis.tss, XML, bounds and GRRR reference. The exporter verifies daily KGE against the optimizer score before saving.`;
 $('validationLabel').textContent=D.validation?'Held-out validation · results available':'Held-out validation · pending';
 if(D.validation){$('notice').textContent='Validation results are included in the downloadable snapshot; this view continues to reports calibration diagnostics.';}
 diagnostics();
}
$('kgeMeasure').addEventListener('change',kgeTrend);
$('previousYear').addEventListener('change',previousHydro);$('previousResolution').addEventListener('change',previousHydro);$('year').addEventListener('change',hydro);$('resolution').addEventListener('change',hydro);
$('present').addEventListener('click',()=>{document.body.classList.toggle('present');$('present').textContent=document.body.classList.contains('present')?'Exit presentation':'Present';});
$('print').addEventListener('click',()=>window.print());
$('import').addEventListener('change',async e=>{try{const next=JSON.parse(await e.target.files[0].text());if(next.basin!=='4120998630'||!next.history?.length||!next.candidates?.length||!next.previous?.days?.length||!next.comparison?.days?.length||!next.channelChange||!next.days?.length||next.referenceDaily?.length!==next.days.length||next.candidates.some(c=>c.daily?.length!==next.days.length))throw Error('Not a compatible calibration snapshot');D=next;render();$('notice').textContent='New snapshot loaded for this browser session. Hosted files and download links still refer to the published snapshot.';}catch(err){$('notice').textContent='Could not load snapshot: '+err.message;}});
render();
