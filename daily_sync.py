# daily_sync.py
import requests
import gspread
from datetime import datetime, timedelta
from oauth2client.service_account import ServiceAccountCredentials
import config

def get_auth():
    return ('API_KEY', config.INTERVALS_API_KEY)

def connect_google():
    print("🔌 Connessione a Google Sheets...")
    scope = ["https://spreadsheets.google.com/feeds", "https://www.googleapis.com/auth/drive"]
    creds = ServiceAccountCredentials.from_json_keyfile_name(config.CREDENTIALS_FILE, scope)
    client = gspread.authorize(creds)
    return client.open(config.SHEET_NAME).worksheet(config.TAB_NAME)

def sync_recent_days(days_back=14):
    # Date range
    end = datetime.now()
    start = end - timedelta(days=days_back)
    s_str, e_str = start.strftime('%Y-%m-%d'), end.strftime('%Y-%m-%d')
    
    print(f"🔄 Sincronizzazione ultimi {days_back} giorni ({s_str} -> {e_str})...")

    # 1. Scarica Wellness (HRV, Sonno)
    w_url = f"{config.BASE_URL}/athlete/{config.ATHLETE_ID}/wellness?oldest={s_str}&newest={e_str}"
    w_resp = requests.get(w_url, auth=get_auth()).json()
    w_map = {x['id']: x for x in w_resp}

    # 2. Scarica Attività (Load, Watt)
    a_url = f"{config.BASE_URL}/athlete/{config.ATHLETE_ID}/activities?oldest={s_str}&newest={e_str}"
    a_resp = requests.get(a_url, auth=get_auth()).json()
    
    # Aggregazione attività per giorno
    a_map = {}
    for act in a_resp:
        d = act['start_date_local'].split('T')[0]
        if d not in a_map: 
            a_map[d] = {'load':0, 'time':0, 'cal':0, 'dist':0, 'elev':0, 'joules':0, 'np_sum':0, 'hr_sum':0, 'int_sum':0, 'pwr_sum':0}
        
        # Logica sicura per i valori nulli
        def get_val(key): return act.get(key) if act.get(key) else 0
        
        load = get_val('icu_training_load') or get_val('power_load') or get_val('hr_load')
        time = get_val('moving_time') or get_val('elapsed_time')
        
        a_map[d]['load'] += load
        a_map[d]['time'] += time
        a_map[d]['cal'] += get_val('calories')
        a_map[d]['dist'] += get_val('distance')
        a_map[d]['elev'] += get_val('total_elevation_gain')
        a_map[d]['joules'] += get_val('icu_joules')
        
        # Per le medie ponderate accumuliamo prodotto * tempo
        a_map[d]['np_sum'] += (get_val('icu_normalized_watts') * time)
        a_map[d]['pwr_sum'] += (get_val('icu_average_watts') * time)
        a_map[d]['hr_sum'] += (get_val('average_heartrate') * time)
        a_map[d]['int_sum'] += (get_val('icu_intensity') * time)

    # 3. Aggiorna Google Sheets
    wks = connect_google()
    existing_data = wks.get_all_values()
    
    # Mappa riga esistente {Data: IndiceRiga}
    date_row_map = {}
    for idx, row in enumerate(existing_data):
        if idx == 0: continue # Salta header
        if row: date_row_map[row[0]] = idx + 1

    updates = []
    
    # Creiamo lista date da processare
    date_cursor = start
    while date_cursor <= end:
        d_str = date_cursor.strftime('%Y-%m-%d')
        date_cursor += timedelta(days=1)
        
        if d_str > datetime.now().strftime('%Y-%m-%d'): continue

        # Uniamo i dati
        w = w_map.get(d_str, {})
        a = a_map.get(d_str, {})
        
        # Calcolo Medie
        t = a.get('time', 0)
        np_w = int(a['np_sum']/t) if t > 0 else ""
        avg_w = int(a['pwr_sum']/t) if t > 0 else ""
        avg_hr = int(a['hr_sum']/t) if t > 0 else ""
        intens = round(a['int_sum']/t, 1) if t > 0 else ""

        # HRV logic
        hrv = w.get('hrv') or w.get('rmssd') or w.get('sdnn')

        # Costruisci riga
        row_values = [
            d_str,
            a.get('load') if a.get('load') else "",
            np_w, avg_w, intens,
            round(t/3600, 2) if t else "",
            round(a.get('dist',0)/1000, 2) if a.get('dist') else "",
            int(a.get('elev')) if a.get('elev') else "",
            int(a.get('joules',0)/1000) if a.get('joules') else "",
            avg_hr,
            a.get('cal') if a.get('cal') else "",
            w.get('weight', ""),
            w.get('restingHR', ""),
            hrv if hrv else "",
            round(w.get('sleepSecs',0)/3600, 2) if w.get('sleepSecs') else "",
            w.get('sleepScore', "")
        ]

        # Decide se aggiornare o aggiungere
        if d_str in date_row_map:
            # Aggiorna riga esistente
            row_idx = date_row_map[d_str]
            # Converti in celle per update batch (evita errori JSON)
            for col_idx, val in enumerate(row_values):
                updates.append(gspread.Cell(row_idx, col_idx+1, val))
        else:
            # Nuova riga: non possiamo fare batch misto facile, facciamo append diretto
            print(f"➕ Nuovo giorno: {d_str}")
            wks.append_row(row_values, value_input_option='USER_ENTERED')

    if updates:
        print(f"📝 Aggiorno {len(updates)} celle esistenti...")
        wks.update_cells(updates, value_input_option='USER_ENTERED')
    
    print("✅ Sincronizzazione giornaliera completata.")

if __name__ == "__main__":
    sync_recent_days(14) # Guarda ultimi 14gg