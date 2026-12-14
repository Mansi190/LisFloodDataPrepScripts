/* Offline literature explorer. No network requests or simulation processes. */
(() => {
  'use strict';
  const D = window.RESEARCH_DATA;
  const $ = id => document.getElementById(id);
  const esc = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const number = (value, digits = 5) => Number(value).toLocaleString('en-US', {maximumFractionDigits:digits});
  const study = id => D.studies.find(s => s.study_id === id);
  const categories = {same:'Same quantity after conversion',conditional:'Conditional process analogy',different:'Different quantity / process'};
  const geoNames = {same:'Same river',adjacent:'Adjoining tributary',system:'Same river system',nearby:'Nearby basin',broader:'Broader region'};
  const link = (url, text) => `<a href="${esc(url)}" target="_blank" rel="noopener noreferrer">${esc(text)} ↗</a>`;
  let parameter = D.own[0].key, selectedStudy = 'S01', nClass = 0, curveIndex = 0, horizon = 30;
  const roughClasses = [...new Map(D.roughness.map(r => [r.our_base_n,r])).values()];
  const badge = (kind, text) => `<span class="badge ${kind}">${esc(text || categories[kind])}</span>`;
  const openStudyButton = (id, text) => `<button type="button" class="study-link" data-study="${esc(id)}">${esc(text)}</button>`;

  function tab(name, focus = false) {
    document.querySelectorAll('[data-tab]').forEach(b => {
      if (b.dataset.tab === name) b.setAttribute('aria-current','page'); else b.removeAttribute('aria-current');
    });
    ['compare','studies','dictionary'].forEach(v => $(v+'-view').hidden = v !== name);
    if (focus) $(name+'-view').scrollIntoView({behavior:'smooth',block:'start'});
    const hash = name === 'studies' ? '#study='+selectedStudy : '#'+name;
    history.replaceState(null,'',hash);
  }

  function evidenceTable(rows, full = false) {
    if (!rows.length) return '<p class="empty">No fitted values were recovered for this study. See the access note above.</p>';
    return `<div class="table-scroll"><table><thead><tr><th>${full ? 'Reported parameter':'Study / reported parameter'}</th><th>Value as reported</th><th>Full name & model role</th><th>Comparison with ours</th></tr></thead><tbody>${rows.map(r => {
      const s=study(r.study_id);
      return `<tr><td>${full ? '' : openStudyButton(s.study_id,s.citation)+'<p>'+esc(r.scenario)+'</p>'}<code>${esc(r.parameter)}</code><p>${link(r.source_url,r.source_locator)}</p></td><td><span class="raw-number">${esc(r.reported_value)}</span><p>${esc(r.units)}</p><p>${esc(r.interpretation)}</p></td><td><strong>${esc(r.full_name)}</strong><p>${esc(r.meaning)}</p>${r.notes ? '<p class="row-note">'+esc(r.notes)+'</p>':''}</td><td>${badge(r.comparison)}<p>${esc(r.reason)}</p>${r.related_ours.length ? '<p class="code">Related: '+r.related_ours.map(esc).join(', ')+'</p>':''}</td></tr>`;
    }).join('')}</tbody></table></div>`;
  }

  function renderParameter() {
    $('parameter-nav').innerHTML = D.own.map(p => `<button type="button" data-parameter="${p.key}" aria-pressed="${parameter===p.key}"><strong>${esc(p.label)}</strong><small>${esc(p.key)}</small></button>`).join('');
    const p=D.own.find(p=>p.key===parameter);
    $('parameter-summary').innerHTML = `<div class="parameter-title"><div>${badge(p.comparison,p.status)}<h2>${esc(p.full_name)}</h2><span class="code">LISFLOOD · ${esc(p.key)}</span></div><div class="own-value"><b>${number(p.value)}</b><span>our selected value · ${esc(p.unit)}</span></div></div><p style="margin-top:18px">${esc(p.meaning)}</p><div class="formula">${esc(p.equation)}</div><p class="verdict">${esc(p.verdict)}</p>`;
    const rows=D.rows.filter(r=>r.related_ours.includes(parameter));
    if (parameter==='CalChanMan1') renderRoughness();
    else if (parameter.includes('TimeConstant')) renderRecession();
    else {
      $('comparison-visual').innerHTML = `<article class="panel"><h3>Related literature values describe different quantities</h3><div class="process-pair"><div><span class="eyebrow">OUR FITTED QUANTITY</span><h3>${esc(p.full_name)}</h3><p>${esc(p.meaning)}</p></div><div><span class="eyebrow">WHAT THE PAPERS SUPPLY</span><h3>Related process settings</h3><p>${esc(p.verdict)}</p></div></div><p class="chart-note">The values below are retained for inspection. A numerical difference or “closeness” score would imply an equivalence that has not been established.</p></article>`;
    }
    $('parameter-evidence').innerHTML = `<article class="panel"><h3>Inspect the original parameter values</h3><p class="small">${rows.length} related parameter / scenario entries. Study, unit, model process and adjustment convention remain visible.</p>${evidenceTable(rows)}</article>`;
  }

  function renderRoughness() {
    const own=Number(roughClasses[nClass].our_effective_n);
    const points=D.roughness.filter(r=>Number(r.our_base_n)===Number(roughClasses[nClass].our_base_n));
    const lo=Math.min(...roughClasses.map(r=>Number(r.our_effective_n))), hi=Math.max(...roughClasses.map(r=>Number(r.our_effective_n)));
    const pos=n=>100*n/.20;
    $('comparison-visual').innerHTML = `<article class="panel"><div class="chart-heading"><div><h3>Published channel roughness vs our routing map</h3><p class="small">Choose a map class to see the actual numerical difference.</p></div><label>Our map class<select id="roughness-class">${roughClasses.map((r,i)=>`<option value="${i}" ${i===nClass?'selected':''}>${i===0?'Outlet class':'Map class '+(i+1)} · n ${number(r.our_effective_n)} · ${Number(r.our_cells).toLocaleString()} cells</option>`).join('')}</select></label></div><div class="chart-legend"><span><i class="sample paper"></i>Published channel n</span><span><i class="sample range"></i>Our spatial range</span><span><i class="sample"></i>Selected class: ${number(own)}</span></div><div class="n-axis"><span>Study / basin</span><div class="n-ticks"><span>0</span><span>0.05</span><span>0.10</span><span>0.15</span><span>0.20</span></div><span style="text-align:right">Ours vs paper</span></div>${points.map(r=>{
      const s=study(r.study_id),lit=Number(r.literature_n),delta=Number(r.difference_percent);
      return `<div class="n-row"><div>${openStudyButton(s.study_id,s.citation)}<small>${esc(r.scenario)} · n ${number(lit)}</small></div><div class="n-track" role="img" aria-label="${esc(r.scenario)}: published n ${lit}; our selected n ${own}; difference ${delta.toFixed(1)} percent"><span class="n-band" style="left:${pos(lo)}%;width:${pos(hi-lo)}%"></span><span class="n-own" style="left:${pos(own)}%"></span><span class="n-dot" style="left:${pos(lit)}%" title="${esc(s.citation)}: n ${lit}"></span></div><div class="delta">${delta>0?'+':''}${delta.toFixed(1)}%<small>${delta<0?'ours lower':'ours higher'}</small></div></div>`;
    }).join('')}<p class="chart-note">Difference = (our class n − published n) / published n × 100. The shaded band shows spatial variation, not uncertainty. The nearest class to Sankh’s n = 0.04 contains only 472 of 53,654 active routing cells; it does not represent the whole network. Click a study to inspect its area and source.</p></article>`;
    $('roughness-class').addEventListener('change',e=>{nClass=Number(e.target.value);renderRoughness();});
  }

  function renderRecession() {
    const usable=D.recession.filter(r=>Number(r.reported_alpha_per_day)>0);
    const r=usable[curveIndex],s=study(r.study_id),alpha=Number(r.reported_alpha_per_day);
    const width=760,height=220,left=42,right=18,top=16,bottom=34;
    const X=t=>left+t/horizon*(width-left-right),Y=q=>top+(1-q)*(height-top-bottom);
    const path=fn=>Array.from({length:241},(_,i)=>{const t=horizon*i/240;return `${i?'L':'M'}${X(t).toFixed(2)},${Y(fn(t)).toFixed(2)}`;}).join(' ');
    const curve=(fn,color)=>`<path d="${path(fn)}" fill="none" stroke="${color}" stroke-width="2.5"/>`;
    let svg=`<svg class="svg-chart" viewBox="0 0 ${width} ${height}" role="img" aria-label="Hypothetical no-recharge discharge decay for our upper and lower reservoirs and the selected published SWAT recession rate">`;
    for(const q of [0,.25,.5,.75,1]) svg+=`<line x1="${left}" x2="${width-right}" y1="${Y(q)}" y2="${Y(q)}" stroke="#e4e9e4"/><text x="${left-8}" y="${Y(q)+4}" text-anchor="end" font-size="10" fill="#647471">${q*100}%</text>`;
    for(const t of [0,horizon/4,horizon/2,horizon*.75,horizon]) svg+=`<text x="${X(t)}" y="${height-12}" text-anchor="middle" font-size="10" fill="#647471">${number(t,1)} d</text>`;
    svg+=curve(t=>Math.pow(1-1/40,t),'#126e66')+curve(t=>Math.pow(1-1/697.8022615383937,t),'#334f8e')+curve(t=>Math.exp(-alpha*t),'#a24f3b')+'</svg>';
    $('comparison-visual').innerHTML=`<article class="panel"><div class="chart-heading"><div><h3>Compare idealized drainage response</h3><p class="small">Hypothetical no-recharge curves. These are not observed river hydrographs.</p></div><label>Time window<select id="curve-horizon"><option value="30" ${horizon===30?'selected':''}>30 days</option><option value="730" ${horizon===730?'selected':''}>730 days</option></select></label></div><label class="small">Published SWAT coefficient<select id="curve-paper">${usable.map((v,i)=>`<option value="${i}" ${i===curveIndex?'selected':''}>${esc(study(v.study_id).citation)} · ${esc(v.scenario)} · ${esc(v.parameter)} = ${v.reported_alpha_per_day} /day</option>`).join('')}</select></label><div class="chart-legend"><span><i class="sample fast"></i>Our upper store</span><span><i class="sample slow"></i>Our lower store</span><span><i class="sample paper"></i>Selected SWAT store</span></div>${svg}<div class="curve-value"><span>Our upper half-life: <strong>27.38 d</strong></span><span>Our lower half-life: <strong>483.33 d</strong></span><span>Selected paper: <strong>${number(r.idealized_half_life_days,2)} d</strong></span></div><p class="chart-note">Each curve starts at 100% discharge. Ours: Q/Q₀ = (1 − 1/T)<sup>t</sup>; SWAT: Q/Q₀ = exp(−αt). Replenishment, storage thresholds and interactions are excluded. Different model compartments make this a conditional analogy. The Sankh coefficient is printed as zero, so no finite half-life is inferred from it. ${link(s.source_url,s.citation)}</p></article>`;
    $('curve-horizon').addEventListener('change',e=>{horizon=Number(e.target.value);renderRecession();});
    $('curve-paper').addEventListener('change',e=>{curveIndex=Number(e.target.value);renderRecession();});
  }

  function renderStudies() {
    const query=$('study-search').value.trim().toLowerCase(),geo=$('geo-filter').value,ev=$('evidence-filter').value;
    const results=D.studies.filter(s=>{
      const hasValues=D.rows.some(r=>r.study_id===s.study_id);
      return (geo==='all'||s.geography.tier===geo) && (ev==='all'||(ev==='values'?hasValues:!hasValues)) && `${s.citation} ${s.title} ${s.basin} ${s.model} ${s.geography.place}`.toLowerCase().includes(query);
    });
    if(!results.some(s=>s.study_id===selectedStudy)&&results.length)selectedStudy=results[0].study_id;
    $('study-count').textContent=`${results.length} of ${D.studies.length} studies shown`;
    $('study-list').innerHTML=results.map(s=>`<button type="button" class="study-card" data-select-study="${s.study_id}" aria-pressed="${selectedStudy===s.study_id}">${badge('geo',geoNames[s.geography.tier])}<strong>${esc(s.citation)}</strong><span>${esc(s.geography.place)}</span><small>${esc(s.model)} · ${esc(s.publication_type)}<br>${D.rows.some(r=>r.study_id===s.study_id)?'Numerical settings extracted':'No fitted vector recovered'}</small></button>`).join('')||'<p class="empty">No studies match these filters. Reset to see the full inventory.</p>';
    if(!results.length){$('study-detail').innerHTML='<h3>No matching study</h3><p>Adjust your filters or select Reset.</p>';return;}
    renderStudyDetail();
  }

  function renderStudyDetail() {
    const s=study(selectedStudy),g=s.geography,rows=D.rows.filter(r=>r.study_id===s.study_id);
    const area=g.area_km2,max=Math.max(area||0,D.area_km2);
    const bars=area ? `<div class="area-bars"><div class="area-row"><span>Our domain</span><div class="area-bar"><i style="width:${100*D.area_km2/max}%"></i></div><b>${number(D.area_km2,2)} km²</b></div><div class="area-row"><span>Study area*</span><div class="area-bar"><i style="width:${100*area/max}%"></i></div><b>${number(area,2)} km²</b></div></div><p class="small">*Area applies to ${esc(g.place)} as described here. Study / our area = ${number(area/D.area_km2,2)}×. Similar size alone does not establish similar hydrology.</p>`:'<p class="small">No single verified area is displayed for this record. The paper may cover multiple catchments, or a basin-area figure was not extracted.</p>';
    $('study-detail').innerHTML=`<div class="study-detail-title"><div><div class="tag-line">${badge('geo',geoNames[g.tier])}${badge(rows.length?'same':'gap',rows.length?'Values extracted':'Access / extraction gap')}</div><h2>${esc(s.citation)}</h2></div>${link(s.source_url,'Open original source')}</div><p class="study-title">${esc(s.title)}</p><p class="small">${esc(s.model)} · ${esc(s.publication_type)} · ${esc(s.source_locator)}</p><section class="geo-detail"><span class="eyebrow">WHY THIS STUDY IS RELEVANT</span><h3>${esc(g.place)}</h3><p><strong>${esc(g.region)}</strong></p><p>${esc(g.relationship)}</p>${bars}<div class="geo-columns"><div><h4>What is similar</h4><p>${esc(g.similarity)}</p></div><div><h4>Where the analogy ends</h4><p>${esc(g.limitations)}</p></div></div><p class="small">Qualitative geographic relevance; no measured soil, geology or land-cover similarity score. ${link(g.source,'Study source')}</p></section><div class="callout"><strong>Evidence and interpretation</strong><br>${esc(s.notes)}<br><span class="small">Extraction status: ${esc(s.extraction_status)}</span></div><h3>${rows.length?'Reported settings · '+rows.length+' entries':'No numerical comparison available'}</h3><p class="small">Original scenario and application conventions are preserved. Repeated scenarios are not independent studies.</p>${[...new Set(rows.map(r=>r.scenario))].map((scenario,i)=>`<details class="more" ${i===0?'open':''}><summary>${esc(scenario)} · ${rows.filter(r=>r.scenario===scenario).length} entries</summary><div>${evidenceTable(rows.filter(r=>r.scenario===scenario),true)}</div></details>`).join('') || '<p class="empty">The fitted parameter table was not recovered. Performance metrics, sensitivity statistics and parameter names were not substituted for actual calibrated values.</p>'}`;
  }

  function renderDictionary() {
    const query=$('dictionary-search').value.toLowerCase().trim();
    const groups=new Map();
    D.rows.forEach(r=>{if(!groups.has(r.key))groups.set(r.key,{...r,names:new Set(),sources:new Set()});groups.get(r.key).names.add(r.parameter);groups.get(r.key).sources.add(r.study_id);});
    const rows=[...groups.values()].filter(r=>`${r.key} ${r.full_name} ${r.meaning} ${r.reason} ${[...r.names].join(' ')}`.toLowerCase().includes(query)).sort((a,b)=>a.key.localeCompare(b.key));
    $('dictionary-count').textContent=`${rows.length} parameter families shown · ${D.rows.length} entries decoded`;
    $('dictionary-rows').innerHTML=rows.map(r=>`<tr><td><strong><code>${esc(r.key)}</code></strong><p class="code">${[...r.names].map(esc).join(' · ')}</p><p>${[...r.sources].map(id=>openStudyButton(id,study(id).citation)).join(' · ')}</p></td><td><strong>${esc(r.full_name)}</strong><p>${esc(r.meaning)}</p></td><td>${badge(r.comparison)}<p>${esc(r.reason)}</p></td></tr>`).join('')||'<tr><td colspan="3" class="empty">No parameter names match your search.</td></tr>';
  }

  document.addEventListener('click',event=>{
    const b=event.target.closest('button');if(!b)return;
    if(b.dataset.tab)tab(b.dataset.tab);
    if(b.dataset.parameter){parameter=b.dataset.parameter;renderParameter();$('announcement').textContent='Showing '+D.own.find(p=>p.key===parameter).label;}
    if(b.dataset.study){selectedStudy=b.dataset.study;$('study-search').value='';$('geo-filter').value='all';$('evidence-filter').value='all';renderStudies();tab('studies',true);}
    if(b.dataset.selectStudy){selectedStudy=b.dataset.selectStudy;renderStudies();history.replaceState(null,'','#study='+selectedStudy);}
  });
  ['study-search','geo-filter','evidence-filter'].forEach(id=>$(id).addEventListener(id==='study-search'?'input':'change',renderStudies));
  $('clear-filters').addEventListener('click',()=>{$('study-search').value='';$('geo-filter').value='all';$('evidence-filter').value='all';renderStudies();});
  $('dictionary-search').addEventListener('input',renderDictionary);
  $('print-research').addEventListener('click',()=>window.print());
  $('review-download').href='research-downloads/regional-review.md';
  renderParameter();renderStudies();renderDictionary();
  function routeFromHash(){
    const hash=location.hash;
    if(hash.startsWith('#study=')&&study(hash.slice(7))){
      selectedStudy=hash.slice(7);$('study-search').value='';$('geo-filter').value='all';$('evidence-filter').value='all';
      renderStudies();tab('studies');
    } else tab(hash==='#dictionary'?'dictionary':hash==='#studies'?'studies':'compare');
  }
  window.addEventListener('hashchange',routeFromHash);
  routeFromHash();
})();
