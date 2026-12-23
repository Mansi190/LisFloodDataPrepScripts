'use strict';
let D;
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
function flowData(){
 return $('flowPeriod').value==='validation' ? D.validationFlow : {days:D.days,daily:selected().daily,referenceDaily:D.referenceDaily};
}
function flowYears(){
 $('year').replaceChildren(new Option('All years','all'));
 for(const year of new Set(flowData().days.map(d=>d.slice(0,4)))) $('year').add(new Option(year,year));
 hydro();
}
function hydro(){
 const flow=flowData();
 datedHydro('hydro',flow.days,[{values:flow.referenceDaily,label:'GRRR',color:teal},{values:flow.daily,label:'LISFLOOD',color:orange}],$('year').value,$('resolution').value);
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
 const p=D.previous,c=D.comparison;
 $('previousHeadline').textContent=fmt(p.metrics.kge,4);
 $('previousDeficit').textContent=`Mean discharge ${fmt(p.metrics.meanSim,1)} m³/s vs GRRR ${fmt(p.metrics.meanRef,1)} m³/s — ${fmt(Math.abs(p.metrics.biasPercent),1)}% lower.`;
 $('previousOptimizer').textContent=`Archived optimizer maximum: ${fmt(p.optimizerMax,4)}. The saved selected simulation shown here recalculates to ${fmt(p.metrics.kge,4)}.`;
 metricCards('previousMetrics',p.metrics);
 $('previousYear').replaceChildren(new Option('All historical evaluation years','all'));[...new Set(p.days.map(d=>d.slice(0,4)))].forEach(y=>$('previousYear').add(new Option(y,y)));previousHydro();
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
 $('kgeTrendSummary').textContent=`Full ${D.days[0]} to ${D.days.at(-1)} period · ${key==='kge'?'KGE':key}: ${fmt(c[key],4)} · ideal 1`;
 $('kgeTrend').setAttribute('aria-label',`Annual ${key} scores from daily discharge, ${D.days[0]} to ${D.days.at(-1)}`);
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
}
function parameters(c){
 $('trialLabel').textContent=`Trial ${c.id} · KGE ${fmt(c.kge,4)}`;
 $('parameterRows').replaceChildren();D.parameters.forEach(p=>{const tr=document.createElement('tr'),value=c.parameters[p.ParameterName];const guide=parameterGuide[p.ParameterName],name=document.createElement('td');name.className='parameter-name';const title=document.createElement('strong'),code=document.createElement('small');title.textContent=guide?.label||p.ParameterName;code.textContent=p.ParameterName;name.append(title,code);tr.append(name);const description=document.createElement('td');description.className='parameter-description';const meaning=document.createElement('span'),effect=document.createElement('small');meaning.textContent=guide?.meaning||'Description not available for this parameter.';effect.textContent=guide?.effect||'';description.append(meaning,effect);tr.append(description);[guide?.unit||'—',`${p.MinValue} – ${p.MaxValue}`,p.DefaultValue,fmt(value,4)].forEach(v=>{const td=document.createElement('td');td.textContent=v;tr.append(td);});const td=document.createElement('td'),bar=document.createElement('div'),dot=document.createElement('i');bar.className='range';dot.style.left=(100*(value-p.MinValue)/(p.MaxValue-p.MinValue))+'%';bar.append(dot);td.append(bar);tr.append(td);$('parameterRows').append(tr);});
}
const studyAreaByRun={
 regenerated_4120998630:'single',
 five_gauges_liscal_20261201:'nested',
 calibration_4061001260_2:'nested',
 calibration_4120998630_20261123_runtime2:'single',
 single_gauge_4120998630_20261012_v2:'reference',
 'original-mask-selected-run1':'reference',
};

function renderStudyArea(){
 const region=studyAreaByRun[D.run];
 const nested=region==='nested';
 const gauges=window.STUDY_AREA_GAUGES?.[nested?'nested':'single'];
 const selected=gauges?.find(outlet=>outlet.gauge===D.basin);
 const showMap=Boolean(region && selected);
 $('studyAreaMissing').hidden=showMap;
 $('studyAreaContent').hidden=!showMap;
 if(!showMap)return;

 const area=new Intl.NumberFormat('en-IN',{maximumFractionDigits:2});
 $('studyAreaTitle').textContent=nested?'Five-gauge calibration area':'Single-gauge calibration area';
 $('studyAreaConnections').hidden=!nested;
 $('studyAreaSource').textContent=region==='reference'
   ? 'Reference geography from the archived model grid for this gauge. This experiment’s exact model footprint is unverified.'
   : 'Drainage areas are calculated from the model drainage-direction grid.';
 const map=$('studyAreaMap');
 map.src=nested?'geography/nested.png':'geography/single.png';
 map.alt=nested?'Map of five numbered outlets, their drainage zones and the model river network'
   :'Map of gauge '+selected.gauge+', its upstream catchment and the model river network';
 const rows=$('studyAreaGauges');
 rows.replaceChildren();
 for(const outlet of gauges){
   const row=rows.insertRow();
   const marker=document.createElement('span');
   marker.className='study-area-marker';
   marker.style.backgroundColor=outlet.color;
   marker.textContent=outlet.number;
   row.insertCell().append(marker);
   const reach=row.insertCell();
   reach.textContent=outlet.gauge===D.basin?'hybas_'+outlet.gauge+' (selected)':'hybas_'+outlet.gauge;
   row.insertCell().textContent=area.format(outlet.area)+' km²';
 }
}

function formatCalibrationDuration(minutes){
 if(!Number.isFinite(minutes) || minutes<0)return '—';
 if(minutes<1)return '<1 min';
 const total=Math.round(minutes);
 return [Math.floor(total/1440) && Math.floor(total/1440)+' d',
         Math.floor(total%1440/60) && Math.floor(total%1440/60)+' h',
         (total%60 || total<60) && total%60+' min'].filter(Boolean).join(' ');
}

async function renderCalibrationSummary(){
 const snapshot=D;
 const nested=studyAreaByRun[D.run]==='nested';
 const summaries=window.CALIBRATION_SUMMARIES?.[D.run];
 const gauges=window.STUDY_AREA_GAUGES?.[nested?'nested':'single'];
 const entries=activeEntry.path && nested ? catalog.filter(entry=>entry.run===D.run) : [activeEntry];
 const rows=$('calibrationSummaryRows');
 rows.replaceChildren();
 let note='Calibration time is elapsed wall-clock time. Median trial time is estimated from the trial configuration and discharge file timestamps. Trials may run in parallel. A dash indicates unavailable data.';
 if(nested)note+=' Locally calibrated area excludes the catchments of upstream gauges.';
 if(studyAreaByRun[D.run]==='reference')note+=' The exact model footprint is unverified for this experiment.';
 $('calibrationSummaryNote').textContent=note;
 const stationFor=entry=>gauges?.find(gauge=>gauge.gauge===entry.gauge);
 if(nested)entries.sort((a,b)=>[4,3,2,1,5].indexOf(stationFor(a)?.number)-[4,3,2,1,5].indexOf(stationFor(b)?.number));
 const snapshots=await Promise.allSettled(entries.map(entry=>entry===activeEntry ? snapshot : loadSnapshot(entry)));
 if(D!==snapshot)return;
 for(const [index,entry] of entries.entries()){
   const data=snapshots[index].value;
   const station=stationFor(entry);
   const archived=summaries?.[entry.gauge];
   // A refreshed single-gauge snapshot may have more trials than the summary.
   const report=!nested && archived?.trials < data?.history.length ? undefined : archived;
   const timing=data?.timing || entry.timing;
   const workflow=data?.progress;
   const preflight=timing?.interval?.includes('preflight failure');
   const complete=data?.calibrationComplete || workflow?.reportedStatus==='completed' ||
     Number.isFinite(timing?.seconds) && !preflight;
   const status=report?.status || (preflight ? 'Preflight failed' : complete ? 'Complete' :
     workflow?.reportedStatus==='running' ? `Generation ${workflow.currentGeneration} in progress` :
     data?.history.length ? 'Scored trials archived' : 'Status unavailable');
   const loggedMinutes=Number.isFinite(timing?.seconds) ? timing.seconds/60 : workflow?.elapsedHours*60;
   const estimatedSpan=!Number.isFinite(loggedMinutes) && Number.isFinite(report?.recordedSpanMinutes);
   const elapsed=formatCalibrationDuration(estimatedSpan ? report.recordedSpanMinutes : loggedMinutes);
   const duration=estimatedSpan ? elapsed+' (recorded span)' : preflight ? elapsed+' (preflight)' :
     !complete && elapsed!=='—' ? elapsed+' at capture' : elapsed;
   const area=nested ? station?.localArea : data?.areaKm2;
   const archivedCount=data?.history.length;
   if(report?.trials!==undefined && archivedCount!==undefined && report.trials!==archivedCount &&
      !$('calibrationSummaryNote').textContent.includes('older snapshot')){
     $('calibrationSummaryNote').append(' Some fit charts use an older snapshot than the optimizer logs shown here.');
   }
   const count=report?.trials ?? (archivedCount===0 && data?.candidates.length ? undefined : archivedCount);
   const kge=report?.kge ?? data?.candidates[0]?.kge;
   const row=rows.insertRow();
   const values=[nested ? station?.number ?? '—' : '1',entry.gauge ?? snapshot.basin,
                      Number.isFinite(area) ? area.toLocaleString('en-IN',{minimumFractionDigits:2, maximumFractionDigits:2}) : '—',
                      status,duration,formatCalibrationDuration(report?.medianMinutes),
                      timing?.workers ?? workflow?.workers ?? report?.workers ?? '—',count ?? '—',Number.isFinite(kge) ? fmt(kge,4) : '—'];
   for(const value of values)row.insertCell().textContent=value;
   if(report?.timedTrials)row.cells[5].title='Estimated from '+report.timedTrials+' trials with matching timestamps';
 }
}
function render(){const best=D.candidates[0],last=Math.max(...D.history.map(x=>x.generation));
 const available = Boolean(D.days?.length);
 renderCalibrationSummary();
 renderStudyArea();
 const entry = activeEntry;
 const interim=D.calibrationComplete===false && D.progress?.reportedStatus==='running';
 const captured=new Date(D.capturedAt).toLocaleString('en-IN',{timeZone:'Asia/Kolkata',dateStyle:'medium',timeStyle:'short'})+' IST';
 document.querySelector('.hero .overline').textContent=interim?'Interim snapshot · '+captured:'Calibration experiment';
 document.querySelector('.scores span').textContent=interim?'Best calibration KGE so far':'Calibration KGE';
 document.querySelector('.hero .lead').textContent=entry.title;
 document.querySelector('.hero-meta').textContent=[entry.date, D.reference, 'Gauge '+D.basin, D.areaKm2 && D.areaKm2.toLocaleString()+' km²'].filter(Boolean).join(' · ');
 $('historicalNotes').hidden=!D.historicalNotes;
 if(entry.path && D.historicalNotes && D.previous && D.comparison){
   historicalComparison();
   $('improvement').textContent='Shared-period KGE · '+fmt(D.comparison.previous.kge,4)+' → '+fmt(D.comparison.current.kge,4);
 } else if(D.historicalNotes) $('historicalNotes').hidden=true;
 for(const [section,notice] of [['overview','flowMissing'],['diagnostics','fitMissing']]){
   $(notice).hidden=available;
   const startupFailed=window.CALIBRATION_SUMMARIES?.[D.run]?.[D.basin]?.status==='Optimizer startup failed';
   $(notice).textContent=startupFailed
     ? 'The model passed preflight, but the optimizer failed during startup before scoring any trials. Fit results are unavailable.'
     : best?'No verified daily discharge series is archived for this gauge.':'No scored candidate is archived for this gauge.';
   for(const child of $(section).children) if(child.tagName!=='H2' && child.id!==notice) child.hidden=!available;
 }
 $('methodNotes').textContent=D.methodNotes||'';
 $('provenance').textContent=D.provenance||D.run;
 $('mapBody').hidden=!D.maps?.length || !entry.path;
 $('mapStatus').textContent=$('mapBody').hidden?'No parameter maps archived for this experiment and gauge.':('Gauge '+D.basin+' · Trial '+best.id+' · Calibration KGE '+fmt(best.kge,4));
 if(!$('mapBody').hidden){
   $('glofasParameter').replaceChildren(...D.maps.map(name=>new Option(parameterGuide[name]?.label ? parameterGuide[name].label+' ('+name+')' : name,name)));
   $('glofasParameter').value=D.maps[0];
   $('glofasParameter').dispatchEvent(new Event('change'));
 }
 renderDownloads();
 prepareComparison();
 $('currentCandidate').textContent=best ? (interim?'Best trial so far · ':'Selected simulation · ')+best.id : 'No scored candidate';
 $('stamp').textContent=D.run+' · Snapshot · '+captured;
 $('headline').textContent=best?fmt(best.kge,4):'—';
 const validation=D.validation;
 const years=period=>D.dates[period]?.map(day=>day.slice(0,4)).join('–')||'';
 $('fitPeriod').textContent=years('calibration');
 const pending=!validation && D.validationStatus==='Pending';
 const testLabel=validation?'Held out':D.validationStatus||'No archived result';
 $('testPeriod').textContent=pending?years('validation'):[years('validation'),testLabel].filter(Boolean).join(' · ');
 $('validationScore').textContent=validation?fmt(validation.kge_components[0],4):(pending?'Pending':'—');
 const validationBias=validation ? 100*(validation.kge_components[2]-1) : null;
 const rows=available?[['Calibration',D.days.length,best.kge,best.r,best.biasPercent,best.gamma]]:[];
 if(validation){
  const [kge,r,,gamma]=validation.kge_components;
  rows.push(['Held-out validation',validation.days,kge,r,validationBias,gamma]);
 }
 $('periodRows').replaceChildren();
 for(const [period,n,kge,r,bias,gamma] of rows){
  const tr=$('periodRows').insertRow();
  for(const value of [period,n.toLocaleString(),fmt(kge,4),fmt(r),`${bias>=0?'+':''}${fmt(bias,1)}%`,fmt(gamma)]) tr.insertCell().textContent=value;
 }
 $('flowPeriod').replaceChildren(new Option('Calibration','calibration'));
 if(D.validationFlow){
  $('flowPeriod').add(new Option('Held-out validation','validation'));
  $('flowPeriod').value='validation';
 }
 if(available){flowYears();diagnostics();}
 const haveParameters=Boolean(D.parameters?.length && best?.parameters);
 $('parameters').querySelector('.panel').hidden=!haveParameters;
 if(haveParameters) parameters(best);
 else $('trialLabel').textContent='Selected parameter values are unavailable.';
 $('progress').querySelector('.panel').hidden=!D.history.length;
 if(!D.history.length){
   $('progressText').textContent='No candidate history archived for this gauge.';
   return;
 }
 const progress=D.progress;
 let progressText=`${D.history.length} completed evaluations · latest completed candidate generation ${last}`;
 if(progress){
  progressText=`${D.history.length} completed evaluations · generation ${progress.currentGeneration}${D.calibrationComplete?' finished':' underway'}`;
  if(Number.isFinite(progress.elapsedHours))progressText+=' · runtime '+formatCalibrationDuration(progress.elapsedHours*60)+' at snapshot';
  if(progress.workers)progressText+=` · ${progress.workers} configured workers`;
 }
 $('progressText').textContent=progressText;
 const sorted=[...D.history].sort((a,b)=>a.generation-b.generation||a.run-b.run);let running=-Infinity;
 const sizes=new Map();
 for(const v of sorted) sizes.set(v.generation, Math.max(sizes.get(v.generation)||1,v.run));
 const pts=sorted.map(v=>({x:v.generation+(v.run-1)/sizes.get(v.generation)*.83,y:v.kge,tip:`Trial ${v.id}\nKGE ${fmt(v.kge,4)}`}));
 const line=pts.map(p=>({x:p.x,y:running=Math.max(running,p.y),tip:`Best so far ${fmt(running,4)}`}));
 chart('convergence',[{points:pts,color:'#90aaa1',line:false,dots:true},{points:line,color:teal,width:2.7}],{ylabel:'KGE',xlabel:'Generation',ymin:Math.min(...pts.map(p=>p.y))-.04,ymax:Math.max(...pts.map(p=>p.y))+.04,ticks:Array.from({length:last+1},(_,i)=>({x:i,label:String(i)}))});
}
function showView(){
 const links=[...document.querySelectorAll('.views a')];
 const active=links.find(link=>link.hash===location.hash)||links[0];
 for(const link of links){
  const current=link===active;
  document.querySelector(link.hash).hidden=!current;
  if(current) link.setAttribute('aria-current','page');
  else link.removeAttribute('aria-current');
 }
}
$('glofasParameter').addEventListener('change', event => {
 const option = event.target.selectedOptions[0];
 const path = activeEntry.path+'/glofas/' + option.value + '.png';
 $('glofasMap').alt = option.text + ': fitted value, GloFAS v5 values and their difference across the catchment.';
 $('glofasMap').src = path;
 $('glofasFull').href = path;
});
window.addEventListener('hashchange',showView);
showView();
$('flowPeriod').addEventListener('change',flowYears);
$('kgeMeasure').addEventListener('change',kgeTrend);
$('previousYear').addEventListener('change',previousHydro);$('previousResolution').addEventListener('change',previousHydro);$('year').addEventListener('change',hydro);$('resolution').addEventListener('change',hydro);
$('present').addEventListener('click',()=>{document.body.classList.toggle('present');$('present').textContent=document.body.classList.contains('present')?'Exit presentation':'Present';});
$('print').addEventListener('click',()=>window.print());
const catalog=window.CALIBRATION_CATALOG;
const scripts=new Map(), snapshots=new Map();
const query=new URLSearchParams(location.search);
let activeEntry, comparisonRequest=0;
const key=e=>e.run+'/'+e.gauge;
const displayName=e=>e.date+' · '+e.title;
window.receiveCalibration=data=>snapshots.set(key({run:data.run,gauge:data.basin}),data);
function loadSnapshot(entry){
 const id=key(entry);
 if(snapshots.has(id)) return Promise.resolve(snapshots.get(id));
 if(!scripts.has(id)){
   const script=document.createElement('script');
   scripts.set(id,new Promise((resolve,reject)=>{
     script.onload=()=>snapshots.has(id)?resolve(snapshots.get(id)):reject(Error('Snapshot identity mismatch'));
     script.onerror=()=>{scripts.delete(id);reject(Error('Could not open '+entry.path));};
   }));
   script.src=entry.path+'/data.js';
   document.head.append(script);
 }
 return scripts.get(id);
}
function navigate(run,gauge){
 const url=new URL(location.href);
 url.searchParams.set('run',run);
 url.searchParams.set('gauge',gauge);
 url.searchParams.delete('compare');
 location.assign(url.href);
}
function renderDownloads(){
 const names={'snapshot.json':'Snapshot','daily_comparison.csv':'Calibration daily data','candidate_history.csv':'Candidate history','previous_current_comparison.csv':'Archived baseline comparison'};
 const host=$('downloadLinks');
 host.replaceChildren();
 for(const file of activeEntry.path?(D.downloads||[]):['snapshot.json']){
   const a=document.createElement('a');
   a.textContent=(names[file]||file)+' ↓';
   a.download=file;
   a.href=activeEntry.path?activeEntry.path+'/'+file:URL.createObjectURL(new Blob([JSON.stringify(D)],{type:'application/json'}));
   host.append(a);
 }
}
function prepareComparison(){
 const select=$('compare');
 select.replaceChildren(new Option('Select an experiment',''));
 for(const entry of catalog){
   if(entry.run!==D.run && entry.gauge===D.basin && entry.flow && D.days.length){
     select.add(new Option(displayName(entry),entry.run));
   }
 }
 select.disabled=select.length===1;
 select.value=query.get('compare')||'';
 compareRuns();
}
function pairMetrics(sim,ref){
 const mean=a=>a.reduce((s,x)=>s+x,0)/a.length;
 const a=mean(sim),b=mean(ref);
 let xx=0,yy=0,xy=0,se=0;
 sim.forEach((x,i)=>{
   const dx=x-a,dy=ref[i]-b;
   xx+=dx*dx;yy+=dy*dy;xy+=dx*dy;se+=(x-ref[i])**2;
 });
 const r=xy/Math.sqrt(xx*yy), beta=a/b, gamma=Math.sqrt(xx/yy)/beta;
 return [1-Math.hypot(r-1,beta-1,gamma-1),r,beta,gamma,100*(beta-1),Math.sqrt(se/sim.length)];
}
async function compareRuns(){
 const request=++comparisonRequest;
 $('pairResults').hidden=true;
 const status=$('comparisonStatus');
 const other=catalog.find(e=>e.run===$('compare').value && e.gauge===D.basin);
 if(!other){status.textContent=$('compare').disabled?'No other archived daily series is available for comparison at this gauge.':'Choose an experiment to compare calibration discharge on shared dates.';return;}
 status.textContent='Loading comparison…';
 try{
   const previous=await loadSnapshot(other);
   if(request!==comparisonRequest)return;
   if(previous.reference!==D.reference){status.textContent='These experiments use different discharge references.';return;}
   const indices=new Map(previous.days.map((date,i)=>[date,i]));
   const days=[], ref=[], selectedFlow=[], otherFlow=[];
   for(const [i,day] of D.days.entries()){
     const j=indices.get(day);
     if(j===undefined)continue;
     if(Math.abs(previous.referenceDaily[j]-D.referenceDaily[i])>0.00001){
       status.textContent='The reference discharge values differ on shared dates. A paired comparison is unavailable.';return;
     }
     days.push(day);ref.push(D.referenceDaily[i]);selectedFlow.push(selected().daily[i]);otherFlow.push(previous.candidates[0].daily[j]);
   }
   if(days.length<2){status.textContent='Too few shared calibration dates for a comparison.';return;}
   status.textContent=days.length.toLocaleString()+' shared daily pairs · '+days[0]+' to '+days.at(-1)+' · '+D.reference+' · Gauge '+D.basin;
   $('selectedLabel').textContent=activeEntry.title;
   $('otherLabel').textContent=other.title;
   const a=pairMetrics(otherFlow,ref), b=pairMetrics(selectedFlow,ref);
   $('pairRows').replaceChildren();
   ['KGE','Correlation r','Mean ratio β','CV ratio γ','Mean bias (%)','RMSE (m³/s)'].forEach((label,i)=>{
     const row=$('pairRows').insertRow();
     for(const v of [label,a[i],b[i]])row.insertCell().textContent=typeof v==='string'?v:Number.isFinite(v)?fmt(v,4):'Undefined';
   });
   $('pairResults').hidden=false;
   datedHydro('pairHydro',days,[{values:ref,label:'Reference',color:teal},{values:otherFlow,label:other.title,color:'#8a9290'},{values:selectedFlow,label:activeEntry.title,color:orange}]);
 }catch(error){if(request===comparisonRequest)status.textContent=error.message;}
}
$('compare').addEventListener('change',()=>{
 const url=new URL(location.href);
 if($('compare').value)url.searchParams.set('compare',$('compare').value);
 else url.searchParams.delete('compare');
 if(activeEntry.path){
   url.searchParams.set('run',D.run);url.searchParams.set('gauge',D.basin);
   window.history.replaceState(null,'',url);
 }
 compareRuns();
});
$('experiment').addEventListener('change',()=>{
 const entries=catalog.filter(e=>e.run===$('experiment').value);
 if(!entries.length)return;
 navigate(entries[0].run,(entries.find(e=>e.gauge===D?.basin)||entries[0]).gauge);
});
$('gauge').addEventListener('change',()=>navigate(activeEntry.run,$('gauge').value));
$('import').addEventListener('change',async event=>{
 try{
   const next=JSON.parse(await event.target.files[0].text());
   if(!next.run||!next.basin||!next.dates?.calibration||!Array.isArray(next.history)||!Array.isArray(next.candidates)||!Array.isArray(next.days)||
      (next.days.length && (next.days.length!==next.referenceDaily?.length||next.days.length!==next.candidates[0]?.daily?.length))) throw Error('Incompatible calibration snapshot');
   activeEntry={run:next.run,gauge:next.basin,title:next.run,date:'Imported snapshot'};
   D=next;
   $('experiment').add(new Option(next.run+' · imported','',true,true));
   $('gaugeLabel').hidden=true;
   render();
   $('notice').textContent='Showing the imported snapshot for this session.';
 }catch(error){$('notice').textContent=error.message;}
});
async function startDashboard(){
 const names=new Set();
 for(const e of catalog){
   if(!names.has(e.run))$('experiment').add(new Option(displayName(e),e.run));
   names.add(e.run);
 }
 const run=query.get('run')||catalog[0]?.run;
 const entries=catalog.filter(e=>e.run===run);
 activeEntry=query.has('gauge')?entries.find(e=>e.gauge===query.get('gauge')):entries[0];
 if(!activeEntry)throw Error('Experiment or gauge unavailable. Open index.html to view the latest results.');
 $('experiment').value=run;
 const outlets=studyAreaByRun[run]==='nested' ? window.STUDY_AREA_GAUGES?.nested : undefined;
 for(const entry of entries){
   const outlet=outlets?.find(outlet=>outlet.gauge===entry.gauge);
   const label=outlet ? 'Station '+outlet.number+' · '+entry.gauge : entry.gauge;
   $('gauge').add(new Option(label,entry.gauge));
 }
 $('gauge').value=activeEntry.gauge;
 $('gaugeLabel').hidden=entries.length===1;
 D=await loadSnapshot(activeEntry);
 render();
}
startDashboard().catch(error=>{$('loadStatus').textContent=error.message;});
