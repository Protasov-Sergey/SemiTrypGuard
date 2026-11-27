"""Pure, testable Stage 3.4 labels and static protein-position schematic."""

from html import escape


CLASS_LABELS = {
    "semi_N": "Semi-tryptic N terminus",
    "semi_C": "Semi-tryptic C terminus",
    "fully_tryptic_control": "Fully tryptic control",
    "fully_tryptic": "Fully tryptic control",
    "native_terminus_control": "Native terminus control",
}


def label_for_class(name):
    return CLASS_LABELS.get(name, name)


def protein_track_html(sites, sequence_length, selected_id,
                       selected_bond=None):
    """HTML with exact bond0 proportional positions, not a sequence inference.

    Only render a track for an independently verified source sequence length.
    Database-sourced labels are HTML-escaped. Excluded/out-of-range markers
    are never silently clamped to an invented coordinate.
    """
    if type(sequence_length) is not int or sequence_length <= 0:
        return None

    markers = []
    seen_selected = False
    for item in sites:
        bond = item.get("bond0")
        if type(bond) is not int or not 0 <= bond <= sequence_length:
            continue
        is_selected = item.get("site_id") == selected_id
        seen_selected |= is_selected
        classes = item.get("end_classes") or []
        color = (
            "#b45309" if is_selected else
            "#0f766e" if "semi_N" in classes else
            "#2563eb" if "semi_C" in classes else
            "#94a3b8"
        )
        label = escape(
            f"bond0={bond}; classes={', '.join(classes) or 'unclassified'}"
            + ("; selected site" if is_selected else ""), quote=True
        )
        position = 100 * bond / sequence_length
        size = 10 if is_selected else 5
        markers.append(
            f'<span title="{label}" aria-hidden="true" '
            f'style="position:absolute;left:{position:.6f}%;top:50%;'
            f'transform:translate(-50%,-50%);width:{size}px;'
            f'height:{size}px;border-radius:50%;background:{color};'
            'border:1px solid white;"></span>'
        )
    if not seen_selected and type(selected_bond) is int \
            and 0 <= selected_bond <= sequence_length:
        position = 100 * selected_bond / sequence_length
        markers.append(
            f'<span title="Selected site: bond0={selected_bond}" '
            'aria-hidden="true" style="position:absolute;'
            f'left:{position:.6f}%;top:50%;transform:translate(-50%,-50%);'
            'width:10px;height:10px;border-radius:50%;'
            'background:#b45309;border:1px solid white;"></span>'
        )
    return (
        '<div role="img" aria-label="Recorded physical site positions '
        'along the source protein; orange marks the selected bond" '
        'style="padding:14px 8px 8px 8px;">'
        '<div style="height:22px;position:relative;border-radius:6px;'
        'background:linear-gradient(180deg,#eef2f7 42%,#9ca3af 42%,'
        '#9ca3af 58%,#eef2f7 58%);">'
        + "".join(markers) + '</div>'
        '<div style="display:flex;justify-content:space-between;'
        'font-size:12px;color:#64748b;">'
        f'<span>N / bond0=0</span><span>C / bond0={sequence_length}</span>'
        '</div></div>'
    )
