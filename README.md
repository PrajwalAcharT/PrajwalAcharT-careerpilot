# CareerPilot — Daily Outreach & Content Agent (LangGraph)

**Project 2** in the LangGraph series. Project 1 built an agent that *reads* (searches jobs).
CareerPilot goes one step further: it **acts** — it drafts and *sends* cold-application
emails, writes a LinkedIn post on today's trend, and **pauses to ask for your approval**
before anything goes out.

## What it does every run (or every morning at 9 AM)
1. **Reads your CV** (PDF → text → a structured profile).
2. **The agent researches with two tools** — an `agent ⇄ tools` loop where the LLM decides
   its own calls to **`search_jobs`** (real jobs via JSearch) and **`web_search`** (AI
   trends via Tavily).
3. **Ranks the jobs** it found against your CV with local embeddings (top 3).
4. **Writes a cold email per top job** — addressed to a derived `careers@company` — plus a
   humanized, first-person **LinkedIn post** from your skills + the trends, saved as `post.pdf`.
5. **Pauses for your approval** — shows you every draft.
6. On **approve**, it **sends the emails** (to your own inbox in this demo).
   On **reject**, it rewrites them.

## The graph (Project 1's agentic core + a second tool + 2 features)
```
START → parse_cv → agent ⇄ tools(search_jobs + web_search) → score_jobs
      → write_emails → write_post → refine_drafts → make_pdf
      → human_review (PAUSE) → approve → send_emails → END
                             → reject → write_emails (rewrite)
```
Two **separate** draft nodes make the outputs explicit: `write_emails` (job cold-emails)
and `write_post` (LinkedIn post).
The `agent ⇄ tools` loop (`bind_tools` + `agent_node` + `should_continue` + `ToolNode`) is
**exactly** Project 1's pattern — now **multi-tool**. What's new:
- **Two tools** — `search_jobs` (JSearch, real jobs) + `web_search` (Tavily, trends); the LLM picks.
- **Reflection** — a `refine_drafts` node critiques and rewrites every draft once (draft →
  critique → revise). Biggest quality lift, and a real agentic pattern.
- **Reliability safety nets** — if the agent skips `search_jobs`, `score_jobs` runs one search
  itself (never 0 emails); if it skips Tavily, `write_drafts` fetches trends so the post always
  has substance. Emails use **structured output** (clean `subject` + `body`).
- **An action tool** — `smtplib` actually **sends** email (not just prints text).
- **Human-in-the-loop** — `interrupt()` + a `MemorySaver` checkpointer make the graph
  *pause*, show the drafts, and *resume* only when you approve. This is the star.
- **PDF generation** — `fpdf2` turns the post into a shareable file.

## Is it all free?
Yes, it's **free to run**:

| Piece | Cost | Open-source? |
|---|---|---|
| Groq (LLM) | free tier | — hosted |
| fastembed (job ranking) | free, runs locally | yes |
| smtplib (email) | free, built into Python | yes |
| fpdf2 (PDF) | free | yes |
| **JSearch (real jobs)** | **free tier** | — hosted, via RapidAPI |
| **Tavily (web search)** | **free tier, 1,000/month** | — hosted, official |

The hosted pieces (JSearch, Tavily) both have free tiers; everything else runs locally.

## Setup
```bash
pip install -r requirements.txt
cp .env.example .env        # then fill in your 4 keys
```
Put your CV in this folder as **`resume.pdf`**.

Keys you need (all free):
- `GROQ_API_KEY` — https://console.groq.com (free)
- `RAPIDAPI_KEY` — https://rapidapi.com → subscribe to **JSearch** (free tier)
- `TAVILY_API_KEY` — https://tavily.com
- `GMAIL_ADDRESS` + `GMAIL_APP_PASSWORD` — https://myaccount.google.com/apppasswords
  (needs 2-step verification on; the app password is a 16-char code, NOT your real password)

## Run it
```bash
python run.py                     # terminal: shows drafts, asks approve, then asks WHEN to send
python scheduler.py               # runs it automatically every day at 09:00
streamlit run streamlit_app.py    # web UI: live progress, then Approve / Reject buttons
```

**How `run.py` sends:** it drafts everything → pauses and shows you the emails + post →
you type `approve` → then it asks **"When should I send?"**. You can answer:
- `now` — send immediately
- `5` — send in 5 minutes (any number = minutes)
- `15:30` — send at that clock time today (rolls to tomorrow if it already passed)

The approved drafts wait safely in the checkpointer until that moment, then send.
For true daily automation at a fixed time, use `scheduler.py` (defaults to 09:00).

> **Security:** use a Gmail **App Password**, never your real password — Google blocks
> raw-password login for scripts. And if you ever typed a real password somewhere public
> (chat, screen-share), **change it**. Every email in this demo is sent to your **own inbox**.

## The workflow diagram (n8n-style)
![CareerPilot workflow](diagram.svg)

- **`diagram.svg`** — open it in any browser or VS Code; a node-based flow like an n8n
  canvas (boxes = nodes, arrows = edges, colours = node type).
- **`diagram.mmd`** — the same diagram as editable Mermaid; paste into
  [mermaid.live](https://mermaid.live) or preview in VS Code.
- **`make_diagram.py`** — `python make_diagram.py` asks LangGraph to draw the *real* graph
  from `agent.py` → writes `diagram.png` (needs internet) + `graph_auto.mmd`.

## Files
| File | What it is |
|---|---|
| `agent.py` | the LangGraph graph (agent⇄tools loop, checkpointer, the `interrupt()` gate) |
| `run.py` | run once in the terminal + the approval / timed-send prompt |
| `streamlit_app.py` | web UI — live streamed progress, then Approve / Reject buttons |
| `scheduler.py` | run every day at 9 AM |
| `cv_parser.py` | **reused from Project 1** — PDF → structured `CVProfile` |
| `scorer.py` | **reused from Project 1** — fastembed ranking of the jobs |
| `tools/job_tool.py` | **reused from Project 1** — JSearch `search_jobs` tool |
| `tools/search_tool.py` | Tavily `web_search` tool |
| `tools/email_tool.py` | Gmail send via smtplib |
| `tools/pdf_tool.py` | post → PDF via fpdf2 |
| `sample_jobs.json` | offline fallback jobs (when JSearch is unavailable) |
| `careerpilot_agent.ipynb` | step-by-step teaching notebook |
| `diagram.svg` / `diagram.mmd` | the workflow diagram (view / edit) |
| `make_diagram.py` | render the real graph to `diagram.png` |
