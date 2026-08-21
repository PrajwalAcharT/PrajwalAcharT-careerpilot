import os
import re
import json
from typing import Annotated
from typing_extensions import TypedDict
from pydantic import BaseModel
from dotenv import load_dotenv
from langchain_core.messages import AnyMessage, AIMessage, HumanMessage, SystemMessage, ToolMessage
from langchain.chat_models import init_chat_model
from langgraph.graph import StateGraph, START, END
from langgraph.graph.message import add_messages
from langgraph.prebuilt import ToolNode
from langgraph.checkpoint.memory import MemorySaver
from langgraph.types import interrupt

from cv_parser import parse_cv                 # reused from Project 1
from scorer    import score_jobs               # embedding ranking of the jobs
from tools.job_tool    import search_jobs      # JSearch — real jobs (Project 1's tool)
from tools.search_tool import web_search       # Tavily — current AI trends
from tools.email_tool  import send_email       # smtplib email action
from tools.pdf_tool    import save_post_pdf     # fpdf2 PDF of the post

load_dotenv()

# The demo sends every email to YOUR OWN inbox so nothing reaches real companies.
MY_EMAIL = os.getenv("GMAIL_ADDRESS", "")

# GPT OSS 120B via GroqCloud — OpenAI's open-weight 120B MoE model. Needs GROQ_API_KEY.
llm = init_chat_model("groq:openai/gpt-oss-120b")

# TWO tools — the LLM decides which to call (this is what makes it multi-tool).
tools = [search_jobs, web_search]
# A model's tool-parser can occasionally mangle a tool call. with_retry simply re-asks
# the model a few times, which clears the hiccup.
llm_with_tools = llm.bind_tools(tools).with_retry(stop_after_attempt=3)


# Structured output for an email → guarantees a clean subject + body (no drift).
class EmailDraft(BaseModel):
    subject: str
    body:    str

email_llm = llm.with_structured_output(EmailDraft, method="json_mode")


def career_email(employer):
    # We don't get a real email from a job listing, so derive a plausible careers@ address.
    # (In this demo we still deliver to your own inbox — this is only the display "To".)
    slug = re.sub(r"[^a-z0-9]", "", (employer or "").lower())
    return "careers@" + (slug or "company") + ".com"


# ── State ─────────────────────────────────────────────────────────────────────
class State(TypedDict):
    messages:   Annotated[list[AnyMessage], add_messages]  # the agent <-> tools history
    cv_text:    str      # raw text from the CV PDF
    cv_profile: dict     # structured profile (name, title, skills, summary)
    top_jobs:   list     # the best-matching JSearch jobs for this CV
    emails:     list     # one drafted email per top job
    post:       str      # the LinkedIn post text
    pdf_path:   str       # where we saved the post PDF
    approved:   bool      # did the human approve the drafts?


# ── Node 1: parse the CV ──────────────────────────────────────────────────────
def parse_cv_node(state):
    return {"cv_profile": parse_cv(state["cv_text"]).model_dump()}


# ── Node 2: the AGENT (ReAct loop, now with TWO tools) ────────────────────────
def agent_node(state):
    profile = state["cv_profile"]
    system  = SystemMessage(content=(
        "You are a career assistant for " + profile["name"] + ", a "
        + profile["current_title"] + ".\n"
        "Skills: " + ", ".join(profile["skills"]) + ".\n\n"
        "Use your tools (2-4 calls total, then stop):\n"
        "- search_jobs: find real jobs matching the candidate's title and skills. For the "
        "location use 'remote' or a MAJOR tech hub (Bangalore, Hyderabad, Pune, Mumbai) - "
        "do NOT use a small hometown, it returns zero listings.\n"
        "- web_search: research current AI developments / trends for a LinkedIn post.\n"
    ))
    try:
        response = llm_with_tools.invoke([system] + state["messages"])
    except Exception as e:
        # If the model's tool call still fails after retries, don't crash the run —
        # emit an empty message so the graph moves on to scoring; the SAFETY NETS in
        # score_jobs and write_post then guarantee jobs + a post anyway.
        print("agent tool-call failed after retries, moving on:", str(e)[:120])
        response = AIMessage(content="")
    return {"messages": [response]}


def should_continue(state):
    return "tools" if state["messages"][-1].tool_calls else "score_jobs"


# ── Node 3: rank the jobs the agent found (embeddings) ────────────────────────
def score_jobs_node(state):
    # top_n=1 -> keep only the single best-matching job -> exactly ONE cold email.
    # That means one LLM call in write_emails (and one in refine) = far fewer tokens.
    top = score_jobs(state["cv_profile"], state["messages"], top_n=1)
    if not top:
        # SAFETY NET: the agent didn't search jobs → do one default search ourselves,
        # so a run never silently produces zero emails.
        raw = search_jobs.invoke({"query": state["cv_profile"]["current_title"], "location": "remote"})
        top = score_jobs(state["cv_profile"], [ToolMessage(content=raw, tool_call_id="fallback")], top_n=1)
    return {"top_jobs": top}


# ── Node 4a: write a cold email per top job (JSearch → emails) ─────────────────
def write_emails_node(state):
    profile = state["cv_profile"]
    emails  = []
    for job in state["top_jobs"]:
        title    = job.get("job_title", "")
        employer = job.get("employer_name", "")
        prompt = (
            "Write a cold job-application email.\n"
            "Role: '" + title + "' at " + employer + ".\n"
            "Candidate: " + profile["name"] + ", " + profile["current_title"] + ".\n"
            "All skills: " + ", ".join(profile["skills"]) + ".\n"
            "Job description: " + job.get("job_description", "")[:400] + "\n\n"
            "Rules: under 120 words; mention only the 2-3 skills MOST relevant to THIS role; "
            "reference one specific detail from the job description; warm, human, with a clear ask.\n"
            "Return JSON with keys 'subject' and 'body'."
        )
        draft = email_llm.invoke(prompt)     # -> EmailDraft(subject, body)
        emails.append({
            "company":    employer,
            "role":       title,
            "to":         career_email(employer),
            "subject":    draft.subject,
            "body":       draft.body,
            "apply_link": job.get("job_apply_link", ""),
        })
    return {"emails": emails}


# ── Node 4b: write the LinkedIn post (Tavily trends → post) ────────────────────
def write_post_node(state):
    profile = state["cv_profile"]

    # Pull the Tavily research text (ToolMessages that are NOT a JSON job list).
    research = ""
    for m in state["messages"]:
        if isinstance(m, ToolMessage):
            try:
                json.loads(m.content)        # parses as JSON → it's jobs → skip
            except Exception:
                research += m.content + "\n"  # plain text → Tavily research
    if not research.strip():
        # SAFETY NET: the agent didn't research trends → grab some so the post has substance.
        research = web_search.invoke({"query": "latest " + profile["current_title"] + " AI trends"})

    post = llm.invoke([HumanMessage(content=(
        "You are " + profile["name"] + ", a " + profile["current_title"] + ".\n"
        "Your skills: " + ", ".join(profile["skills"]) + ".\n"
        "Recent AI developments you researched:\n" + research + "\n\n"
        "Write a warm, first-person LinkedIn post (under 150 words) that references ONE specific "
        "development above and shares YOUR perspective, grounded in your skills. 2-3 hashtags. "
        "Return only the post text."
    ))]).content

    return {"post": post}


# ── Node 5: REFLECTION — critique and improve every draft once ────────────────
# The "reflection" pattern: a second LLM pass acts as an editor. This is the biggest,
# cheapest lift in output quality — drafts go from okay to genuinely good.
def refine_drafts_node(state):
    emails = []
    for e in state["emails"]:
        better = llm.invoke([HumanMessage(content=(
            "You are a strict editor for job-application emails. Rewrite the email below to be "
            "more specific and human: cut generic filler, keep it under 120 words, keep a clear "
            "ask. Return ONLY the improved body.\n\n" + e["body"]
        ))]).content
        e = dict(e)
        e["body"] = better
        emails.append(e)

    post = llm.invoke([HumanMessage(content=(
        "You are a LinkedIn editor. Rewrite this post to sound more authentic and first-person, "
        "keep one concrete point and the hashtags, under 150 words. Return ONLY the post.\n\n"
        + state["post"]
    ))]).content

    return {"emails": emails, "post": post}


# ── Node 6: save the post as a PDF ────────────────────────────────────────────
def make_pdf_node(state):
    return {"pdf_path": save_post_pdf(state["post"], "post.pdf")}


# ── Node 7: HUMAN-IN-THE-LOOP — pause and wait for approval ───────────────────
def human_review_node(state):
    decision = interrupt({
        "emails":   state["emails"],
        "post":     state["post"],
        "pdf_path": state["pdf_path"],
    })
    return {"approved": decision == "approve"}


def after_review(state):
    return "send_emails" if state["approved"] else "write_emails"


# ── Node 8: send the approved emails (to your own inbox in the demo) ───────────
def send_emails_node(state):
    if not MY_EMAIL or not os.getenv("GMAIL_APP_PASSWORD"):
        print("Emails NOT sent - set GMAIL_ADDRESS and GMAIL_APP_PASSWORD "
              "(a Gmail App Password) in .env. Your drafts are ready above.")
        return {}
    for email in state["emails"]:
        subject = email["subject"] + "  (would go to " + email["to"] + ")"
        send_email(MY_EMAIL, subject, email["body"])
    return {}


# ── Build the graph ───────────────────────────────────────────────────────────
def build_graph():
    graph = StateGraph(State)

    graph.add_node("parse_cv",      parse_cv_node)
    graph.add_node("agent",         agent_node)
    graph.add_node("tools",         ToolNode(tools))   # runs search_jobs OR web_search
    graph.add_node("score_jobs",    score_jobs_node)
    graph.add_node("write_emails",  write_emails_node)  # JSearch jobs → cold emails
    graph.add_node("write_post",    write_post_node)    # Tavily trends → LinkedIn post
    graph.add_node("refine_drafts", refine_drafts_node)
    graph.add_node("make_pdf",      make_pdf_node)
    graph.add_node("human_review",  human_review_node)
    graph.add_node("send_emails",   send_emails_node)

    graph.add_edge(START,           "parse_cv")
    graph.add_edge("parse_cv",      "agent")
    # Give each conditional edge an explicit {return_value: target} map so LangGraph knows
    # exactly which branch goes where — this also makes get_graph()/draw_mermaid() correct.
    graph.add_conditional_edges("agent", should_continue,
                                {"tools": "tools", "score_jobs": "score_jobs"})
    graph.add_edge("tools",         "agent")                # tool ran → back to agent
    graph.add_edge("score_jobs",    "write_emails")
    graph.add_edge("write_emails",  "write_post")
    graph.add_edge("write_post",    "refine_drafts")        # both drafts → reflection
    graph.add_edge("refine_drafts", "make_pdf")
    graph.add_edge("make_pdf",      "human_review")
    graph.add_conditional_edges("human_review", after_review,
                                {"send_emails": "send_emails", "write_emails": "write_emails"})
    graph.add_edge("send_emails",   END)

    # A checkpointer saves the graph's state so interrupt() can pause AND resume later.
    return graph.compile(checkpointer=MemorySaver())
