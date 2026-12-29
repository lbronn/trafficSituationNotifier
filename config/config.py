import os
from datetime import timedelta, timezone

from dotenv import load_dotenv

# Load env files
load_dotenv()
GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY")
GOOGLE_ROUTES_API = os.getenv("GOOGLE_ROUTES_API")
GOOGLE_STATIC_MAPS_API = os.getenv("GOOGLE_STATIC_MAPS_API")
LAT_HOME = float(os.environ["LAT_HOME"])
LNG_HOME = float(os.environ["LNG_HOME"])
LAT_JEG = float(os.environ["LAT_DEST"])
LNG_JEG = float(os.environ["LNG_DEST"])

# Coordinates (Home to JEG Tower)
ORIGIN = {"lat": LAT_HOME, "lng": LNG_HOME}
DESTINATION = {"lat": LAT_JEG, "lng": LNG_JEG}

# Colors for Traffic Indicators (Green = No Traffic, Red = Traffic)
COLOR_RED = 16711680
COLOR_GREEN = 65280

# Threshold for detour if more than stated mins
DETOUR_SAVINGS_THRESHOLD_MIN = 5

# Heavy traffic if the delay is more than stated mins
HEAVY_TRAFFIC_DELAY_MIN = 10

# Give up on Google or Discord after stated seconds
REQUEST_TIMEOUT_SECONDS = 30

# The date in the message (no daylight saving time in the Philippines)
PHILIPPINE_TIME = timezone(timedelta(hours=8))

# Google Maps Zoom Level
ZOOM_LEVEL = 12
