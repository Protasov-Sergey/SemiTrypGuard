import io, json, tempfile, unittest
from pathlib import Path
from stg_identification_intake import *

class IntakeTests(unittest.TestCase):
    def row(self,**kw):
        x={k:'' for k in FIELDS};x.update(run_id='r',spectrum_id='s.1.1.2',peptide_sequence='ACDEK',charge='2',primary_protein='sp|P12345|ENTRY',mapped_proteins_json='[]',start1='3',end1='7',prev_aa='A',next_aa='P',reported_ntt='1',reported_missed_cleavages='0',is_decoy='false',is_contaminant='false',is_unique='true',source_engine='external',source_sha256='0'*64,source_record_number='1');x.update(kw);return x
    def setUp(self):self.seq={'sp|P12345|ENTRY':'MAACDEKPLK'}
    def test_strict_trypsin(self):
        self.assertEqual(inspect(self.row(),self.seq,rule())[5],('sp|P12345|ENTRY',2,'semi_N'))
    def test_proline_protection(self):
        self.assertEqual(inspect(self.row(),self.seq,rule(nocut='P'))[0],'primary_ntt_disagreement')
    def test_initiator_M(self):
        s={'sp|P12345|ENTRY':'MACDEKPLK'};x=self.row(start1='2',end1='6',prev_aa='M',reported_ntt='2')
        self.assertEqual(inspect(x,s,rule())[0],'primary_ntt_disagreement');self.assertEqual(inspect(x,s,rule(clip=True))[0],'primary_concordant')
    def test_alternative_IL(self):
        x=self.row(peptide_sequence='AIDEK',mapped_proteins_json='["ALT"]');s={'sp|P12345|ENTRY':'MAAIDEKPLK','ALT':'MAALDEKPLK'}
        y=inspect(x,s,rule());self.assertEqual(y[6],{'IL_only':1});self.assertEqual(y[7][0][2],[[3,7,'IL_only',1]])
    def test_primary_IL_not_exact(self):
        self.assertEqual(inspect(self.row(peptide_sequence='AIDEK'),{'sp|P12345|ENTRY':'MAALDEKPLK'},rule())[0],'primary_sequence_mismatch')
    def test_wrong_flank(self):self.assertEqual(inspect(self.row(prev_aa='K'),self.seq,rule())[0],'primary_flank_mismatch')
    def test_decoy_and_unknown(self):
        for state in ('true','unknown'):
            y=inspect(self.row(is_decoy=state),self.seq,rule());self.assertEqual(y[0],'primary_not_target_noncontaminant');self.assertIsNone(y[4])
    def test_no_fake_confidence(self):
        self.assertEqual(self.row()['reported_qvalue'],'');self.assertEqual(inspect(self.row(reported_probability='0.99'),self.seq,rule())[0],'primary_concordant')
        with self.assertRaises(ValueError):inspect(self.row(reported_qvalue='NaN'),self.seq,rule())
    def test_duplicates(self):
        with self.assertRaisesRegex(ValueError,'Duplicate spectrum'):evaluate([self.row(),self.row(source_record_number='2')],self.seq,rule())
        with self.assertRaisesRegex(ValueError,'Duplicate source locator'):evaluate([self.row(),self.row(spectrum_id='t')],self.seq,rule())
    def test_no_alt_promotion(self):
        y=inspect(self.row(reported_ntt='2',mapped_proteins_json='["ALT"]'),{**self.seq,'ALT':'MKACDEKPLK'},rule());self.assertEqual(y[0],'primary_ntt_disagreement');self.assertIsNone(y[4]);self.assertEqual(y[7][0][2][0][-1],2)
    def test_roundtrip(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/'p.tsv';x=self.row(reported_qvalue='0.00001');r={v:x[k] for k,v in FP.items()};r['Mapped Proteins']='';
            with p.open('w',newline='') as f:w=csv.DictWriter(f,fieldnames=sorted(r),delimiter='\t');w.writeheader();w.writerow(r)
            result,_,_=from_fragpipe(p,'r',self.seq,rule(),Path(td)/'u.tsv',Path(td)/'diag');self.assertEqual(result['roundtrip'],'PASS');self.assertEqual(list(universal_rows(Path(td)/'u.tsv'))[0]['reported_qvalue'],'0.00001')
    def test_unsafe_archive(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/'bad.tar.gz'
            with tarfile.open(p,'w:gz') as t:
                m=tarfile.TarInfo('../evil');m.size=1;t.addfile(m,io.BytesIO(b'x'))
            with self.assertRaisesRegex(ValueError,'Unsafe'):unpack_recovery(p,Path(td))
if __name__=='__main__':unittest.main()
