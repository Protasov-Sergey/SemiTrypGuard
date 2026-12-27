import sys,unittest,os
from pathlib import Path
HERE=Path(__file__).resolve().parent
P=Path(os.environ.get('STG_STAGE50',str(HERE.parent/'stage50_import_20261212')))
sys.path[:0]=[str(HERE/'universal_ui'),str(P)]
from stage37_reader import ProtocolSettings,theoretical_partner,tryptic_bonds,nearest_tryptic_stratum
from stage39_analysis import scenario_settings
class ProtocolTests(unittest.TestCase):
    def test_initiator_only_N_anchor(self):
        seq='MAAAAAAAAAAAAA';cuts=tryptic_bonds(seq);base=ProtocolSettings(5,5,0,True,True,True,False);clip=ProtocolSettings(5,5,0,True,True,True,True)
        self.assertFalse(theoretical_partner(seq,6,cuts,base,'semi_C')['eligible']);self.assertTrue(theoretical_partner(seq,6,cuts,clip,'semi_C')['eligible']);self.assertFalse(theoretical_partner(seq,6,cuts,clip,'semi_N')['eligible']);self.assertEqual(nearest_tryptic_stratum(6,cuts),'no_kr_cut')
    def test_no_M_no_anchor(self):
        seq='AAAAAAAAAAAAAA';r=ProtocolSettings(5,5,0,True,True,True,True);self.assertFalse(theoretical_partner(seq,6,(),r,'semi_C')['eligible'])
    def test_sensitivity_preserves_clip(self):
        r=ProtocolSettings(7,50,2,True,True,True,True);self.assertTrue(all(x.allow_initiator_m_clip for _,x in scenario_settings(r)))
    def test_clip_not_counted_as_missed_cut(self):
        seq='MAAAAAAAAAAAAA';r=ProtocolSettings(6,6,0,True,True,True,True);self.assertTrue(theoretical_partner(seq,6,(),r,'semi_C')['eligible']);self.assertEqual(theoretical_partner(seq,6,(),r,'semi_C')['minimum_missed_cleavages'],0)
if __name__=='__main__':unittest.main()
