from fpdf import FPDF   # fpdf2 — a small, open-source library that writes PDF files

# GPT-class models write curly quotes and em-dashes that Latin-1 Helvetica can't encode.
# Replace the most common offenders with plain ASCII before handing text to fpdf2.
_UNICODE_MAP = {
    "‘": "'",  "’": "'",   # left/right single quotation marks
    "“": '"',  "”": '"',   # left/right double quotation marks
    "–": "-",  "—": "--",  # en-dash, em-dash
    "…": "...",                  # horizontal ellipsis
    "·": "-",  "•": "-",   # middle dot, bullet
    " ": " ",                    # non-breaking space
}

def _clean(text):
    for char, replacement in _UNICODE_MAP.items():
        text = text.replace(char, replacement)
    # Any remaining non-Latin-1 character → '?' so fpdf2 never raises.
    return text.encode("latin-1", errors="replace").decode("latin-1")


def save_post_pdf(text, path="post.pdf"):
    """Write the LinkedIn post text into a clean PDF you can share or upload."""
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", size=14)

    # multi_cell wraps long lines automatically so the text fits the page width.
    pdf.multi_cell(w=0, h=10, text=_clean(text))

    pdf.output(path)
    return path
