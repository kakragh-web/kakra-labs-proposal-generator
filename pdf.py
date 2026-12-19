import re

from fpdf import FPDF
from models import ProposalResponse


CURRENCY_SYMBOLS = {
    "ZAR": "R",
    "GHS": "GHS",
    "USD": "$",
}


def _norm_price_range(text: str | None) -> str:
    # Convert period thousands separators (R15.000) to commas (R15,000) for display.
    return re.sub(r"(?<=\d)\.(?=\d{3}\b)", ",", text or "")


def _format_price(amount: int, currency: str) -> str:
    return f"{CURRENCY_SYMBOLS.get(currency.upper(), currency)}{amount:,.0f}"


def _wrap_text(pdf, text, max_width, font_size):
    pdf.set_font("Helvetica", "", font_size)
    words = text.split()
    lines = []
    current = ""
    for word in words:
        candidate = (current + " " + word).strip()
        if pdf.get_string_width(candidate) <= max_width:
            current = candidate
        else:
            if current:
                lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines or [""]


class ProposalPDF(FPDF):
    def header(self):
        self.set_font("Helvetica", "B", 16)
        self.cell(0, 10, "Kakra Labs", new_x="LMARGIN", new_y="NEXT", align="C")
        self.set_font("Helvetica", "", 10)
        self.cell(0, 6, "Web & AI Software Agency - Johannesburg, South Africa", new_x="LMARGIN", new_y="NEXT", align="C")
        self.ln(4)
        self.set_draw_color(200, 200, 200)
        self.line(10, self.get_y(), 200, self.get_y())
        self.ln(6)

    def footer(self):
        self.set_y(-15)
        self.set_font("Helvetica", "I", 8)
        self.cell(0, 10, f"Kakra Labs Proposal - Page {self.page_no()}/{{nb}}", align="C")


def build_proposal_pdf(proposal: ProposalResponse) -> bytes:
    pdf = ProposalPDF()
    pdf.alias_nb_pages()
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()

    currency = proposal.currency.upper()

    # Summary
    pdf.set_font("Helvetica", "B", 13)
    pdf.cell(0, 8, "Project Summary", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 11)
    pdf.multi_cell(0, 6, proposal.summary)
    pdf.ln(2)

    pdf.set_font("Helvetica", "", 10)
    pdf.cell(60, 6, "Project Type:", new_x="END")
    pdf.cell(0, 6, proposal.project_type, new_x="LMARGIN", new_y="NEXT")
    pdf.cell(60, 6, "Location:", new_x="END")
    pdf.cell(0, 6, proposal.detected_location, new_x="LMARGIN", new_y="NEXT")
    pdf.cell(60, 6, "Timeline:", new_x="END")
    pdf.cell(0, 6, proposal.timeline_weeks, new_x="LMARGIN", new_y="NEXT")
    pdf.ln(4)

    # Line Items
    pdf.set_font("Helvetica", "B", 9)
    pdf.set_fill_color(240, 240, 240)
    pdf.cell(45, 7, "Item", border=1, fill=True)
    pdf.cell(85, 7, "Description", border=1, fill=True)
    pdf.cell(25, 7, "Min", border=1, fill=True, align="C")
    pdf.cell(25, 7, "Max", border=1, fill=True, align="C")
    pdf.ln()

    pdf.set_font("Helvetica", "", 8)
    if proposal.line_items:
        line_h = 4
        col_item = 45
        col_desc = 85
        col_min = 25
        col_max = 25
        total_w = col_item + col_desc + col_min + col_max

        for item in proposal.line_items:
            desc_lines = _wrap_text(pdf, item.description, col_desc - 6, 8)
            name_lines = _wrap_text(pdf, item.name, col_item - 6, 8)
            n_lines = max(len(desc_lines), len(name_lines), 1)
            row_h = n_lines * line_h

            x0 = pdf.get_x()
            y0 = pdf.get_y()

            pdf.cell(total_w, row_h, "", border=1)

            pdf.set_y(y0 + 1)
            pdf.set_x(x0 + 2)
            for i, line in enumerate(name_lines):
                pdf.set_y(y0 + 1 + i * line_h)
                pdf.set_x(x0 + 2)
                pdf.cell(col_item - 4, line_h, line, border=0)

            pdf.set_y(y0 + 1)
            pdf.set_x(x0 + col_item + 2)
            for i, line in enumerate(desc_lines):
                pdf.set_y(y0 + 1 + i * line_h)
                pdf.set_x(x0 + col_item + 2)
                pdf.cell(col_desc - 8, line_h, line, border=0)

            price_y = y0 + (row_h - line_h) / 2
            pdf.set_xy(x0 + col_item + col_desc, price_y)
            pdf.cell(col_min, line_h, _format_price(item.price_min, currency), border=0, align="C")
            pdf.cell(col_max, line_h, _format_price(item.price_max, currency), border=0, align="C")

            pdf.set_y(y0 + row_h)
    else:
        pdf.set_font("Helvetica", "", 9)
        pdf.cell(45, 7, proposal.project_type, border=1)
        pdf.cell(85, 7, proposal.summary, border=1)
        pdf.cell(25, 7, _format_price(proposal.price_min, currency), border=1, align="C")
        pdf.cell(25, 7, _format_price(proposal.price_max, currency), border=1, align="C")
        pdf.ln()

    pdf.ln(3)

    # Total
    pdf.set_font("Helvetica", "B", 11)
    pdf.cell(130, 8, "Total Investment:", align="R")
    pdf.cell(50, 8, _norm_price_range(proposal.estimated_price_range), new_x="LMARGIN", new_y="NEXT", align="R")
    pdf.ln(2)

    payment_terms = "50% upfront to start, 50% on launch"
    if currency == "USD":
        payment_terms = "50% upfront via Wise / Payoneer / Stripe, 50% on launch"

    pdf.set_font("Helvetica", "I", 9)
    pdf.cell(0, 6, f"Payment Terms: {payment_terms}", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(4)

    # What's Included
    pdf.set_font("Helvetica", "B", 12)
    pdf.cell(0, 7, "What's Included", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 10)
    for item in proposal.what_is_included:
        pdf.set_x(15)
        pdf.multi_cell(0, 6, f"- {item}")
    pdf.ln(2)

    # Tech Stack
    pdf.set_font("Helvetica", "B", 12)
    pdf.cell(0, 7, "Technology Stack", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 10)
    pdf.multi_cell(0, 6, ", ".join(proposal.tech_stack))
    pdf.ln(4)

    pdf.set_font("Helvetica", "I", 9)
    pdf.multi_cell(0, 5, f"Generated on {proposal.generated_at.strftime('%Y-%m-%d %H:%M')} | Currency: {currency}")

    return bytes(pdf.output())
