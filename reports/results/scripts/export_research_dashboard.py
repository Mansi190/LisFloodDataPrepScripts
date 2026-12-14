"""Export the dated literature review for the offline/hosted research dashboard."""
from pathlib import Path
import csv
import json
import re
import shutil

ROOT = Path(__file__).resolve().parents[3]
SOURCE = ROOT / 'reports/documentation/research/regional_calibration_comparison_20261018'
DEST = ROOT / 'regions/lev6_4061001260_single/reports/calibration_dashboard/dist'
SWAT = 'https://swat.tamu.edu/media/99192/swat2009-theory.pdf'
JRC = 'https://ec-jrc.github.io/lisflood-model/2_13_stdLISFLOOD_groundwater/'

def read(name):
    with (SOURCE / name).open() as f:
        return list(csv.DictReader(f))

# Geographic relevance is a qualitative basin relationship, never a similarity score.
GEO = {
 'S01': ('same','Sankh · Tilga','Jharkhand / upper Brahmani system',4027.4,
         'The same river as our model, with a Tilga discharge record. This is the closest basin match recovered.',
         'Both domains represent the Sankh monsoon catchment. The paper describes a regulated basin and substantial forest cover.',
         'Its 4,027.4 km² domain is smaller than ours; the outlets and boundaries are not identical. Monthly observed-flow calibration differs from our daily GRRR target.'),
 'S02': ('adjacent','South Koel · Jaraikela','Jharkhand / Odisha',None,
         'The South Koel joins the Sankh to form the Brahmani; Jaraikela is on the adjoining tributary system.',
         'Neighbouring upper Brahmani catchments share a regional monsoon setting.',
         'A separate tributary has different contributing area, channel geometry and storage. No matched soil or geology comparison was calculated.'),
 'S03': ('same','Tilga, Jaraikela & Anandpur','Sankh / South Koel / Baitarani',None,
         'The report includes separate Tilga and Jaraikela settings, plus Anandpur in the neighbouring Baitarani.',
         'Tilga supplies same-river evidence; Jaraikela supplies adjoining-tributary evidence.',
         'Multiple domains must stay separate. Settings use expert judgement, and the reported time-constant units require confirmation.'),
 'S04': ('system','Brahmani · Jenapur','Odisha; downstream of the Sankh',None,
         'The Sankh contributes to the Brahmani, which this study models farther downstream at Jenapur.',
         'The model includes the same river system and monsoon seasonality.',
         'The larger downstream basin integrates other tributaries, regulation and lowland reaches; it is not a Sankh-only calibration.'),
 'S05': ('nearby','Baitarani · Anandpur','Odisha / Jharkhand',None,
         'Baitarani is a neighbouring east-flowing basin alongside the Brahmani system.',
         'Regional monsoon runoff makes it useful contextual evidence; the study also compares two models on the same basin.',
         'It is a separate drainage basin. Soil, land cover and channel geometry were not matched quantitatively to our domain.'),
 'S06': ('nearby','Ib watershed','Chhattisgarh / Odisha; Mahanadi system',None,
         'The Ib is a nearby tributary of the Mahanadi, west of the Brahmani system.',
         'It provides nearby monsoon-catchment evidence from the same broad eastern Indian region.',
         'It drains to a different river system. Proximity does not establish equal channel roughness or groundwater behaviour.'),
 'S07': ('nearby','Subarnarekha · Ghatsila','Jharkhand / eastern plateau',14140,
         'Subarnarekha drains the eastern plateau region near the Brahmani catchments.',
         'A nearby eastern Indian monsoon basin supplies an additional regional model comparison.',
         'The reported 14,140 km² domain is much larger than ours. Reach geometry and catchment storage can differ substantially.'),
 'S08': ('nearby','Upper Baitarani · Anandpur','Odisha / Jharkhand',8619,
         'Upper Baitarani lies in the neighbouring basin east of the Brahmani system.',
         'Regional monsoon catchment; the two land-cover scenarios show how fitted settings can change within one study.',
         'The 8,619 km² domain is larger than ours. Keep the 1995 and 2013 land-cover parameter sets separate.'),
 'S09': ('system','Brahmani & Baitarani','Eastern India',None,
         'The presentation covers our parent river system and its neighbouring basin.',
         'Both are regional monsoon basins.',
         'Only one adjusted vector is shown, without a separate basin assignment. The date is unverified; this is a presentation.'),
 'S10': ('system','Sankh + Koel Karo · sub-basin A','Upper Brahmani',19331,
         'Sub-basin A combines the Sankh with the Koel Karo system up to their confluence.',
         'It contains the same river system, making its water-accounting settings locally relevant.',
         'The 19,331 km² sub-basin combines catchments and is about four times our area. Other rows concern downstream B–D; the model is monthly.'),
 'S11': ('system','Altuma · Brahmani','Odisha',1332,
         'Altuma is a catchment within the Brahmani basin, our parent river system.',
         'It shares the broad monsoon-driven regional setting.',
         'At 1,332 km² it is much smaller than our model area. Its individual tributary response need not match Sankh.'),
 'S12': ('broader','Nagavali & Vamsadhara','Southern Odisha / Andhra Pradesh',None,
         'These basins lie farther south in the broader eastern Indian region.',
         'Both are east-flowing monsoon basins; they broaden the evidence beyond the closest catchments.',
         'They are weaker geographic analogues, with different terrain, climate exposure and land-cover mixtures. Neither belongs to the Brahmani system.'),
 'S13': ('broader','Lower Damodar','West Bengal lowland reach',None,
         'A regional eastern Indian hydraulic study, farther east of our Sankh domain.',
         'It supplies a calibrated physical channel roughness for regional context.',
         'A lowland floodplain reach is unlike the upland Sankh catchment. This is flood hydraulics, not continuous rainfall–runoff calibration.'),
 'S14': ('nearby','Baitarani · Anandapur','Odisha / Jharkhand',8603.7,
         'A neighbouring basin alongside the Brahmani system, modelled to Anandapur.',
         'Regional monsoon runoff; daily calibration provides a complementary model formulation.',
         'The 8,603.7 km² study domain is larger than ours. Curve-number and unit-hydrograph parameters cannot be substituted for LISFLOOD parameters.'),
}
for sid,base in {'S15':'S01','S16':'S09','S17':'S08','S18':'S08','S19':'S09','S20':'S09','S21':'S04','S22':'S04','S23':'S06','S24':'S04','S25':'S07'}.items():
    tier,loc,region,_,relation,similarity,_ = GEO[base]
    GEO[sid]=(tier,loc,region,None,relation,similarity,'A usable fitted vector was not recovered. Geographic relevance alone supplies no numerical parameter evidence.')
GEO['S18']=('nearby','Upper Baitarani · Champua','Odisha / Jharkhand',None,'The paper studies an upper catchment in the neighbouring Baitarani basin.','Regional monsoon catchment.','Publisher preview only; no fitted-value comparison recovered. No quantitative soil/geology match was made.')
GEO['S19']=('system','Brahmani & Subarnarekha','Eastern India',None,'Includes our parent Brahmani system and nearby Subarnarekha.','Regional monsoon basins.','Parameter names were retrieved, but no basin-specific fitted vector was extracted.')
GEO['S20']=('system','Five eastern Indian basins','Brahmani, Baitarani, Subarnarekha, Mahanadi, Nagavali',None,'Includes our parent basin and several neighbouring basins.','Regional VIC infiltration studies may inform process comparisons.','Actual fitted b values were not recovered; numerical equivalence cannot be established.')
GEO['S23']=('nearby','Mahanadi subcatchments · includes Sundergarh','Odisha / Chhattisgarh',None,'Includes Sundergarh in the neighbouring Mahanadi system, as well as larger subcatchments.','Regional monsoon runoff; several catchment sizes and behavioural parameter ensembles.','Figure 6b shows ensembles, not an exact recovered vector. Values have not been guessed from the plot.')
GEO['S25']=('nearby','Upper Subarnarekha','Jharkhand',None,'The upper Subarnarekha is another eastern plateau catchment near the Brahmani system.','Regional monsoon runoff and sediment modelling.','Only sensitivity statistics were recovered; they are not fitted parameter values.')
GEO['S15']=('same','Sankh River Basin','Upper Brahmani system',None,'The study concerns the same river basin as our Sankh model.','Same-river geographic relevance; exact outlet correspondence has not been established.','Only an abstract was recovered. No fitted vector or exact domain boundary was verified.')
GEO['S17']=('nearby','Upper Baitarani','Eastern India',None,'An upper catchment in the neighbouring Baitarani basin.','Regional monsoon catchment.','The full fitted table and exact domain correspondence were not recovered.')
GEO['S21']=('system','Brahmani · Gomlai; other Indian basins','Eastern India / national study',None,'Includes the Brahmani at Gomlai within our parent river system.','Regional monsoon behaviour is represented within a wider Indian-basin study.','The basin is larger than our Sankh domain; no regional fitted vector was recovered.')
GEO['S22']=('system','Brahmani; other Indian basins','Eastern India / national study',None,'Includes our parent Brahmani river system in a national study.','Supplies broader regional hydrological modelling context.','No exact Sankh-domain match or fitted regional vector was recovered.')
GEO['S24']=('system','Brahmani · Jaraikela, Gomlai & Jenapur','Upper and lower Brahmani',None,'Includes the adjoining South Koel at Jaraikela and downstream Brahmani stations.','The same parent river system spans several monsoon catchments.','No full fitted parameter table was retrieved. The reported digital-filter alpha is a postprocessing setting.')

OWN = [
 ('CalChanMan1','Channel roughness','Manning-map multiplier','Partial numerical agreement','same',
  'Multiplies channel friction across the routing map. Compare the resulting Manning n with published channel n.',
  'n = original map n × 0.53698957. The multiplier itself is not Manning n.',
  'Regional values overlap some of our map classes, but our outlet is 53% below the Sankh paper. Not every routing cell represents a surveyed main channel.'),
 ('UpperZoneTimeConstant','Fast groundwater response','Upper-reservoir time constant','Conditional analogy only','conditional',
  'Controls drainage of the faster subsurface reservoir; longer time means slower emptying.',
  'Q = storage / T per day. Our idealized no-recharge half-life is 27.38 days.',
  'SWAT recession rates can be converted to an idealized response, but describe different model stores. GW_DELAY measures recharge arrival, not drainage.'),
 ('LowerZoneTimeConstant','Slow groundwater response','Lower-reservoir time constant','Conditional analogy only','conditional',
  'Controls drainage of the slower groundwater reservoir that sustains baseflow.',
  'Q = storage / T per day. Our idealized no-recharge half-life is 483.33 days.',
  'Nonzero SWAT rates imply faster isolated drainage. The local NAM constants have unresolved unit conventions; neither comparison confirms our exact value.'),
 ('GwPercValue','Groundwater transfer','Upper-to-lower transfer cap','No equivalent fitted benchmark','different',
  'Limits transfer from the upper groundwater store into the lower store each day.',
  'Transfer = min(rate cap × timestep, available upper storage). It is not necessarily the actual daily recharge.',
  'SWAT RCHRG_DP is a fraction; SOL_K and CH_K2 are conductivities. None is the same maximum transfer-rate parameter.'),
 ('LZThreshold','Baseflow threshold','Lower-zone storage threshold','Different model storage','different',
  'Stops lower-zone discharge when the stored water falls below this threshold.',
  'Millimetres mean an equivalent stored-water depth, not depth to the water table.',
  'SWAT GWQMN also gates flow but applies to a different shallow-aquifer store. Additive GWQMN entries are changes to a starting value, not final thresholds.'),
 ('b_Xinanjiang','Infiltration shape','Saturation–infiltration exponent','No equivalent fitted benchmark','different',
  'Shapes how soil-water conditions divide rainfall between infiltration and surface runoff.',
  'Dimensionless shape parameter. A curve number uses a different runoff equation.',
  'Regional VIC studies were found, but exact fitted b values were not recovered. SWAT or HEC-HMS curve numbers cannot validate our b numerically.'),
 ('PowerPrefFlow','Preferential flow','Soil-bypass exponent','No equivalent fitted benchmark','different',
  'Shapes the fraction of infiltrating water that bypasses the soil matrix toward groundwater.',
  'Bypass fraction depends on relative soil saturation raised to this exponent.',
  'Recharge fractions, soil conductivity and groundwater revap control other processes; none is the same fitted bypass exponent.'),
]

# Full names and process meanings prevent acronym matching from implying equivalence.
DEFS={}
def definition(keys,name,meaning,ours=(),comparison='different',reason='No equivalent among our seven fitted parameters.'):
    for key in keys.split(','):
        DEFS[key]=dict(full_name=name,meaning=meaning,related_ours=list(ours),comparison=comparison,reason=reason)
both=('UpperZoneTimeConstant','LowerZoneTimeConstant')
definition('CH_N2,N_CHANNEL','Main-channel Manning roughness','Resistance to flow along the modelled channel.',('CalChanMan1',),'same','Compare with our effective map n, not with CalChanMan1. Reach geometry still differs.')
definition('ALPHA_BF','Shallow-groundwater recession rate','Rate controlling the decay of SWAT groundwater discharge.',both,'conditional','Inverse days versus our days. Only idealized no-recharge response can be compared; model stores differ.')
definition('ALPHA_BF_D','Deep-groundwater recession rate','Rate of recession of the SWAT deep-store contribution.',('LowerZoneTimeConstant',),'conditional','A response-rate analogy, not the same reservoir parameter or store.')
definition('GW_DELAY','Groundwater recharge delay','Lag between water leaving the soil profile and reaching the aquifer.',both,'different','Recharge arrival is different from reservoir drainage. Equal units of days do not make the parameters equivalent.')
definition('GWQMN','Shallow-aquifer return-flow threshold','Storage required before SWAT shallow groundwater contributes flow.',('LZThreshold',),'different','Related threshold concept, different store and equation. a_ values are additions to an unknown starting threshold.')
definition('RCHRG_DP','Deep-aquifer recharge fraction','Fraction of recharge directed to SWAT deep groundwater.',('GwPercValue','PowerPrefFlow'),'different','A fraction is neither our mm/day transfer cap nor our soil-bypass exponent.')
definition('SOL_K','Soil saturated hydraulic conductivity','Soil capacity to transmit water when saturated.',('GwPercValue','PowerPrefFlow'),'different','Conductivity of soil differs from a capped groundwater transfer and a bypass exponent.')
definition('CH_K2','Main-channel bed hydraulic conductivity','Controls water transmission through main-channel bed material.',('GwPercValue',),'different','Channel-bed exchange is different from transfer between groundwater stores.')
definition('CH_K1','Tributary-channel hydraulic conductivity','Controls exchange through tributary bed material.',('GwPercValue',),'different','Different location and process from our groundwater transfer cap.')
definition('CN,CN2','Runoff curve number','Empirical runoff-production index based on land cover, soil and moisture.',('b_Xinanjiang',),'different','Curve-number runoff and Xinanjiang infiltration use different equations. No direct numerical conversion.')
definition('SOL_AWC','Soil available water capacity','Water held between field capacity and the wilting point.',('LZThreshold',),'different','Soil water capacity is not a groundwater flow threshold; relative adjustments are not absolute water contents.')
definition('SOL_BD','Soil moist bulk density','Mass of soil per bulk volume.')
definition('SOL_Z','Soil-layer depth','Thickness/depth of the model soil profile.')
definition('GW_REVAP','Groundwater revap coefficient','Controls upward transfer from shallow groundwater toward the soil.',('PowerPrefFlow',),'different','Upward transfer differs from preferential bypass toward groundwater.')
definition('REVAPMN,REVAPM','Revap storage threshold','Shallow-aquifer water threshold for upward transfer or percolation.',('LZThreshold',),'different','Different store and transfer process; REVAPM is retained as spelled in the Ib paper.')
definition('ESCO','Soil evaporation compensation factor','Controls the depth distribution of soil evaporation demand.')
definition('EPCO','Plant uptake compensation factor','Controls redistribution of plant water uptake among soil layers.')
definition('ALPHA_BNK','Bank-storage recession rate','Controls release from channel bank storage.',both,'different','Bank storage is not either LISFLOOD groundwater reservoir.')
definition('GW_SPYLD','Groundwater specific yield','Drainable-water fraction of the shallow aquifer.')
definition('SFTMP','Snowfall temperature threshold','Temperature used to distinguish rain from snow in SWAT.','',reason='No snow parameter is part of our fitted vector; use the original paper for its label.')
definition('SURLAG','Surface-runoff lag coefficient','Controls the timing of runoff delivery to the channel.',both,'different','Surface routing differs from groundwater reservoir drainage.')
definition('SLSUBBSN','Average hillslope length','Representative slope length in a subbasin.')
definition('CANMX','Maximum canopy storage','Water intercepted and held by vegetation.')
definition('OV_N,N_OVERLAND','Overland Manning roughness','Resistance to flow across the land surface.',('CalChanMan1',),'different','Same roughness family, different flow surface; excluded from main-channel comparisons.')
definition('CH_N1','Tributary-channel Manning roughness','Friction in SWAT tributary channels.',('CalChanMan1',),'different','Different spatial role from the main-channel estimate; excluded from the main-channel chart.')
definition('N_FLOODPLAIN','Floodplain Manning roughness','Resistance to inundation flow over a floodplain.',('CalChanMan1',),'different','Floodplain flow and channel flow have different spatial support.')
definition('MSK_X,MUSKINGUM_X','Muskingum weighting factor','Weights inflow and outflow in a routing-storage relationship.',('CalChanMan1',),'different','Routing weight is not Manning friction.')
definition('MSK_CO1,MSK_CO2','Muskingum storage-time coefficient','Controls routing storage-time calculations.',('CalChanMan1',),'different','Routing storage coefficient is not Manning friction.')
definition('MUSKINGUM_K','Muskingum routing storage time','Reach storage/travel-time parameter.',both,'different','Channel travel time is not groundwater emptying time.')
definition('UH_LAG','Unit-hydrograph lag','Delay relating rainfall excess to a direct-runoff hydrograph.',both,'different','Direct runoff timing is not groundwater drainage.')
definition('INITIAL_ABSTRACTION','Initial abstraction','Rainfall losses before runoff begins.',('LZThreshold',),'different','A rainfall loss differs from a groundwater storage threshold.')
definition('IMPERVIOUS_AREA','Impervious area','Catchment fraction represented as impervious.')
definition('UMAX','NAM surface-storage capacity','Maximum water stored in the surface interception store.')
definition('LMAX','NAM root-zone storage capacity','Maximum root-zone moisture storage.',('LZThreshold',),'different','Root-zone capacity differs from lower-groundwater discharge threshold.')
definition('TOF','NAM overland-flow threshold','Relative root-zone moisture threshold for overland flow.',('b_Xinanjiang',),'different','Threshold and infiltration-shape exponent are different quantities.')
definition('TIF','NAM interflow threshold','Relative root-zone moisture threshold for interflow.')
definition('TG','NAM recharge threshold','Relative root-zone moisture threshold for recharge.',('GwPercValue',),'different','A moisture threshold is not a transfer-rate cap.')
definition('CQOF','NAM overland-runoff coefficient','Controls the partition of excess water into overland flow.',('b_Xinanjiang',),'different','Partitioning coefficient differs from infiltration-curve shape.')
definition('CKIF','NAM interflow time constant','Controls interflow generation in NAM.',('UpperZoneTimeConstant',),'conditional','An interflow response analogy only. The report prints days; software units and equations need confirmation.')
definition('CKBF','NAM baseflow time constant','Controls NAM groundwater/baseflow response.',('LowerZoneTimeConstant',),'conditional','Closest time-constant analogy. Expert-informed settings and unresolved unit convention prevent a direct physical match.')
definition('CK12','NAM flow-routing time constant','Routes interflow and overland flow.',both,'different','The report prints 1/hr despite calling this a time constant. It is not a groundwater drainage constant.')
definition('OFMIN','NAM overland-flow coefficient threshold','Threshold used in NAM overland-runoff coefficient calculation.')
definition('BETA','NAM overland-runoff exponent','Shapes the overland runoff coefficient in this NAM report.',('b_Xinanjiang',),'different','Not KGE mean-flow ratio beta, and not the LISFLOOD Xinanjiang exponent.')
definition('QUICK_RUNOFF_FRACTION','BHIWA quick-runoff fraction','Fraction assigned to quick runoff.',('b_Xinanjiang',),'different','A fixed fraction is not an infiltration-shape exponent.')
definition('EXCESS_RAINFALL_GROUNDWATER_FRACTION','BHIWA groundwater partition fraction','Fraction of excess rainfall assigned to groundwater.',('GwPercValue',),'different','Fraction differs from a mm/day transfer cap.')
definition('SOIL_MOISTURE_DEPLETION_MULTIPLIER','BHIWA soil-moisture depletion multiplier','Scales soil-moisture depletion.')
definition('GROUNDWATER_RECESSION','BHIWA groundwater recession coefficient','Controls recession in a monthly water-accounting model.',both,'conditional','Exact timestep convention was not recovered. No numerical conversion is shown.')

studies=read('study_inventory.csv')
for s in studies:
    t,place,region,area,relation,similarity,limit=GEO[s['study_id']]
    s['geography']=dict(tier=t,place=place,region=region,area_km2=area,relationship=relation,similarity=similarity,limitations=limit,source=s['source_url'])
rows=read('extracted_parameters.csv')
for i,r in enumerate(rows):
    key=re.sub(r'^[rRvVaA]_+','',r['parameter']).split('(')[0].upper()
    if key.startswith('BASEFLOW_MONTH_'):
        d=dict(full_name='Prescribed monthly baseflow',meaning='A fixed baseflow discharge for a calendar month.',related_ours=['LowerZoneTimeConstant'],comparison='different',reason='Discharge in m³/s is an output/forcing quantity, not a reservoir time constant.')
    else:
        assert key in DEFS, f'Missing definition: {key}'
        d=DEFS[key]
    r.update(d);r['key']=key;r['id']=i
    r['definition_source']=SWAT if next(s for s in studies if s['study_id']==r['study_id'])['model'].startswith('SWAT') else r['source_url']
    if r['notes'] and ('ambiguous' in r['units'] or 'do not apply' in r['notes'].lower()):
        r['interpretation']='Ambiguous application convention — see source note'
own_values={r['parameter']:r for r in read('our_parameters.csv')}
own=[]
for key,label,name,status,category,meaning,equation,verdict in OWN:
    own.append(dict(key=key,label=label,full_name=name,status=status,comparison=category,meaning=meaning,equation=equation,verdict=verdict,value=float(own_values[key]['value']),unit=own_values[key]['unit']))
data=dict(date='18 October 2026',trial='15_9',area_km2=4828.86,gauge='4120998630',studies=studies,rows=rows,own=own,
          roughness=read('roughness_comparisons.csv'),recession=read('recession_comparisons.csv'),
          definitions_sources=[dict(title='LISFLOOD groundwater equations',url=JRC),dict(title='SWAT theory · groundwater chapter 2:4',url=SWAT)],
          notes='Dated literature snapshot; 14 sources contain extracted numerical settings, including expert settings. Geographic relevance is qualitative, not a measured similarity score.')
DEST.mkdir(parents=True,exist_ok=True)
(DEST/'research-data.js').write_text('window.RESEARCH_DATA = '+json.dumps(data,ensure_ascii=False).replace('</',r'<\/')+';\n')
downloads=DEST/'research-downloads';downloads.mkdir(exist_ok=True)
for path in SOURCE.glob('*.csv'): shutil.copy2(path,downloads/path.name)
shutil.copy2(SOURCE/'README.md',downloads/'regional-review.md')
print(f'Exported {len(studies)} studies, {len(rows)} defined parameter entries and {len(own)} LISFLOOD parameters.')
