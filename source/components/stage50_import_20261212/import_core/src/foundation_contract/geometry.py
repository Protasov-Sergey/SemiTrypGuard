"""Explicit analytical trypsin rule; never proves historical search-space settings."""
def trypsin_boundaries(sequence,start1,end1):
    if not (1<=start1<=end1<=len(sequence)):raise ValueError('invalid peptide interval')
    left=start1==1 or (sequence[start1-2] in 'KR' and sequence[start1-1]!='P')
    right=end1==len(sequence) or (sequence[end1-1] in 'KR' and sequence[end1]!='P')
    return left,right
