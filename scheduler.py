import time
import schedule       # pip install schedule — a tiny job scheduler
from run import main  # our whole agent run (with the approval step)

# Run the agent every morning at 09:00.
schedule.every().day.at("09:00").do(main)

print("CareerPilot scheduled for 09:00 every day. Leave this running.")
print("(Press Ctrl+C to stop.)")

while True:
    schedule.run_pending()   # checks if it's time yet
    time.sleep(30)           # wait half a minute, then check again

# ── Prefer the OS scheduler? (more reliable than leaving Python running) ──
# Windows Task Scheduler: create a Basic Task → Daily → 09:00 →
#   Program:  python
#   Arguments: run.py
#   Start in: the careerpilot folder
# On Mac/Linux you can use cron instead:  0 9 * * *  cd /path/careerpilot && python run.py
