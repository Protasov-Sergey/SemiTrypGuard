"""Pure Stage 3.5 sequence-logo presentation (no plotting dependency)."""

from collections import defaultdict
from html import escape

from .stage35_reader import POSITIONS


def _residue_color(residue):
    if residue in "KRH":
        return "#d85253"  # basic
    if residue in "DE":
        return "#30996e"  # acidic
    if residue in "STNQ":
        return "#d08d21"  # polar
    if residue in "AVILMFWY":
        return "#376fba"  # hydrophobic/aromatic
    return "#77749a"      # C, G, P and other recorded letters


def frequency_logo_svg(frequencies, n_full):
    """Frequency-scaled stacked letters; one full-window site has unit weight.

    This is not a background-adjusted information-content logo. All eight
    columns have the same explicit denominator, including when a residue is
    absent in one column. Input values are never interpreted as HTML.
    """
    if type(n_full) is not int or n_full < 0:
        raise ValueError("n_full must be a nonnegative integer")
    if n_full == 0:
        return None
    buckets = defaultdict(list)
    for row in frequencies:
        position, residue, count = (
            row["position"], row["residue"], row["site_count"]
        )
        if position not in POSITIONS or not isinstance(residue, str) or len(residue) != 1:
            raise ValueError("Invalid residue/position in motif logo")
        if not "A" <= residue <= "Z" or type(count) is not int or not 0 <= count <= n_full:
            raise ValueError("Invalid residue count in motif logo")
        buckets[position].append((residue, count))

    parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" '
        'viewBox="0 0 1010 380" preserveAspectRatio="xMidYMid meet" '
        'role="img" aria-label="Site-weighted P4 to P4 prime residue frequency logo" '
        'style="display:block;width:100%;height:auto;max-width:1010px;'
        'background:white;border-radius:8px">',
        '<rect x="0" y="0" width="1010" height="380" fill="white"/>',
        '<defs><clipPath id="motif_plot_clip">'
        '<rect x="70" y="59" width="930" height="213"/>'
        '</clipPath></defs>',
        '<text x="13" y="19" font-family="Arial,sans-serif" font-size="14" '
        'fill="#30343c">Site-weighted residue frequency (complete windows)</text>',
        '<text x="290" y="42" font-family="Arial,sans-serif" font-size="14" '
        'text-anchor="middle" fill="#526070">N-terminal side · P4 to P1</text>',
        '<text x="760" y="42" font-family="Arial,sans-serif" font-size="14" '
        'text-anchor="middle" fill="#526070">C-terminal side · P1′ to P4′</text>',
    ]
    for value in (0, 0.25, 0.5, 0.75, 1):
        y = 272 - 208 * value
        parts.append(
            f'<line x1="70" x2="990" y1="{y:.1f}" y2="{y:.1f}" '
            'stroke="#e3e6ea" stroke-width="1"/>'
            f'<text x="60" y="{y + 4:.1f}" text-anchor="end" '
            'font-family="Arial,sans-serif" font-size="12" fill="#60636b">'
            f'{value:.2g}</text>'
        )
    labels = []
    parts.append('<g clip-path="url(#motif_plot_clip)">')
    for index, position in enumerate(POSITIONS):
        center = 123 + index * 116
        bottom = 272.0
        display_position = position.replace("'", "′")
        for residue, n in sorted(buckets[position], key=lambda r: (r[1], r[0])):
            height = n / n_full * 208
            if height == 0:
                continue
            # A 100px glyph is ~73px high; scaling gives a true stacked letter
            # logo with height proportional to the site frequency.
            scale_y = height / 73
            parts.append(
                f'<g transform="translate({center},{bottom:.4f}) scale(0.88,{scale_y:.5f})">'
                f'<title>{escape(display_position)} {escape(residue)}: {n}/{n_full}</title>'
                f'<text x="0" y="0" text-anchor="middle" '
                'font-family="Arial,sans-serif" font-size="100" font-weight="800" '
                f'fill="{_residue_color(residue)}">{escape(residue)}</text></g>'
            )
            bottom -= height
        label_weight = "800" if index in (3, 4) else "500"
        label_color = "#bb3b40" if index in (3, 4) else "#30343c"
        labels.append(
            f'<text x="{center}" y="299" text-anchor="middle" '
            'font-family="Arial,sans-serif" font-size="17" '
            f'font-weight="{label_weight}" '
            f'fill="{label_color}">'
            f'{escape(display_position)}</text>'
        )
    parts.append('</g>')
    parts.extend(labels)
    # The bond divides P1 and P1′, not the two residues of any one column.
    parts.append(
        '<line x1="529" x2="529" y1="57" y2="309" '
        'stroke="#bb3b40" stroke-width="1.8" stroke-dasharray="6 5"/>'
        '<text x="529" y="325" text-anchor="middle" '
        'font-family="Arial,sans-serif" font-size="13" '
        'fill="#bb3b40">cleavage bond</text>'
    )
    parts.append(
        f'<text x="980" y="357" text-anchor="end" '
        'font-family="Arial,sans-serif" font-size="13" fill="#60636b">'
        f'n = {n_full:,} distinct complete-window sites</text></svg>'
    )
    return "".join(parts)


def motif_site_table_rows(records):
    """Compact display only; raw source identifiers remain in exports."""
    return [
        {
            "Protein": r["accession"] or "Unknown source reference",
            "Bond": r["bond0"],
            "P4–P4′": r["window_P4_P4p"] or "Context unavailable",
            "Context": r["window_status"] or r["context_status"],
            "Reference": (
                "Explicit decoy" if r["is_decoy"] == 1
                else "Recorded target" if r["is_decoy"] == 0
                else "Unknown status"
            ),
        }
        for r in records
    ]
