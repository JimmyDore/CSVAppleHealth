from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from google.auth.transport.requests import Request
from googleapiclient.discovery import build
import pandas as pd
import os.path
import pickle
import matplotlib.pyplot as plt
from datetime import datetime

# Analysis sheet: https://docs.google.com/spreadsheets/d/1cNtmpindZrsDM98fdglMkMi5We_eRY9pyewOnfEm5gI/edit?gid=2043446704#gid=2043446704
# Apple Health folder : https://drive.google.com/drive/u/0/folders/1FBtVsPRTMmVLt1LqKk_k8EGM6ql8hfpf 

SCOPES = [
    'https://www.googleapis.com/auth/spreadsheets',
    'https://www.googleapis.com/auth/drive.readonly'
]

def get_google_auth():
    """Gère l'authentification Google et retourne les credentials."""
    creds = None
    
    # Charge les credentials existants si disponibles
    if os.path.exists('token.pickle'):
        with open('token.pickle', 'rb') as token:
            creds = pickle.load(token)
    
    # Si pas de credentials valides, demande à l'utilisateur de se connecter
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            flow = InstalledAppFlow.from_client_secrets_file(
                'credentials.json', SCOPES)
            creds = flow.run_local_server(port=0)
        
        # Sauvegarde les credentials pour la prochaine fois
        with open('token.pickle', 'wb') as token:
            pickle.dump(creds, token)
    
    return creds

def get_csv_files(service):
    """Récupère les fichiers des 3 derniers jours du dossier Health Auto Export/Apple Health."""
    
    # Trouve l'ID du dossier 'Health Auto Export'
    folder_results = service.files().list(
        q="name='Health Auto Export' and mimeType='application/vnd.google-apps.folder'",
        spaces='drive',
        fields='files(id)'
    ).execute()
    
    folders = folder_results.get('files', [])
    if not folders:
        raise Exception("Dossier 'Health Auto Export' non trouvé")
    
    health_export_id = folders[0]['id']
    
    # Trouve l'ID du sous-dossier 'Apple Health'
    subfolder_results = service.files().list(
        q=f"'{health_export_id}' in parents and " +
          "name='Apple Health 4' and " +
          "mimeType='application/vnd.google-apps.folder'",
        spaces='drive',
        fields='files(id)'
    ).execute()
    
    subfolders = subfolder_results.get('files', [])
    if not subfolders:
        raise Exception("Dossier 'Apple Health' non trouvé")
    
    apple_health_id = subfolders[0]['id']
    
    # Récupère tous les fichiers CSV du dossier
    results = service.files().list(
        q=f"'{apple_health_id}' in parents and trashed=false and name contains 'HealthMetrics-'",
        orderBy='name desc',
        pageSize=100,
        spaces='drive',
        fields='files(id, name)',
        supportsAllDrives=True,
        includeItemsFromAllDrives=True
    ).execute()
    
    files = results.get('files', [])
    
    # Filtre les fichiers des 3 derniers jours basé sur leurs noms
    today = datetime.now()
    recent_files = {}  # Use a dictionary to store the most recent file for each date
    
    for file in files:
        try:
            # Extrait la date du nom du fichier (format: HealthMetrics-YYYY-MM-DD.csv)
            date_str = file['name'].split('-', 1)[1].rsplit('.', 1)[0]  # Gets YYYY-MM-DD
            file_date = datetime.strptime(date_str, '%Y-%m-%d')
            
            # Calcule la différence en jours
            days_diff = (today - file_date).days
            
            if 0 <= days_diff <= 3:  # Inclut aujourd'hui et les 3 derniers jours
                # Keep only the most recent file for each date (files are already ordered by name desc)
                if date_str not in recent_files:
                    recent_files[date_str] = file
        except (ValueError, IndexError):
            # Ignore les fichiers qui ne correspondent pas au format attendu
            continue
    
    return list(recent_files.values())

def update_sheet(sheets_service, spreadsheet_id, csv_data_list):
    """Met à jour la feuille en ajoutant uniquement les nouvelles données."""
    SHEET_NAME = 'Health Data'
    
    try:
        # Récupère les données existantes
        existing_data = sheets_service.spreadsheets().values().get(
            spreadsheetId=spreadsheet_id,
            range=f'{SHEET_NAME}!A:DR'
        ).execute()
        
        existing_values = existing_data.get('values', [])
        if existing_values:
            existing_df = pd.DataFrame(existing_values[1:], columns=existing_values[0])
            if 'Date' in existing_df.columns:
                existing_df['Date'] = pd.to_datetime(existing_df['Date'])
        else:
            existing_df = pd.DataFrame()
            
    except Exception as e:
        print(f"Erreur lors de la lecture des données existantes: {e}")
        # Crée la feuille si elle n'existe pas
        request = {
            'addSheet': {
                'properties': {
                    'title': SHEET_NAME
                }
            }
        }
        sheets_service.spreadsheets().batchUpdate(
            spreadsheetId=spreadsheet_id,
            body={'requests': [request]}
        ).execute()
        existing_df = pd.DataFrame()
    
    # Combine les nouvelles données
    new_data = pd.concat(csv_data_list, ignore_index=True)
    new_data = new_data.drop_duplicates()
        
    if not existing_df.empty:
        # Combine les données existantes avec les nouvelles données
        combined_data = pd.concat([existing_df, new_data], ignore_index=True)
        # Supprime les doublons en gardant la dernière occurrence
        combined_data = combined_data.drop_duplicates(subset=['Date'], keep='last')
    else:
        combined_data = new_data
    
    # Trie les données par date
    combined_data = combined_data.sort_values('Date', ascending=False)
    
    # Convertit la colonne Date en format string
    combined_data['Date'] = combined_data['Date'].dt.strftime('%Y-%m-%d %H:%M:%S')
    
    # Remplace les NaN par des chaînes vides
    combined_data = combined_data.fillna('')
    
    # Convertit les données en valeurs pour Google Sheets
    values = combined_data.values.tolist()
    values.insert(0, combined_data.columns.tolist())
    
    # Met à jour les données
    body = {
        'values': values
    }
    sheets_service.spreadsheets().values().update(
        spreadsheetId=spreadsheet_id,
        range=f'{SHEET_NAME}!A1',
        valueInputOption='RAW',
        body=body
    ).execute()

    return combined_data

def main():
    # Configuration
    SPREADSHEET_ID = '1cNtmpindZrsDM98fdglMkMi5We_eRY9pyewOnfEm5gI'
    
    # Authentification
    creds = get_google_auth()
    
    # Création des services Google
    drive_service = build('drive', 'v3', credentials=creds)
    sheets_service = build('sheets', 'v4', credentials=creds)
    
    # Récupération des fichiers CSV
    csv_files = get_csv_files(drive_service)
    
    # Liste pour stocker tous les DataFrames
    all_data = []
    
    for file in csv_files:
        print(f"Lecture du fichier {file['name']}...")
        # Télécharge et lit le fichier CSV
        file_content = drive_service.files().get_media(fileId=file['id']).execute()
        # Lecture du CSV avec les bonnes options
        csv_data = pd.read_csv(
            pd.io.common.BytesIO(file_content),
            parse_dates=['Date'],
            index_col=False,  # Désactive complètement l'utilisation d'un index
            header=0,  # Force la première ligne comme en-tête
            decimal=','  # Spécifie que la virgule est le séparateur décimal
        )
        all_data.append(csv_data)
   
    # Met à jour la feuille unique avec toutes les données combinées
    print("Mise à jour de la feuille Google Sheets...")
    combined_health_data = update_sheet(sheets_service, SPREADSHEET_ID, all_data)
    print("Mise à jour terminée avec succès")
    
    return combined_health_data