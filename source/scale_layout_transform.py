"""Viewer-only scaling and semantic labels. Frozen import/core sources unchanged."""
def transform(name,s):
    if name=='stage35_reader':
        s=s.replace('MAX_SITE_ROWS = 50_000\n','')
        s=s.replace('            LIMIT ?\n','')
        a=s.index('        with self.connect() as con:\n            source =')
        b=s.index('        full = ',a)
        block=s[s.index('            seq = raw.pop("sequence")',a):b].rstrip('\n')
        s=s[:a]+'        records = []\n        candidate_count = 0\n        # Read one joined row at a time; retain compact context, not source sequences.\n        with self.connect() as con:\n            for row in con.execute(sql, params):\n                candidate_count += 1\n                raw = dict(row)\n'+'\n'.join('    '+line if line else '' for line in block.splitlines())+'\n\n'+s[b:]
        return s.replace('len(source)', 'candidate_count')
    if name=='stage34_1_presentation':
        return s.replace('{name} · {primary_accession}', '{name} ({primary_accession})')
    if name in ('studio_app_stage50','studio_app_universal','stage39_ui','stage41_2_ui'):
        changes={
            'Blue is relatively more frequent; orange is less.':'Plum is relatively more frequent; bronze is less.',
            'Synthetic example · not experimental data or measured confidence.':'Synthetic example. Not experimental data or measured confidence.',
            'Technical provenance · original records':'Original records and provenance',
            'All positions and residues · exact quantities':'Exact quantities for all positions and residues',
            'A · Observed sequence profile (inspected motif)':'Observed sequence profile',
            'B · Protocol-aware reference profile (inspected motif)':'Protocol-aware reference profile',
            'Unrestricted background · position differences':'Position differences in the unrestricted background',
            'Unrestricted background · joint P1/P1′ pairs':'Joint P1/P1′ pairs in the unrestricted background',
            'Known cleavage sites · MEROPS':'Known cleavage sites (MEROPS)',
            'Known sites · MEROPS':'Known sites (MEROPS)',
            'Rank joint pairs · unrestricted baseline':'Rank joint pairs in the unrestricted baseline',
            ' · Results use committed settings, not unsubmitted edits.':'. Results use committed settings, not unsubmitted edits.',
            ' · dump-internal release identity not verified.':'. Release identity inside the dump is not verified.',
            'matching physical sites · ':'matching physical sites. ',
            '25 sites per page · counts':'25 sites per page; counts',
            'Motif detail · ':'Motif detail: ',
            ' · bond ':' / bond ',
            '· bond ':'/ bond ',
            ' · Hide explicit decoys:':' | Hide explicit decoys:',
            ' · protein ID:':'; protein ID:',
            ' · reference source:':'; reference source:',
        }
        for a,b in changes.items():s=s.replace(a,b)
        # Remaining delimiters here separate metadata, not content. Use ordinary punctuation.
        s=s.replace(' · ', '; ').replace('· ', ' / ')
        if name in ('studio_app_stage50','studio_app_universal'):
            s=s.replace('st.subheader(f\'{protein_name(site.get("accession"), site.get("description"))} / bond {pos}\')', 'st.subheader(protein_name(site.get("accession"), site.get("description")))\n    st.write(f"Cleavage bond {pos}")')
        if name=='stage41_2_ui':
            s=s.replace('st.code(f\'{r["accession"]}; {r["bond0"]}; {r["cleavage_pair"]}\',language=None)', 'st.subheader(f\'{r["uniprot_accession"] or r["accession"]} — bond {r["bond0"]}\')\n        st.write(f\'Cleavage pair: {r["cleavage_pair"]}\')')
        return s
    return s
