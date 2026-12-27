"""Presentation criteria for existing MEROPS reference substrate records."""
from collections import Counter
import re

import stage63_evidence as evidence

ORGANISMS = ('All organisms', 'Human', 'Other organisms', 'Unknown')


def taxonomy_id(record):
    value = str(record.get('external_taxonomy_id'))
    return value if re.fullmatch(r'[1-9][0-9]*', value) else None


def substrate_group(record):
    taxon = taxonomy_id(record)
    if taxon == '9606':
        return 'Human'
    return 'Other organisms' if taxon else 'Unknown'


def record_level(record):
    if record.get('mapping_status') != 'exact_sequence_and_site':
        return 0
    if record.get('cleavage_evidence') != 'experimental':
        return 1
    return 3 if record.get('cleavage_type') == 'physiological' else 2


def project(full, records, organism):
    if organism == ORGANISMS[0]:
        return full, records
    included = [record for record in records if record['site_id'] in full.sites
                and substrate_group(record) == organism]
    # The full Evidence instance has already validated the native flags.
    # Project flags are display counts for the selected reference substrate records.
    counts = [Counter() for _ in evidence.LEVELS]
    for record in included:
        for index in range(record_level(record)):
            counts[index][record['site_id']] += 1
    keys = ('exact_match_count', 'exact_experimental_count',
            'exact_experimental_physiological_count')
    sites = [
        dict(site, **{key: count[site_id] for key, count in zip(keys, counts)})
        for site_id, site in full.sites.items()
    ]
    return evidence.Evidence(sites, included), included
