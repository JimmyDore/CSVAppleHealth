from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from google.auth.transport.requests import Request
from googleapiclient.discovery import build
import pandas as pd
import os.path
import pickle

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
    """Récupère tous les fichiers du dossier Health Auto Export/Apple Health."""
    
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
          "name='Apple Health 2' and " +
          "mimeType='application/vnd.google-apps.folder'",
        spaces='drive',
        fields='files(id)'
    ).execute()
    
    subfolders = subfolder_results.get('files', [])
    if not subfolders:
        raise Exception("Dossier 'Apple Health' non trouvé")
    
    apple_health_id = subfolders[0]['id']
    
    # Récupère tous les fichiers non supprimés du sous-dossier Apple Health
    results = service.files().list(
        q=f"'{apple_health_id}' in parents and trashed=false",
        orderBy='name desc',
        pageSize=100,
        spaces='drive',
        fields='files(id, name, modifiedTime)',
        supportsAllDrives=True,
        includeItemsFromAllDrives=True
    ).execute()
    
    return results.get('files', [])

def update_sheet(sheets_service, spreadsheet_id, csv_data_list):
    """Met à jour la feuille avec toutes les données combinées."""
    SHEET_NAME = 'Health Data'  # Nom de la feuille unique
    
    try:
        # Vérifie si la feuille existe
        sheets_service.spreadsheets().get(
            spreadsheetId=spreadsheet_id,
            ranges=SHEET_NAME
        ).execute()
    except:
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
    
    # Combine toutes les données
    combined_data = pd.concat(csv_data_list, ignore_index=True)
    # Supprime les doublons si nécessaire
    combined_data = combined_data.drop_duplicates()
    
    # Filtre les données à partir du 28 janvier 2025
    cutoff_date = pd.Timestamp('2025-01-28')
    combined_data = combined_data[combined_data['Date'] >= cutoff_date]
    
    # Convertit la colonne Date en format string
    combined_data['Date'] = combined_data['Date'].dt.strftime('%Y-%m-%d %H:%M:%S')
    
    # Trie les données par date
    if 'Date' in combined_data.columns:
        combined_data = combined_data.sort_values('Date', ascending=False)
    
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
            header=0  # Force la première ligne comme en-tête
        )
        all_data.append(csv_data)
   
    # Met à jour la feuille unique avec toutes les données combinées
    print("Mise à jour de la feuille Google Sheets...")
    update_sheet(sheets_service, SPREADSHEET_ID, all_data)
    print("Mise à jour terminée avec succès")

if __name__ == '__main__':
    main() 