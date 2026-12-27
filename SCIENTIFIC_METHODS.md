# Scientific methods and scope

SemiTrypGuard preserves the distinction between peptide-spectrum matches,
mapped physical cleavage sites, analytical events and supporting evidence.
Input interpretation follows the accepted import contracts and supplied
FASTA and digestion/search protocol. Sequence context and motif comparisons
use the corresponding reference definitions in the application Methods.

MEROPS interpretation distinguishes exact site matches and evidence classes.
Substrate organism is a filter on evidence, not a change to the underlying
target-site denominator. Coverage categories are exclusive; cumulative
counts represent increasingly restrictive evidence criteria. Matrix and
Network display ranked subsets; selected-protease exports use the complete
filtered associations. The stable protease identifier is the MEROPS key.
Site explorer displays site-level relationships rather than an independent
statistical test. External association tools do not prove cleavage.

The PXD049007 example contains a previously accepted analytical database.
The release checks its bytes and scientific controls, not a new inference
from raw spectra or an independent estimate of biological accuracy.
The frozen algorithms and detailed historical contracts are in source/.
