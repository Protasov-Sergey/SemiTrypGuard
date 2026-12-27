"""Protocol-aware labeling over the frozen Stage 3.6 composition heatmap."""

from xml.etree import ElementTree

from .stage36_presentation import composition_heatmap_svg


def protocol_heatmap_svg(comparison):
    svg = composition_heatmap_svg(comparison)
    if svg is None:
        return None
    old = b"Observed \xe2\x88\x92 matched opportunities (percentage points)"
    new = b"Observed \xe2\x88\x92 sequence-eligible opportunities (pp)"
    if old not in svg:
        raise ValueError("Stage 3.6 heatmap title changed unexpectedly")
    svg = svg.replace(old, new)
    svg = svg.replace(
        b"Exact protein-matched expectation \xc2\xb7 descriptive, not a significance test",
        b"Exact within-protein sequence eligibility \xc2\xb7 no inferential significance",
    )
    ElementTree.fromstring(svg)
    return svg
