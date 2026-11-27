"""Markdown and PDF exporters for generated SpecTalk requirements documents."""

from __future__ import annotations

from typing import Any

from fpdf import FPDF


def _ascii_safe(text: Any) -> str:
    """Normalize common Unicode punctuation for built-in PDF core fonts."""
    s = str(text or "")
    replacements = {
        "\u2014": "--",
        "\u2013": "-",
        "\u2018": "'",
        "\u2019": "'",
        "\u201c": '"',
        "\u201d": '"',
        "\u2022": "-",
        "\u2026": "...",
        "\u00a0": " ",
    }
    for src, dst in replacements.items():
        s = s.replace(src, dst)
    return s.encode("latin-1", "replace").decode("latin-1")


def spec_to_markdown(spec: dict[str, Any]) -> str:
    """Render a structured requirements spec dict as clean Markdown."""
    title = spec.get("project_title") or "Software Requirements Specification"
    lines: list[str] = [f"# {title}", "", "## Summary", spec.get("summary") or "_Not provided._", ""]

    # User Roles
    lines.append("## User Roles & Permissions")
    roles = spec.get("user_roles") or []
    if roles:
        for r in roles:
            perms = ", ".join(r.get("permissions") or []) or "Standard access"
            lines.append(f"- **{r.get('role', 'User')}**: {r.get('description', '')} _(Permissions: {perms})_")
    else:
        lines.append("- _No user roles specified._")
    lines.append("")

    # Feature List
    lines.append("## Feature List")
    features = spec.get("feature_list") or []
    if features:
        lines.append("| Feature | Priority | Description |")
        lines.append("| --- | --- | --- |")
        for f in features:
            name = str(f.get("name", "")).replace("|", "\\|")
            prio = str(f.get("priority", "Must-have")).replace("|", "\\|")
            desc = str(f.get("description", "")).replace("|", "\\|")
            lines.append(f"| {name} | {prio} | {desc} |")
    else:
        lines.append("- _No features specified._")
    lines.append("")

    # Data Fields
    lines.append("## Data Model & Fields")
    entities = spec.get("data_fields") or []
    if entities:
        for e in entities:
            fields = ", ".join(f"`{fld}`" for fld in (e.get("fields") or [])) or "_TBD_"
            notes = f" — {e['notes']}" if e.get("notes") else ""
            lines.append(f"- **{e.get('entity', 'Entity')}**: {fields}{notes}")
    else:
        lines.append("- _No data entities specified._")
    lines.append("")

    # Integrations
    lines.append("## Integrations")
    integrations = spec.get("integrations") or []
    if integrations:
        for item in integrations:
            lines.append(f"- **{item.get('name', 'Integration')}**: {item.get('purpose', '')}")
    else:
        lines.append("- None specified.")
    lines.append("")

    # Timeline & Budget
    tb = spec.get("timeline_and_budget") or {}
    lines.append("## Timeline & Budget")
    lines.append(f"- **Deadline:** {tb.get('deadline') or 'Not specified'}")
    lines.append(f"- **Budget:** {tb.get('budget') or 'Not specified'}")
    if tb.get("constraints"):
        lines.append(f"- **Constraints:** {tb['constraints']}")
    lines.append("")

    # Priorities
    prio = spec.get("priorities") or {}
    lines.append("## Priorities")
    mvp = prio.get("mvp_scope") or []
    p2 = prio.get("phase_2") or []
    lines.append("### MVP (Phase 1)")
    lines.extend([f"- {item}" for item in mvp] or ["- _Not defined._"])
    lines.append("")
    lines.append("### Phase 2 / Later")
    lines.extend([f"- {item}" for item in p2] or ["- _None listed._"])
    lines.append("")

    # Open Questions
    lines.append("## Open Questions")
    oq = spec.get("open_questions") or []
    lines.extend([f"- {q}" for q in oq] or ["- No open questions remaining."])
    lines.append("")

    return "\n".join(lines)


class _SpecPDF(FPDF):
    def header(self) -> None:
        self.set_font("Helvetica", "B", 9)
        self.set_text_color(110, 118, 129)
        self.cell(0, 6, "SpecTalk -- Software Requirements Document", align="R")
        self.ln(8)

    def footer(self) -> None:
        self.set_y(-15)
        self.set_font("Helvetica", "I", 8)
        self.set_text_color(130, 130, 130)
        self.cell(0, 10, f"Page {self.page_no()}", align="C")


def _section_heading(pdf: FPDF, title: str) -> None:
    pdf.ln(3)
    pdf.set_font("Helvetica", "B", 13)
    pdf.set_text_color(24, 34, 58)
    pdf.cell(0, 8, _ascii_safe(title), ln=True)
    pdf.set_draw_color(210, 216, 226)
    pdf.line(pdf.l_margin, pdf.get_y(), pdf.w - pdf.r_margin, pdf.get_y())
    pdf.ln(3)


def _body_text(pdf: FPDF, text: str) -> None:
    pdf.set_font("Helvetica", "", 10.5)
    pdf.set_text_color(45, 52, 64)
    pdf.multi_cell(0, 5.5, _ascii_safe(text))
    pdf.ln(1)


def _bullet(pdf: FPDF, lead: str, rest: str = "") -> None:
    pdf.set_font("Helvetica", "B", 10.5)
    pdf.set_text_color(30, 41, 59)
    line = f"- {lead}" + (f": {rest}" if rest else "")
    pdf.set_font("Helvetica", "", 10.5)
    pdf.multi_cell(0, 5.5, _ascii_safe(line))
    pdf.ln(0.5)


def spec_to_pdf(spec: dict[str, Any]) -> bytes:
    """Render a structured requirements spec dict as a downloadable PDF."""
    pdf = _SpecPDF()
    pdf.set_auto_page_break(auto=True, margin=18)
    pdf.add_page()

    title = spec.get("project_title") or "Software Requirements Specification"
    pdf.set_font("Helvetica", "B", 18)
    pdf.set_text_color(15, 23, 42)
    pdf.multi_cell(0, 9, _ascii_safe(title))
    pdf.ln(2)

    _section_heading(pdf, "Summary")
    _body_text(pdf, spec.get("summary") or "Not provided.")

    _section_heading(pdf, "User Roles & Permissions")
    roles = spec.get("user_roles") or []
    if roles:
        for r in roles:
            perms = ", ".join(r.get("permissions") or []) or "Standard access"
            _bullet(pdf, r.get("role", "User"), f"{r.get('description', '')} (Permissions: {perms})")
    else:
        _body_text(pdf, "No user roles specified.")

    _section_heading(pdf, "Feature List")
    features = spec.get("feature_list") or []
    if features:
        for f in features:
            _bullet(
                pdf,
                f"[{f.get('priority', 'Must-have')}] {f.get('name', '')}",
                f.get("description", ""),
            )
    else:
        _body_text(pdf, "No features specified.")

    _section_heading(pdf, "Data Model & Fields")
    entities = spec.get("data_fields") or []
    if entities:
        for e in entities:
            fields = ", ".join(e.get("fields") or []) or "TBD"
            extra = f" -- {e['notes']}" if e.get("notes") else ""
            _bullet(pdf, e.get("entity", "Entity"), f"{fields}{extra}")
    else:
        _body_text(pdf, "No data entities specified.")

    _section_heading(pdf, "Integrations")
    integrations = spec.get("integrations") or []
    if integrations:
        for item in integrations:
            _bullet(pdf, item.get("name", "Integration"), item.get("purpose", ""))
    else:
        _body_text(pdf, "None specified.")

    tb = spec.get("timeline_and_budget") or {}
    _section_heading(pdf, "Timeline & Budget")
    _bullet(pdf, "Deadline", tb.get("deadline") or "Not specified")
    _bullet(pdf, "Budget", tb.get("budget") or "Not specified")
    if tb.get("constraints"):
        _bullet(pdf, "Constraints", tb["constraints"])

    prio = spec.get("priorities") or {}
    _section_heading(pdf, "Priorities")
    mvp = prio.get("mvp_scope") or []
    p2 = prio.get("phase_2") or []
    _body_text(pdf, "MVP (Phase 1):")
    for item in mvp or ["Not defined."]:
        _bullet(pdf, item)
    _body_text(pdf, "Phase 2 / Later:")
    for item in p2 or ["None listed."]:
        _bullet(pdf, item)

    _section_heading(pdf, "Open Questions")
    oq = spec.get("open_questions") or []
    for q in oq or ["No open questions remaining."]:
        _bullet(pdf, q)

    return bytes(pdf.output())
