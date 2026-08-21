import fitz                               # pip install pymupdf  — reads PDF files
from dotenv import load_dotenv            # reads our .env file
from pydantic import BaseModel, field_validator   # define a typed data structure
from langchain.chat_models import init_chat_model   # creates the LLM (Groq)

load_dotenv()   # load GROQ_API_KEY from .env

# ── What is a Pydantic BaseModel? ─────────────────────────────────────────────
# It is a class where every field has a type.
# The LLM will fill these fields automatically when we call parse_cv().
class CVProfile(BaseModel):
    name:               str            # candidate full name
    current_title:      str            # e.g. "Senior Data Engineer"
    skills:             list[str]      # e.g. ["Python", "Kafka", "AWS"]
    # LLMs return this as 6 (int), "6" (string), or 1.5 (float for partial years).
    # Accept all three so the API schema check passes, then normalise to int below.
    years_experience:   int | float | str   # e.g. 6 or "6" or 1.5
    preferred_location: str            # e.g. "London" or "Remote"
    education:          str            # e.g. "BSc Computer Science"
    summary:            str            # short 1-2 sentence summary for job matching

    @field_validator("years_experience", mode="before")
    @classmethod
    def _coerce_years(cls, value):
        # Turn 1.5, "1", "1 year", 1, etc. into a plain int; default to 0 if unknown
        if isinstance(value, (int, float)):
            return int(value)
        digits = "".join(ch for ch in str(value) if ch.isdigit())
        return int(digits) if digits else 0


# Create the LLM once. GPT OSS 120B via GroqCloud (needs GROQ_API_KEY).
llm = init_chat_model("groq:openai/gpt-oss-120b")


def extract_text(pdf_path):
    # Open the PDF file and read text from every page
    all_text = ""
    pdf_file = fitz.open(pdf_path)        # open the PDF
    for page in pdf_file:                  # loop over every page
        page_text = page.get_text()        # read text from this page
        all_text = all_text + page_text    # add it to our big string
    pdf_file.close()
    return all_text


def parse_cv(cv_text):
    # Ask the LLM to read the raw CV text and fill in the CVProfile fields
    prompt = (
        "Extract the candidate profile from this CV and return JSON with EXACTLY these keys "
        "(no extra keys, no nesting):\n"
        '  "name": full name as a string\n'
        '  "current_title": current job title as a single string\n'
        '  "skills": flat list of skill strings (combine ALL technical skills into one list)\n'
        '  "years_experience": total years of professional experience as a number\n'
        '  "preferred_location": city/region as a single string\n'
        '  "education": highest qualification as a single string (e.g. "BSc AI and Data Science")\n'
        '  "summary": 1-2 sentence professional summary as a string\n\n'
        "CV text:\n\n" + cv_text
    )

    # with_structured_output tells the LLM: reply ONLY with JSON that matches CVProfile
    parser = llm.with_structured_output(CVProfile, method="json_mode")
    profile = parser.invoke(prompt)        # send prompt, get back a CVProfile object
    return profile
