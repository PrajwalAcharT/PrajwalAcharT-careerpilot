#   streamlit run streamlit_app.py

import tempfile
import streamlit as st
from langgraph.types import Command

from cv_parser import extract_text, parse_cv
from agent     import build_graph

# ── Page ──────────────────────────────────────────────────────────────────────
st.title("CareerPilot")
st.write(
    "Upload your CV. The agent researches the web (Tavily), drafts cold emails + a "
    "LinkedIn post, and **waits for your approval** before sending."
)

# CareerPilot has three phases; we remember which one we're in across reruns.
if "phase" not in st.session_state:
    st.session_state.phase = "idle"


# ── Phase 1: upload CV, parse it, run the agent ───────────────────────────────
if st.session_state.phase == "idle":
    uploaded = st.file_uploader("Upload your CV (PDF)", type=["pdf"])

    if uploaded:
        # Parse the CV once per new file (an LLM call), then cache it in session.
        if st.session_state.get("cv_name") != uploaded.name:
            temp = tempfile.NamedTemporaryFile(suffix=".pdf", delete=False)
            temp.write(uploaded.read())
            temp.close()
            with st.spinner("Reading your CV..."):
                st.session_state.cv_text    = extract_text(temp.name)
                st.session_state.cv_profile = parse_cv(st.session_state.cv_text)
            st.session_state.cv_name = uploaded.name

        profile = st.session_state.cv_profile
        st.success("CV parsed — " + profile.name + ", " + profile.current_title)
        with st.expander("Extracted profile"):
            st.write("**Skills:** " + ", ".join(profile.skills))
            st.write("**Summary:** " + profile.summary)

        if st.button("Run CareerPilot"):
            app    = build_graph()
            config = {"configurable": {"thread_id": "streamlit-1"}}
            st.session_state.app    = app
            st.session_state.config = config

            # Stream every node live (just like Project 1's progress panel), and
            # capture the drafts when the graph pauses at human_review.
            review = None
            with st.status("Agent is working...", expanded=True) as status:
                for step in app.stream(
                    {"cv_text": st.session_state.cv_text, "messages": []}, config
                ):
                    node = list(step.keys())[0]      # each step = {node_name: output}
                    out  = list(step.values())[0]

                    if node == "__interrupt__":
                        review = step["__interrupt__"][0].value   # the drafts to review
                    elif node == "parse_cv":
                        st.write("**parse_cv** → profile extracted")
                    elif node == "agent":
                        last = out["messages"][-1]
                        if last.tool_calls:
                            for tc in last.tool_calls:
                                st.write("**agent** → `" + tc["name"] + "`: " + str(tc["args"].get("query", "")))
                        else:
                            st.write("**agent** → research complete, ranking jobs")
                    elif node == "tools":
                        st.write("**tools** → results retrieved")
                    elif node == "score_jobs":
                        st.write("**score_jobs** → ranked top " + str(len(out["top_jobs"])) + " jobs")
                    elif node == "write_emails":
                        st.write("**write_emails** → " + str(len(out["emails"])) + " job emails written")
                    elif node == "write_post":
                        st.write("**write_post** → LinkedIn post written")
                    elif node == "refine_drafts":
                        st.write("**refine_drafts** → reflection: critiqued & improved")
                    elif node == "make_pdf":
                        st.write("**make_pdf** → post.pdf saved")

                status.update(label="Drafts ready — please review", state="complete")

            st.session_state.review = review
            st.session_state.phase  = "review"
            st.rerun()


# ── Phase 2: review the drafts, approve or reject ─────────────────────────────
elif st.session_state.phase == "review":
    review = st.session_state.review

    st.markdown("### Cold emails")
    for email in review["emails"]:
        with st.expander(email["company"] + "  →  " + email["to"]):
            st.write("**Subject:** " + email["subject"])
            st.write(email["body"])

    st.markdown("### LinkedIn post")
    st.write(review["post"])
    try:
        with open(review["pdf_path"], "rb") as f:
            st.download_button("Download post.pdf", f.read(), file_name="post.pdf")
    except Exception:
        pass

    st.markdown("---")
    col_yes, col_no = st.columns(2)

    # Approve → resume the graph, which sends the emails (to your own inbox).
    if col_yes.button("Approve & send"):
        with st.spinner("Sending..."):
            st.session_state.app.invoke(Command(resume="approve"), st.session_state.config)
        st.session_state.phase = "sent"
        st.rerun()

    # Reject → resume with "reject"; the graph rewrites and pauses again.
    if col_no.button("Reject & rewrite"):
        with st.spinner("Rewriting the drafts..."):
            result = st.session_state.app.invoke(Command(resume="reject"), st.session_state.config)
        st.session_state.review = result["__interrupt__"][0].value
        st.rerun()


# ── Phase 3: done ─────────────────────────────────────────────────────────────
elif st.session_state.phase == "sent":
    st.success("Sent! Check your inbox. ")
    st.caption("In this demo every email goes to your own address (GMAIL_ADDRESS).")
    if st.button("Start over"):
        for key in ["phase", "review", "app", "config", "cv_text", "cv_profile", "cv_name"]:
            st.session_state.pop(key, None)
        st.session_state.phase = "idle"
        st.rerun()
