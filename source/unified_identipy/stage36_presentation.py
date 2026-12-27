"""Read-only SVG of observed minus matched-opportunity composition."""

import math
from xml.etree import ElementTree
from xml.sax.saxutils import escape

from .stage35_reader import POSITIONS
from .stage36_reader import STANDARD_RESIDUES


def svg_for_streamlit(svg):
    """Pass SVG markup as *text* to Streamlit, never as Pillow image bytes.

    Stage 3.5.1 already renders SVG markup strings successfully. Streamlit's
    image-marshalling path interprets raw bytes as raster images and invokes
    PIL.Image.open, which raises UnidentifiedImageError for an SVG payload.
    Keep the original bytes for exact SVG downloads; only the UI call needs
    the decoded markup string.
    """
    if isinstance(svg, bytes):
        svg = svg.decode("utf-8", errors="strict")
    if not isinstance(svg, str) or not svg.startswith('<svg xmlns="http://www.w3.org/2000/svg"'):
        raise ValueError("Expected full SVG markup")
    if ElementTree.fromstring(svg).tag != "{http://www.w3.org/2000/svg}svg":
        raise ValueError("Expected SVG root element")
    return svg


def _color(diff, maximum):
    """Divergent colors with white at zero; scales explicitly to this view."""
    intensity = min(1.0, abs(diff) / maximum) if maximum > 0 else 0.0
    intensity = 0.12 + 0.76 * intensity if abs(diff) >= 0.005 else 0.0
    base = (26, 135, 166) if diff >= 0 else (214, 100, 45)
    return "#" + "".join(
        f"{round(255 * (1 - intensity) + c * intensity):02x}" for c in base
    )


def composition_heatmap_svg(comparison):
    """20+ residue rows x P4...P4' columns; no inferred significance."""
    if not comparison["n_observed_complete_sites"]:
        return None
    lookup = {
        (row["position"], row["residue"]): row
        for row in comparison["comparison_rows"]
    }
    alphabet = sorted({row["residue"] for row in comparison["comparison_rows"]})
    # Canonical residues first; retain noncanonical letters from source, if any.
    alphabet = [aa for aa in STANDARD_RESIDUES if aa in alphabet] + [
        aa for aa in alphabet if aa not in STANDARD_RESIDUES
    ]
    diffs = [
        abs(row["difference_percentage_points"])
        for row in comparison["comparison_rows"]
        if row["difference_percentage_points"] is not None
    ]
    maximum = max(diffs, default=0.0)
    x0, y0, cw, ch = 162, 139, 105, 30
    width, height = 1030, 213 + ch * len(alphabet)
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" '
        'role="img" aria-label="Amino acid composition difference heatmap">',
        f'<rect width="{width}" height="{height}" fill="white"/>',
        '<text x="22" y="35" font-family="Arial,sans-serif" font-size="20" '
        'font-weight="bold" fill="#253241">Observed − matched opportunities (percentage points)</text>',
        '<text x="22" y="59" font-family="Arial,sans-serif" font-size="12" '
        'fill="#526376">Exact protein-matched expectation · descriptive, not a significance test</text>',
        f'<text x="22" y="80" font-family="Arial,sans-serif" font-size="12" '
        f'fill="#526376">n = {comparison["n_observed_complete_sites"]:,} complete-window '
        f'sites · {comparison["n_selected_source_scoped_proteins"]:,} source-scoped proteins</text>',
    ]
    for i, pos in enumerate(POSITIONS):
        cx = x0 + i * cw + cw / 2
        color = "#bb3242" if i in (3, 4) else "#263746"
        parts.append(
            f'<text x="{cx}" y="118" text-anchor="middle" font-weight="bold" '
            f'font-size="14" font-family="Arial,sans-serif" fill="{color}">'
            f'{escape(pos.replace(chr(39), "′"))}</text>'
        )
    # Consistent boundary location between P1 and P1'.
    cleavage_x = x0 + 4 * cw
    parts.append(
        f'<line x1="{cleavage_x}" y1="125" x2="{cleavage_x}" '
        f'y2="{y0 + ch * len(alphabet)}" stroke="#bd4b50" stroke-width="2" '
        'stroke-dasharray="4 4"/>'
    )
    for j, aa in enumerate(alphabet):
        cy = y0 + j * ch
        parts.append(
            f'<text x="140" y="{cy + 20}" text-anchor="end" '
            f'font-family="Arial,sans-serif" font-size="14" '
            f'font-weight="bold" fill="#283b4a">{escape(aa)}</text>'
        )
        for i, pos in enumerate(POSITIONS):
            x = x0 + i * cw + 3
            row = lookup[(pos, aa)]
            delta = row["difference_percentage_points"]
            if delta is None or not math.isfinite(delta):
                return None
            fill = _color(delta, maximum)
            label = f"{delta:+.1f}" if abs(delta) >= 0.05 else "0.0"
            parts.append(
                f'<rect x="{x}" y="{cy}" width="{cw - 6}" '
                f'height="{ch - 3}" rx="3" fill="{fill}"/>'
            )
            parts.append(
                f'<text x="{x + (cw - 6) / 2}" y="{cy + 19}" '
                f'text-anchor="middle" font-family="Arial,sans-serif" '
                f'font-size="12" fill="#1d303e">{label}</text>'
            )
    fy = y0 + ch * len(alphabet) + 27
    parts.extend([
        f'<rect x="26" y="{fy - 12}" width="14" height="12" fill="#1a87a6"/>',
        f'<text x="47" y="{fy - 2}" font-size="12" font-family="Arial,sans-serif" '
        'fill="#384857">More frequent than opportunity reference</text>',
        f'<rect x="384" y="{fy - 12}" width="14" height="12" fill="#d6642d"/>',
        f'<text x="406" y="{fy - 2}" font-size="12" font-family="Arial,sans-serif" '
        'fill="#384857">Less frequent than opportunity reference</text>',
        f'<text x="26" y="{fy + 20}" font-size="11" font-family="Arial,sans-serif" '
        f'fill="#5c6570">Full-scale color = ±{maximum:.1f} percentage points; '
        'fixed motif positions are expected to match.</text>',
        '</svg>',
    ])
    return "".join(parts).encode("utf-8")


def top_composition_shifts(rows, limit=12):
    """Rank largest absolute deltas without significance language."""
    candidates = [
        r for r in rows
        if r["difference_percentage_points"] is not None
        and not r["motif_constraint"].startswith("fixed:")
    ]
    order = {name: idx for idx, name in enumerate(POSITIONS)}
    candidates.sort(key=lambda r: (
        -abs(r["difference_percentage_points"]),
        order[r["position"]], r["residue"],
    ))
    return [{
        "Position": r["position"],
        "Residue": r["residue"],
        "Observed %": round(100 * r["observed_fraction"], 2),
        "Opportunity %": round(100 * r["expected_fraction"], 2),
        "Difference (pp)": round(r["difference_percentage_points"], 2),
        "Observed sites": r["observed_sites"],
    } for r in candidates[:limit]]
