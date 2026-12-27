"""Constructed contract fixture, not biological evidence or measured FDR."""
import csv
import json
from pathlib import Path
from xml.etree import ElementTree as ET


def generate(root):
    root=Path(root);root.mkdir(parents=True,exist_ok=False)
    seq='MAAAKACDEFGHKLMNPQSTVKRWACDEFGHIKAAAA'
    accession='sp|P00001|DEMO_HUMAN'
    (root/'demo.fasta').write_text(f'>{accession} Synthetic test protein\n{seq}\n')
    doc=ET.Element('msms_pipeline_analysis');run=ET.SubElement(doc,'msms_run_summary',base_name='demo')
    enzyme=ET.SubElement(run,'sample_enzyme',name='trypsin');ET.SubElement(enzyme,'specificity',cut='KR',no_cut='P',sense='C')
    search=ET.SubElement(run,'search_summary',search_engine='IdentiPy',search_engine_version='0.3.9.18')
    ET.SubElement(search,'search_database',local_path='demo.fasta');ET.SubElement(search,'enzymatic_search_constraint',min_number_termini='1')
    rows=[]
    # CDEFGHK is also a substring of the fourth region, but that region lacks the required right flank.
    for i,(pep,ntt,retained) in enumerate([('CDEFGHK',1,True),('LMNPQSTV',1,True),('ACDEFGHK',2,True),('WACDEFGHIK',2,False)],1):
        start=seq.index(pep);end=start+len(pep);prev=seq[start-1] if start else '-';nxt=seq[end] if end<len(seq) else '-'
        q=ET.SubElement(run,'spectrum_query',spectrum=f'demo.{i}.{i}.2',start_scan=str(i),assumed_charge='2');sr=ET.SubElement(q,'search_result')
        ET.SubElement(sr,'search_hit',hit_rank='1',peptide=pep,protein=accession,peptide_prev_aa=prev,peptide_next_aa=nxt,num_tol_term=str(ntt))
        rows.append(dict(spectrum=q.attrib['spectrum'],assumed_charge='2',peptide=pep,modifications='[]',protein=repr([accession]),num_tol_term=repr([ntt]),peptide_prev_aa=repr([prev]),peptide_next_aa=repr([nxt]),q='0.001' if retained else '0.5',q_uncorrected='0.001' if retained else '0.5',PEP='0.001' if retained else '0.5',decoy='False'))
    ET.ElementTree(doc).write(root/'demo.pep.xml',encoding='utf-8',xml_declaration=True)
    for name,subset in [('full.tsv',rows),('filtered.tsv',rows[:3])]:
        with (root/name).open('w',newline='') as f:
            w=csv.DictWriter(f,fieldnames=list(rows[0]),delimiter='\t');w.writeheader();w.writerows(subset)
    (root/'validation.log').write_text('CONSTRUCTED TEST FIXTURE; NOT REAL VALIDATION\nDefault target-decoy filtering, 1% PSM FDR\nUsing the corrected q-values for union.\ndemo.pep.xml\n')
    (root/'command.txt').write_text('scavager -p DECOY_ -db demo.fasta demo.pep.xml\n')
    (root/'inputs.txt').write_text('demo.pep.xml\n')
    roles={'fasta':('demo.fasta','fasta'),'xml':('demo.pep.xml','pepxml'),'full':('full.tsv','psms_full'),'filtered':('filtered.tsv','psms_filtered'),'log':('validation.log','log'),'command':('command.txt','command'),'members':('inputs.txt','input_list')}
    cfg=dict(schema_version='native-intake-2',files=[dict(key=k,path=v[0],role=v[1]) for k,v in roles.items()],runs=[dict(run_id='DEMO_01',pepxml='xml',psms_full='full',psms_filtered='filtered',fasta='fasta')],invocations=[dict(invocation_id='DEMO_INV',log='log',command='command',input_list='members',member_bindings={'demo.pep.xml':'DEMO_01'},missing_policy='require_all',provenance_kind='constructed_contract_fixture')],decoy_prefix='DECOY_',allow_row_quarantine=False)
    (root/'config.json').write_text(json.dumps(cfg,indent=2)+'\n')
    return root/'config.json'

if __name__=='__main__':
    import sys
    print(generate(sys.argv[1]))
