"""Deterministic source-faithful diagnostic reports, with no event-level p/q."""
from pathlib import Path
from io import BytesIO
from html import escape
import json,zipfile,csv,hashlib
import pandas as pd
import plotly.graph_objects as go
from .common import connect,dump,hashfile
from .service import summary,psm_table,protein_lineage,psm_details
CONFIG=dict(displaylogo=False,modeBarButtonsToRemove=['sendChartToCloud','sendDataToCloud'])

def tsv(records):return pd.DataFrame(records).to_csv(sep='\t',index=False,lineterminator='\n').encode()

def site_figure(lineage):
 fig=go.Figure()
 points={(x['bond0'],x['end_class'],x['status']) for x in lineage if x['bond0'] is not None}
 for kind in ['semi_N','semi_C','fully_tryptic_control','native_terminus_control']:
  x=sorted(bond for bond,end,status in points if end==kind)
  if x:fig.add_trace(go.Scatter(x=x,y=[kind]*len(x),mode='markers',name=kind))
 fig.update_layout(title='Физические связи кандидатов · одна координата на белок/FASTA',template='plotly_white',height=320,xaxis_title='bond0 · число остатков слева')
 return fig

def reporter_figure(details):
 from plotly.subplots import make_subplots
 rows=details['reporter_observations']
 channels=['126','127N','127C','128N','128C','129N','129C','130N','130C','131']
 order={channel:i for i,channel in enumerate(channels)};rows=sorted(rows,key=lambda r:order.get(r['channel'],999))
 fig=make_subplots(rows=1,cols=2,subplot_titles=('Исходные raw tokens','Scavager scaled tokens'),horizontal_spacing=.16)
 for column,(key,color) in enumerate([('raw','#5965CE'),('scaled','#E96D51')],1):
  fig.add_trace(go.Bar(x=[r['channel'] for r in rows],y=[None if r[key] in [None,'','NaN','nan'] else float(r[key]) for r in rows],marker_color=color,showlegend=False),row=1,col=column)
  fig.update_yaxes(title_text='Raw token scale' if key=='raw' else 'Scaled token scale',row=1,col=column)
  fig.update_xaxes(tickangle=-45,row=1,col=column)
 fig.update_layout(title='Reporter observations · независимые шкалы, без sample design',template='plotly_white',height=390,margin=dict(l=65,r=25,b=75,t=90))
 return fig

def build_native_report(workspace,protein_id,psm_id,scope='selected',_file_export=False):
 root=Path(workspace)
 if scope not in ['selected','all']:raise ValueError('invalid report scope')
 if scope=='all' and not _file_export:raise ValueError('global report requires streaming CLI/file API')
 sm=summary(root);rows=psm_table(root,protein_id,'full',1000);lineage=protein_lineage(root,protein_id,1000)
 details=psm_details(root,psm_id)
 if not any(a['protein_id']==protein_id for a in details['attributions']):raise ValueError('PSM does not attribute selected protein')
 if not any(x['psm_id']==psm_id for x in rows):
  p=details['psm'];c=details['confidence'];rows=rows[:999]+[dict(psm_id=psm_id,run_id=p['run_id'],native_spectrum_id=p['native_spectrum_id'],peptide=p['peptide'],charge=p['charge'],hit_rank=p['hit_rank'],filtered=p['filtered'],scavager_decoy=p['scavager_decoy'],identification_q=c.get('q'),identification_pep=c.get('pep'),family_id=c.get('family_id'),peptidoform_id=p['peptidoform_id'])]
 with connect(root/'native.sqlite',True) as db:
  protein=dict(db.execute('SELECT protein_id,accession,is_decoy FROM protein WHERE protein_id=?',(protein_id,)).fetchone())
  sources=[dict(x) for x in db.execute('SELECT source_id,sha256,size_bytes,role,label,byte_status FROM source ORDER BY source_id')]
  families=[dict(x) for x in db.execute('SELECT f.*,v.scope_status,v.observed_inputs,v.declared_inputs FROM fdr_family f JOIN validation_run v USING(validation_run_id) ORDER BY family_id')]
  search_metadata=[]
  for r in db.execute('SELECT run_id,declared_version,metadata_json,historical_fasta_bytes,digestion_conflict FROM run ORDER BY run_id'):
   md=json.loads(r['metadata_json']);search_metadata.append(dict(run_id=r['run_id'],source_declared_identipy_version=r['declared_version'],historical_fasta_bytes=r['historical_fasta_bytes'],digestion_conflict=bool(r['digestion_conflict']),specificity=md.get('specificity'),enzymatic_search_constraint=md.get('enzymatic_search_constraint'),aminoacid_modifications=md.get('aminoacid_modification'),terminal_modifications=md.get('terminal_modification'),historical_search_configuration='unavailable'))
  provenance_kinds=[r[0] for r in db.execute('SELECT DISTINCT provenance_kind FROM invocation_detail ORDER BY provenance_kind')] if db.execute("SELECT 1 FROM sqlite_master WHERE name='invocation_detail'").fetchone() else ['legacy_scope']
  runtime=json.loads(db.execute("SELECT value FROM meta WHERE key='runtime'").fetchone()[0])
 manifest=dict(schema_version='native-report-2',provenance_kinds=provenance_kinds,preview=dict(cap_rows=1000,psm_rows=len(rows),lineage_rows=len(lineage),truncation_possible=True),search_metadata=search_metadata,methods=dict(plot_scope='bounded protein occurrence preview <=1000; reporter panel is selected PSM only',mapping='exact sequence matches among reported proteins; no I/L equivalence or exhaustive remapping',geometry='KR/not-before-P with sequence-native termini; no implicit initiator-M excision',site_evidence='filtered source membership + target attribution + matching flanks + matching ntt + one concordant occurrence',physical_identity='supplied FASTA bytes + protein identity + bond0; N/C products are separate analytical events',PTM='absolute source masses retained; ProForma unresolved',reporters='original raw/scaled tokens retained without transformations or sample assignment'),analysis_revision=sm['analysis_revision'],input_parameter_sha256=sm.get('parameter_sha256'),protein=protein,psm_id=psm_id,scope=scope,sources=sources,fdr_families=families,runtime=runtime,limitations=sm['limitations'],quantification_status='not_available',inference_applicability='not_evaluable',new_identification_fdr=False,new_event_fdr=False,new_differential_q=False,source_files_included=False,code_sha256={p.name:hashfile(p) for p in sorted(Path(__file__).parent.glob('*')) if p.suffix in ['.py','.sql']})
 figs=[site_figure(lineage),reporter_figure(details)]
 plots=''.join(f.to_html(full_html=False,include_plotlyjs=i==0,div_id='native_figure_'+str(i),config=CONFIG) for i,f in enumerate(figs))
 h='''<!doctype html><html lang="ru"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>SemiTrypGuard Studio · Native Identification</title><style>body{font:15px/1.6 Arial;color:#243449;margin:28px auto;padding:20px;max-width:1200px}h1{overflow-wrap:anywhere}.notice{background:#fff3d5;padding:20px}table{display:block;overflow:auto;font-size:12px;border-collapse:collapse}td,th{padding:7px;border-bottom:1px solid #ddd}pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#f3f5f8;padding:15px}</style></head><body>'''
 h+='<h1>SemiTrypGuard Studio · '+escape(protein['accession'])+'</h1><p>Исходные IdentiPy → Scavager exports · identification-only; provenance kind указан в manifest.</p><div class="notice">Upstream identification q относится к PSM family. Достоверность физических сайтов и differential q не оценивались. Историческая идентичность search FASTA bytes не подтверждена. Sample design отсутствует.</div>'
 h+='<p>Карта показывает preview первых 1000 occurrences выбранного белка; reporter panel относится только к выбранному PSM.</p>'
 h+='<h2>Выбранный PSM</h2>'+pd.DataFrame([x for x in rows if x['psm_id']==psm_id]).to_html(index=False,escape=True)+plots
 h+='<h2>Reported attribution и проверка сайта</h2>'+pd.DataFrame(lineage).to_html(index=False,escape=True)
 h+='<h2>PTM · исходные absolute masses; ProForma unresolved</h2><pre>'+escape(dump(details['peptidoform']))+'</pre><h2>Raw/scaled reporter tokens</h2>'+pd.DataFrame(details['reporter_observations']).to_html(index=False,escape=True)
 h+='<h2>Методы</h2><p>Точное сопоставление с supplied FASTA только среди reported protein attributions. Границы проверены правилом KR/not-before-P с нативными концами последовательности, без неявного удаления инициаторного M. Связь site evidence допускается только для исходно filtered PSM, target attribution, согласованных фланков и num_tol_term и одного согласованного вхождения. Это не доказательство глобальной уникальности или endogenous cleavage. Ни один q-value не пересчитывается.</p>'
 h+='<h2>Ограничения</h2><ul>'+''.join('<li>'+escape(x)+'</li>' for x in sm['limitations'])+'</ul><h2>Manifest</h2><pre>'+escape(json.dumps(manifest,indent=2,ensure_ascii=False))+'</pre></body></html>'
 files={'report.html':h.encode(),'report_manifest.json':(json.dumps(manifest,indent=2,ensure_ascii=False)+'\n').encode(),'selected_psm_confidence.tsv':tsv(rows),'selected_lineage.tsv':tsv(lineage),'selected_reporter_observations.tsv':tsv(details['reporter_observations']),'selected_union_confidence.tsv':tsv(details['union_confidence']),'selected_PTM.json':(dump(details['peptidoform'])+'\n').encode()}
 files['SHA256SUMS.txt']=''.join(hashlib.sha256(b).hexdigest()+'  '+n+'\n' for n,b in sorted(files.items())).encode()
 buf=BytesIO()
 with zipfile.ZipFile(buf,'w',zipfile.ZIP_DEFLATED) as z:
  for n,b in sorted(files.items()):
   info=zipfile.ZipInfo(n,date_time=(2026,10,17,0,0,0));info.compress_type=zipfile.ZIP_DEFLATED;z.writestr(info,b)
 return h.encode(),buf.getvalue(),manifest
