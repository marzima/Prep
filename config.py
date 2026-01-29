# config.py

# --- CREDENZIALI ---
INTERVALS_API_KEY = 'tlrlo5ug1xch0po99yo6l15c'
ATHLETE_ID = 'i77340'
CREDENTIALS_FILE = 'credentials.json'

# --- GOOGLE SHEETS ---
SHEET_NAME = "Preparazione Ciclismo 2026"
TAB_NAME = "Biometrico"

# --- URL ---
BASE_URL = 'https://intervals.icu/api/v1'

# --- COLONNE (Non toccare, serve per mantenere l'ordine) ---
HEADERS = [
    "Date", 
    "Daily Load", "Norm Power (W)", "Avg Power (W)", "Intensity (%)", 
    "Moving Time (h)", "Distance (km)", "Elevation (m)", "Work (kJ)", 
    "Avg HR", "Calories", 
    "Weight", "RestingHR", "HRV", "Sleep (h)", "Sleep Quality"
]