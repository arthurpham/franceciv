"""General/technological lycée outcome indicators."""
import csv,gzip,io
from ..core.source import Source, SourceInfo
URL='https://data.education.gouv.fr/api/explore/v2.1/catalog/datasets/fr-en-indicateurs-de-resultat-des-lycees-gt_v2/exports/csv?use_labels=false&delimiter=%3B'
class FrenchLyceeOutcomes(Source):
 info=SourceInfo(id='fr_lycee_outcomes',title='General and technological lycée outcome indicators',publisher='Ministry of National Education / data.education.gouv.fr',homepage='https://data.education.gouv.fr/explore/dataset/fr-en-indicateurs-de-resultat-des-lycees-gt_v2/',license='Licence Ouverte 2.0',description='Annual lycée success, mention and access rates plus Ministry value-added indicators. Value added compares outcomes with statistically expected outcomes for similar intakes.',used_for=['Lycée outcome lenses'])
 def fetch(self,force=False):self.download(URL,'lycee_gt.csv.gz',force=force,expect_binary=True)
 def process(self):
  raw=(self.raw_dir/'lycee_gt.csv.gz').read_bytes()
  if raw[:2]==b'\x1f\x8b':raw=gzip.decompress(raw)
  rows=list(csv.DictReader(io.StringIO(raw.decode('utf-8-sig')),delimiter=';'));latest=max(r.get('annee','') for r in rows)
  def num(r,k):
   try:return float(r.get(k) or '')
   except ValueError:return None
  out=[{'commune':r.get('code_commune','').strip(),'success':num(r,'taux_reu_total'),'success_va':num(r,'va_reu_total'),'mentions':num(r,'taux_men_total'),'mentions_va':num(r,'va_men_total'),'students':num(r,'presents_total') or 0} for r in rows if r.get('annee')==latest and num(r,'taux_reu_total') is not None]
  return {'vintage':f'Lycée outcome indicators, {latest}','_files':['lycee_gt.csv.gz'],'year':latest,'rows':out}
