import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

DISCORD_TOKEN = os.getenv("DISCORD_TOKEN", "")
DISCORD_APPLICATION_ID = os.getenv("DISCORD_APPLICATION_ID", "")
BILL_SESSION_TTL_HOURS = float(os.getenv("BILL_SESSION_TTL_HOURS", "24"))
BILL_DATA_DIR = Path(os.getenv("BILL_DATA_DIR", "data/bills"))
BILL_ROSTER_TIMEOUT_SECONDS = int(os.getenv("BILL_ROSTER_TIMEOUT_SECONDS", "300"))