import time
from datetime import datetime, timedelta
from cv_parser import extract_text
from agent import build_graph
from langgraph.types import Command

# The path to the CV we want to apply with.
CV_PDF = "resume.pdf"


def seconds_until(text):
    """Turn what the user typed into 'how many seconds to wait before sending'.

    Accepts three forms:
      - 'now'      -> 0 (send straight away)
      - '5'        -> 300 (a number = that many minutes from now)
      - '15:30'    -> seconds until 15:30 today (or tomorrow if it already passed)
    """
    text = text.strip().lower()

    if text == "now":
        return 0

    if text.isdigit():                      # a plain number of minutes
        return int(text) * 60

    # Otherwise treat it as a clock time HH:MM.
    hour, minute = text.split(":")
    now    = datetime.now()
    target = now.replace(hour=int(hour), minute=int(minute), second=0, microsecond=0)
    if target <= now:                       # that time already passed today
        target = target + timedelta(days=1) # so send at that time tomorrow
    return int((target - now).total_seconds())


def wait(seconds):
    """Sleep until it's time to send, printing a small countdown."""
    if seconds <= 0:
        return
    print("Waiting " + str(seconds) + " seconds, then sending...")
    while seconds > 0:
        time.sleep(min(10, seconds))        # check every 10s
        seconds -= 10


def main():
    app = build_graph()

    # A thread_id lets the checkpointer remember THIS run so we can resume it later.
    config = {"configurable": {"thread_id": "careerpilot-1"}}

    # 1. Start the graph. It runs until human_review's interrupt(), then stops.
    #    Only cv_text is set; messages starts empty (the agent fills it as it researches).
    cv_text = extract_text(CV_PDF)
    result  = app.invoke({"cv_text": cv_text, "messages": []}, config)

    # 2. interrupt() puts its payload under "__interrupt__" — the drafts to review.
    review = result["__interrupt__"][0].value
    print("\n================  PLEASE REVIEW  ================\n")
    for email in review["emails"]:
        print("TO:", email["to"], "|", email["subject"])
        print(email["body"])
        print("-" * 40)
    print("\nLINKEDIN POST (saved to " + review["pdf_path"] + "):\n")
    print(review["post"])
    print("\n================================================\n")

    # 3. Ask the human to approve or reject.
    answer = input("Send these emails? Type 'approve' or 'reject': ").strip().lower()

    # 4a. Rejected -> resume now; the graph rewrites the drafts.
    if answer != "approve":
        app.invoke(Command(resume="reject"), config)
        print("\nRejected — rewriting the drafts. Run again to review the new ones.")
        return

    # 4b. Approved -> ask WHEN to send, wait for that moment, THEN resume.
    # The approved drafts sit safely in the checkpointer while we wait.
    when = input("When should I send? (a time like 15:30, minutes like 5, or 'now'): ")
    wait(seconds_until(when))

    app.invoke(Command(resume="approve"), config)   # this fires send_emails_node
    print("\nSent! Check your inbox.")


if __name__ == "__main__":
    main()
