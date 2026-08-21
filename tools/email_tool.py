import os
import smtplib
from email.message import EmailMessage
from dotenv import load_dotenv

load_dotenv()   # load GMAIL_ADDRESS and GMAIL_APP_PASSWORD from .env

# A Gmail "App Password" is a free 16-character password you create once at
# https://myaccount.google.com/apppasswords (needs 2-step verification on).
# It lets a script send mail without your real password.
GMAIL_ADDRESS      = os.getenv("GMAIL_ADDRESS", "").strip()
# App passwords are shown grouped like "abcd efgh ijkl mnop" — the spaces are NOT part of
# the password, so strip them (a very common cause of the 535 BadCredentials error).
GMAIL_APP_PASSWORD = os.getenv("GMAIL_APP_PASSWORD", "").replace(" ", "")


def send_email(to, subject, body):
    """Send one email through Gmail. In this demo `to` is your OWN address,
    so you see exactly what a company would receive — with zero risk of spamming."""
    # 0. No credentials? Fail soft with a clear message instead of a smtplib crash.
    if not GMAIL_ADDRESS or not GMAIL_APP_PASSWORD:
        print("Email NOT sent - set GMAIL_ADDRESS and GMAIL_APP_PASSWORD "
              "(a Gmail App Password) in .env.")
        return "not sent (missing Gmail credentials)"

    # 1. Build the message.
    message = EmailMessage()
    message["From"]    = GMAIL_ADDRESS
    message["To"]      = to
    message["Subject"] = subject
    message.set_content(body)

    # 2. Connect to Gmail's secure server and send.
    try:
        with smtplib.SMTP_SSL("smtp.gmail.com", 465) as server:
            server.login(GMAIL_ADDRESS, GMAIL_APP_PASSWORD)
            server.send_message(message)
        return "sent to " + to
    except smtplib.SMTPAuthenticationError:
        print("Gmail rejected the login (535). Use a Gmail APP PASSWORD (16 chars) with "
              "2-Step Verification ON — NOT your normal password. "
              "Create one at https://myaccount.google.com/apppasswords")
        return "not sent (auth failed)"
