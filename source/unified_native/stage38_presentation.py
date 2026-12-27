"""Pure SVG visuals for Stage 3.8 (no raster/plotting dependency)."""

import math
from xml.etree import ElementTree
from xml.sax.saxutils import escape

from .stage35_presentation import _residue_color
from .stage35_reader import POSITIONS
from .stage36_presentation import _color
from .stage36_reader import STANDARD_RESIDUES


def profile_logo_svg(profile_rows, denominator, title, *, observed):
    """Frequency logo for observed integer or weighted fractional reference."""
    if not isinstance(denominator, (int, float)) or not math.isfinite(denominator):
        raise ValueError("Finite logo denominator required")
    if denominator <= 0:
        return None
    by_position = {pos: [] for pos in POSITIONS}
    for row in profile_rows:
        pos, aa, fraction = row["position"], row["residue"], row["fraction"]
        if pos not in by_position or aa not in STANDARD_RESIDUES:
            raise ValueError("Noncanonical logo position/residue")
        if not isinstance(fraction, (int, float)) or not math.isfinite(fraction):
            raise ValueError("Finite logo fraction required")
        if fraction < 0 or fraction > 1 + 1e-9:
            raise ValueError("Logo fraction outside [0, 1]")
        by_position[pos].append((aa, fraction))
    for pos, letters in by_position.items():
        if not math.isclose(sum(f for _, f in letters), 1.0,
                            rel_tol=0, abs_tol=1e-7):
            raise ValueError(f"Logo frequency sum not conserved at {pos}")
    parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1010 380" '
        'preserveAspectRatio="xMidYMid meet" role="img" '
        'style="display:block;width:100%;height:auto;max-width:1010px;background:white">',
        '<rect width="1010" height="380" fill="white"/>',
        f'<text x="16" y="21" font-family="Arial,sans-serif" font-size="17" '
        f'fill="#273544">{escape(title)}</text>',
        '<text x="280" y="45" text-anchor="middle" font-size="13" '
        'font-family="Arial,sans-serif" fill="#566373">P4 to P1</text>',
        '<text x="760" y="45" text-anchor="middle" font-size="13" '
        'font-family="Arial,sans-serif" fill="#566373">P1′ to P4′</text>',
        '<defs><clipPath id="stage38_logo_clip">'
        '<rect x="68" y="62" width="930" height="211"/></clipPath></defs>',
    ]
    for value in (0, 0.25, 0.5, 0.75, 1):
        y = 272 - 208 * value
        parts.append(
            f'<line x1="70" y1="{y:.2f}" x2="990" y2="{y:.2f}" stroke="#e4e7e9"/>'
            f'<text x="58" y="{y + 4:.2f}" text-anchor="end" '
            f'font-family="Arial,sans-serif" font-size="12" '
            f'fill="#566373">{value:g}</text>'
        )
    parts.append('<g clip-path="url(#stage38_logo_clip)">')
    for i, pos in enumerate(POSITIONS):
        center, bottom = 123 + 116 * i, 272.0
        for aa, fraction in sorted(by_position[pos], key=lambda item: (item[1], item[0])):
            if fraction < 1e-12:
                continue
            height = fraction * 208
            parts.append(
                f'<g transform="translate({center},{bottom:.4f}) scale(0.88,{height / 73:.6f})">'
                f'<title>{escape(pos)} {aa}: {100 * fraction:.4f}%</title>'
                f'<text x="0" y="0" font-size="100" font-weight="800" '
                f'font-family="Arial,sans-serif" text-anchor="middle" '
                f'fill="{_residue_color(aa)}">{aa}</text></g>'
            )
            bottom -= height
    parts.append('</g>')
    for i, pos in enumerate(POSITIONS):
        center = 123 + 116 * i
        parts.append(
            f'<text x="{center}" y="300" text-anchor="middle" '
            f'font-family="Arial,sans-serif" font-size="17" '
            f'font-weight="{800 if i in (3, 4) else 500}" '
            f'fill="{"#be3c4b" if i in (3, 4) else "#30343c"}">'
            f'{escape(pos.replace(chr(39), "′"))}</text>'
        )
    amount = f"{int(denominator):,} distinct sites" if observed else (
        f"{denominator:,.3f} exact expected site-weight equivalents"
    )
    parts.extend([
        '<line x1="529" y1="55" x2="529" y2="310" '
        'stroke="#be3c4b" stroke-width="2" stroke-dasharray="5 5"/>',
        '<text x="529" y="329" text-anchor="middle" '
        'font-family="Arial,sans-serif" font-size="12" '
        'fill="#be3c4b">cleavage bond</text>',
        f'<text x="980" y="355" text-anchor="end" font-size="13" '
        f'font-family="Arial,sans-serif" fill="#566373">{amount}</text>',
        '</svg>',
    ])
    markup = "".join(parts)
    ElementTree.fromstring(markup)
    return markup


def pair_difference_svg(exploration):
    """20 x 20 joint P1|P1′ descriptive delta heatmap."""
    if not exploration["n_eligible_observed_sites"]:
        return None
    rows = exploration["pair_rows"]
    by_pair = {(r["P1"], r["P1_prime"]): r for r in rows}
    if len(by_pair) != 400:
        raise ValueError("Expected all 400 canonical P1/P1′ pairs")
    diffs = [r["difference_percentage_points"] for r in rows]
    if any(x is None or not math.isfinite(x) for x in diffs):
        raise ValueError("Finite joint-pair differences required")
    maximum = max(map(abs, diffs), default=0.0)
    x0, y0, cw, ch = 140, 118, 45, 31
    width, height = 1080, 800
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" '
        'role="img" aria-label="Observed minus expected P1 and P1 prime motif pairs">',
        f'<rect width="{width}" height="{height}" fill="white"/>',
        '<text x="23" y="32" font-family="Arial,sans-serif" font-size="20" '
        'font-weight="bold" fill="#243444">P1|P1′ pairs: observed − expected (pp)</text>',
        f'<text x="23" y="54" font-family="Arial,sans-serif" font-size="12" '
        f'fill="#576775">n = {exploration["n_eligible_observed_sites"]:,} sites; '
        'unrestricted, protein-matched protocol reference</text>',
        '<text x="605" y="79" text-anchor="middle" '
        'font-family="Arial,sans-serif" font-size="15" '
        'font-weight="bold" fill="#34485c">P1′ (right of cleavage bond)</text>',
    ]
    for j, aa in enumerate(STANDARD_RESIDUES):
        center = x0 + j * cw + cw / 2
        parts.append(
            f'<text x="{center}" y="106" font-family="Arial,sans-serif" '
            f'font-size="13" text-anchor="middle" fill="#364b59">{aa}</text>'
        )
        row_y = y0 + j * ch
        parts.append(
            f'<text x="126" y="{row_y + 20}" '
            f'text-anchor="end" font-size="13" '
            f'font-family="Arial,sans-serif" fill="#364b59">{aa}</text>'
        )
        for i, other in enumerate(STANDARD_RESIDUES):
            delta = by_pair[(aa, other)]["difference_percentage_points"]
            x = x0 + i * cw
            label = f"{delta:+.1f}" if abs(delta) >= 0.05 else "0"
            parts.append(
                f'<rect x="{x + 2}" y="{row_y + 1}" width="{cw - 4}" '
                f'height="{ch - 3}" rx="3" fill="{_color(delta, maximum)}"/>'
                f'<text x="{x + cw / 2}" y="{row_y + 20}" font-size="11" '
                f'font-family="Arial,sans-serif" text-anchor="middle" '
                f'fill="#233747">{label}</text>'
            )
    parts.extend([
        '<text x="37" y="428" transform="rotate(-90 37 428)" '
        'text-anchor="middle" font-size="15" font-weight="bold" '
        'font-family="Arial,sans-serif" fill="#34485c">'
        'P1 (left of cleavage bond)</text>',
        '<rect x="26" y="757" width="16" height="14" fill="#1a87a6"/>',
        '<text x="48" y="769" font-size="12" font-family="Arial,sans-serif" '
        'fill="#4a5664">More frequent than reference</text>',
        '<rect x="400" y="757" width="16" height="14" fill="#d6642d"/>',
        '<text x="422" y="769" font-size="12" font-family="Arial,sans-serif" '
        'fill="#4a5664">Less frequent than reference</text>',
        f'<text x="1056" y="769" text-anchor="end" font-size="12" '
        f'font-family="Arial,sans-serif" fill="#4a5664">±{maximum:.2f} pp scale</text>',
        '</svg>',
    ])
    markup = "".join(parts)
    ElementTree.fromstring(markup)
    return markup


def ranked_pairs(pair_rows, limit=25, minimum_observed=3):
    """Descriptive sorting; count floor is a display rule, not a test."""
    if type(minimum_observed) is not int or minimum_observed < 0:
        raise ValueError("Nonnegative integer display count floor required")
    order = sorted(
        (r for r in pair_rows if r["observed_sites"] >= minimum_observed
         and r["difference_percentage_points"] is not None),
        key=lambda r: (
            -r["difference_percentage_points"], -r["observed_sites"], r["motif"],
        ),
    )
    return [{
        "Motif": r["motif"],
        "Observed sites": r["observed_sites"],
        "Expected sites": round(r["expected_sites_exact"], 3),
        "Observed %": round(100 * r["observed_fraction"], 3),
        "Expected %": round(100 * r["expected_fraction"], 3),
        "Difference (pp)": round(r["difference_percentage_points"], 3),
        "Observed/expected": (
            round(r["observed_to_expected_ratio"], 3)
            if r["observed_to_expected_ratio"] is not None else None
        ),
    } for r in order[:limit]]
