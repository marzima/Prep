# reset_from_csv.py
import pandas as pd
import gspread
import requests
import numpy as np
from oauth2client.service_account import ServiceAccountCredentials
import config

def connect_google():
    print("🔌 Connessione a Google Sheets...")
    scope = ["https://spreadsheets.google.com/feeds", "https://www.googleapis.com/auth/drive"]
    creds = ServiceAccountCredentials.from_json_keyfile_name(config.CREDENTIALS_FILE, scope)
    client = gspread.authorize(creds)
    return client.open(config.SHEET_NAME).worksheet(config.TAB_NAME)

def get_api_wellness(start_date, end_date):
    print(f"🌍 Scarico Wellness API ({start_date} -> {end_date})...")
    url = f"{config.BASE_URL}/athlete/{config.ATHLETE_ID}/wellness?oldest={start_date}&newest={end_date}"
    resp = requests.get(url, auth=('API_KEY', config.INTERVALS_API_KEY))
    data_map = {}
    if resp.status_code == 200:
        for d in resp.json():
            # Cerca HRV in tutti i campi possibili
            hrv = d.get('hrv') or d.get('rmssd') or d.get('sdnn')
            data_map[d['id']] = {
                'hrv': hrv,
                'sleep': round(d.get('sleepSecs', 0)/3600, 2) if d.get('sleepSecs') else 0,
                'quality': d.get('sleepScore')
            }
    return data_map

def run_import():
    print(f"📖 Lettura CSV: history.csv...")
    try:
        df = pd.read_csv('history.csv')
    except Exception as e:
        print(f"❌ Errore CSV: {e}")
        return

    # Pulizia Date e NaN
    df['date_str'] = pd.to_datetime(df['start_date_local']).dt.strftime('%Y-%m-%d')
    cols_zero = ['icu_training_load', 'moving_time', 'calories', 'distance', 'total_elevation_gain', 
                 'icu_joules', 'icu_normalized_watts', 'icu_average_watts', 'icu_intensity', 'average_heartrate']
    for c in cols_zero:
        if c in df.columns: df[c] = df[c].fillna(0)
        else: df[c] = 0

    # Funzione media ponderata
    def w_avg(df, val, weight):
        try: return np.average(df[val], weights=df[weight])
        except: return 0

    # Aggregazione per giorno
    dates = df['date_str'].unique()
    start_date = min(dates)
    end_date = max(dates)
    
    # Scarichiamo i dati Wellness (HRV/Sonno) che non sono nel CSV
    wellness_data = get_api_wellness(start_date, end_date)

    final_rows = []
    print(f"⚙️ Elaborazione {len(dates)} giorni...")
    
    # Ordiniamo dal più recente
    for d in sorted(dates, reverse=True):
        day = df[df['date_str'] == d]
        tot_time = day['moving_time'].sum()
        
        # Dati Attività (dal CSV)
        row_data = {
            'Date': d,
            'Daily Load': int(day['icu_training_load'].sum()),
            'Norm Power (W)': int(w_avg(day, 'icu_normalized_watts', 'moving_time')),
            'Avg Power (W)': int(w_avg(day, 'icu_average_watts', 'moving_time')),
            'Intensity (%)': round(w_avg(day, 'icu_intensity', 'moving_time'), 1),
            'Moving Time (h)': round(tot_time/3600, 2),
            'Distance (km)': round(day['distance'].sum()/1000, 2),
            'Elevation (m)': int(day['total_elevation_gain'].sum()),
            'Work (kJ)': int(day['icu_joules'].sum()/1000),
            'Avg HR': int(w_avg(day, 'average_heartrate', 'moving_time')),
            'Calories': int(day['calories'].sum()),
            'Weight': day['icu_weight'].max(),
            'RestingHR': int(day['icu_resting_hr'].max())
        }

        # Dati Wellness (dall'API)
        w = wellness_data.get(d, {})
        row_data['HRV'] = w.get('hrv', '')
        row_data['Sleep (h)'] = w.get('sleep', '')
        row_data['Sleep Quality'] = w.get('quality', '')

        # Preparazione riga per Google Sheet (rispettando l'ordine HEADERS)
        sheet_row = []
        for h in config.HEADERS:
            val = row_data.get(h, "")
            # Pulizia zeri
            if val == 0 or val == 0.0: val = ""
            # Fix formattazione numeri
            if isinstance(val, (int, float, np.int64, np.float64)):
                # Converti numpy types in python types
                val = float(val) if '.' in str(val) else int(val)
            sheet_row.append(val)
        
        final_rows.append(sheet_row)

    # Scrittura
    wks = connect_google()
    print("🚀 Sovrascrittura Foglio...")
    wks.clear()
    wks.append_row(config.HEADERS)
    wks.update(range_name=f"A2:P{len(final_rows)+1}", values=final_rows, value_input_option='USER_ENTERED')
    
    # Formattazione Header
    wks.format("A1:P1", {"textFormat": {"bold": True}, "backgroundColor": {"red": 0.9, "green": 0.9, "blue": 0.9}})
    print("✅ RESET COMPLETATO.")

if __name__ == "__main__":
    run_import()