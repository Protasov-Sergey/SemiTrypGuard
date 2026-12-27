"""Deterministic streaming native table artifacts."""
from .common import Ledger
from .importer import table_tsv
import csv
LINEAGE_SQL="SELECT p.run_id,p.source_id,p.source_locator,p.native_spectrum_id,p.charge,p.hit_rank,p.peptidoform_id,p.peptide,a.accession,a.ordinal,p.filtered,l.*,\n   m.start1,m.end1,m.left_tryptic,m.right_tryptic,m.rule_id,s.bond0,e.end_class,rs.sha256 AS mapping_reference_sha256,\n   'attribution_policy_summary' AS reason_code_scope,\n   CASE WHEN m.mapping_id IS NULL THEN NULL ELSE l.reported_prev=l.actual_prev AND l.reported_next=l.actual_next END AS occurrence_flanks_concordant,\n   CASE WHEN m.mapping_id IS NULL THEN NULL ELSE l.reported_ntt=l.actual_ntt END AS occurrence_ntt_concordant\n   FROM lineage l JOIN psm p USING(psm_id) JOIN attribution a ON a.psm_id=l.psm_id AND a.ordinal=l.attribution_ordinal\n   LEFT JOIN mapping m USING(mapping_id) LEFT JOIN site s USING(site_id) LEFT JOIN event e USING(event_id)\n   LEFT JOIN source rs ON rs.source_id=m.reference_source_id\n   ORDER BY p.run_id,p.source_locator,a.ordinal,l.mapping_id,l.event_id"
def export_tables(db,stage,specs,sources):
 queries={
 'RAW_TO_SITE_LINEAGE.tsv':LINEAGE_SQL,
 'IMPORT_AUDIT_LEDGER.tsv':'SELECT * FROM audit ORDER BY source_id,unit,source_locator',
 'INVOCATION_MEMBERS.tsv':'SELECT * FROM invocation_member ORDER BY invocation_id,path_hint',
 'SOURCE_USAGE.tsv':'SELECT * FROM source_usage ORDER BY source_id,owner_kind,owner_id,role',
 'SOURCE_ALIASES.tsv':'SELECT * FROM source_alias ORDER BY alias_key',
 'UNION_CONFIDENCE.tsv':'SELECT family_id,psm_id,source_id,source_locator,member_path,q,q_uncorrected,pep FROM union_confidence ORDER BY family_id,psm_id',
 'EXTERNAL_MEMBERS.tsv':'SELECT * FROM external_member ORDER BY invocation_id,path_hint',
 'DIAGNOSTICS.tsv':'SELECT * FROM diagnostic ORDER BY diagnostic_id',
 'NATIVE_ORIGIN_MANIFEST.tsv':'SELECT * FROM source ORDER BY source_id',
 'UNRESOLVED_LINKS.tsv':"SELECT * FROM diagnostic WHERE code IN ('UNRESOLVED_PSM','PSM_COLLISION','SEQUENCE_NOT_IN_FASTA','FILTERED_WITHOUT_FULL','UNION_ALIAS_UNRESOLVED','UNION_MEMBER_UNAVAILABLE','UNION_PSM_UNRESOLVED') ORDER BY diagnostic_id"}
 for name,query in queries.items():table_tsv(db,stage/name,query)
 ledgers=[Ledger(**dict(r),complete=True) for r in db.execute("SELECT source_id,unit,count(*) AS expected,sum(disposition='retained') AS retained,sum(disposition='excluded') AS excluded,sum(disposition='quarantined') AS quarantined,sum(disposition='rejected') AS rejected FROM audit GROUP BY source_id,unit ORDER BY source_id,unit")]
 units={'pepxml':['query','psm_hit'],'psms_full':['full_validation_row'],'psms_filtered':['filtered_validation_row'],'union_psms':['union_validation_row'],'fasta':['protein_record'],'peptide':['auxiliary_peptide'],'protein':['auxiliary_protein'],'protein_group':['auxiliary_protein_group'],'log':['metadata'],'command':['metadata'],'input_list':['metadata'],'done':['metadata']}
 seen={(l.source_id,l.unit) for l in ledgers}
 for s in specs:
  for unit in units[s.role]:
   if (sources[s.key],unit) not in seen:ledgers.append(Ledger(source_id=sources[s.key],unit=unit,expected=0,complete=True));seen.add((sources[s.key],unit))
 ledgers.sort(key=lambda x:(x.source_id,x.unit))
 with (stage/'IMPORT_AUDIT_SUMMARY.tsv').open('w',newline='') as f:
  w=csv.DictWriter(f,fieldnames=list(Ledger.model_fields),delimiter='\t',lineterminator='\n');w.writeheader();w.writerows(l.model_dump() for l in ledgers)
 return ledgers,sorted([*queries,'IMPORT_AUDIT_SUMMARY.tsv','IMPORT_PARAMETERS.json','native.sqlite'])
