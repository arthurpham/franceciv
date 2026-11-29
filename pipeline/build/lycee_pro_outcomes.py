"""Vocational lycée outcome lenses."""
from collections import defaultdict
from ..core.geo import MapProjection
from ..core.hexgrid import HexGrid
from ..core.store import load_interim,load_interim_payload,write_web
from .connectivity import shape_weights
REQUIRES=['_world','fr_boundaries','fr_lycee_pro_outcomes'];PRODUCES=['lycee_pro_outcomes.json'];RAMP=['#4c2a3f','#7e4b69','#a76c79','#9c9561','#75aa66','#d8d977']
def pct(v,p):
 x=sorted(a for a in v if a is not None);return x[min(len(x)-1,max(0,round((p/100)*(len(x)-1))))] if x else None
def lens(i,n,e,u,v,d):return {'id':i,'group':'people','name':n,'icon':i,'emoji':e,'unit':u,'format':'pct' if 'share' in u else 'float','scale':'linear','domain':[pct(v,2),pct(v,98)],'ramp':RAMP,'higher_is':'better','source':'fr_lycee_pro_outcomes','description':d,'values':v}
def build():
 w=load_interim('_world');b=load_interim('fr_boundaries');src=load_interim('fr_lycee_pro_outcomes');g=HexGrid(**w['grid']);p=MapProjection(**w['projection']);weights=shape_weights(w,g,p,b['communes']);acc=defaultdict(lambda:defaultdict(float));matched=0
 for r in src['rows']:
  cells=weights.get(r['commune'])
  if not cells:continue
  matched+=1
  for cell,z in cells.items():
   a=acc[cell];a['n']+=z
   for k in ['success','success_va','mentions','mentions_va']:
    if r[k] is not None:a[k]+=r[k]*z;a[k+'n']+=z
 vals={k:[] for k in ['success','success_va','mentions','mentions_va']}
 for i in range(g.size):
  a=acc.get(i)
  for k in vals:vals[k].append((round(a[k]/a[k+'n'],1) if k.endswith('_va') else round(a[k]/a[k+'n']/100,4)) if a and a[k+'n'] else None)
 m='Vocational lycée indicators are unweighted school observations allocated over commune polygons. Rates describe the school cohort, not all local residents; value added compares observed outcomes with statistically expected outcomes for similar intakes.'
 write_web('lycee_pro_outcomes.json',{'version':1,'vintage':load_interim_payload('fr_lycee_pro_outcomes')['vintage'],'sources':['fr_lycee_pro_outcomes'],'group':{'id':'people','name':'People'},'school_rows':len(src['rows']),'matched_school_rows':matched,'lenses':[lens('voc_lycee_success','Vocational lycée bac success','🎓','share of candidates',vals['success'],'Mean baccalauréat success rate of vocational lycées. '+m),lens('voc_lycee_success_value_added','Lycée success value added','📈','percentage points',vals['success_va'],'Observed minus statistically expected baccalauréat success rate. '+m),lens('voc_lycee_mentions','Vocational lycée bac mentions','🏅','share of graduates',vals['mentions'],'Share of baccalauréat graduates receiving a mention, weighted as unweighted school observations. '+m),lens('voc_lycee_mentions_value_added','Lycée mention value added','⭐','percentage points',vals['mentions_va'],'Observed minus statistically expected mention rate. '+m)]})
def check(web_dir):
 import json;d=json.loads((web_dir/'lycee_pro_outcomes.json').read_text());assert len(d['lenses'])==4 and d['matched_school_rows']>1500 and sum(v is not None for v in d['lenses'][0]['values'])>1000;return [('PASS','lycee_pro_outcomes.json: four outcome lenses')]
