from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from google.auth.transport.requests import Request
from googleapiclient.discovery import build
import pandas as pd
import os.path
import pickle
import matplotlib.pyplot as plt
from datetime import datetime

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
          "name='Apple Health 2' and " +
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
    recent_files = []
    
    for file in files:
        try:
            # Extrait la date du nom du fichier (format: HealthMetrics-YYYY-MM-DD.csv)
            date_str = file['name'].split('-', 1)[1].rsplit('.', 1)[0]  # Gets YYYY-MM-DD
            file_date = datetime.strptime(date_str, '%Y-%m-%d')
            
            # Calcule la différence en jours
            days_diff = (today - file_date).days
            
            if 0 <= days_diff <= 3:  # Inclut aujourd'hui et les 3 derniers jours
                recent_files.append(file)
        except (ValueError, IndexError):
            # Ignore les fichiers qui ne correspondent pas au format attendu
            continue
    
    return recent_files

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

def analyze_weight_evolution(health_data):
    """Analyse l'évolution du poids et calcule les déficits caloriques."""
    # Copie du DataFrame pour éviter de modifier l'original
    analysis_df = health_data.copy()
    
    # Crée des colonnes temporaires avec les nouveaux noms tout en gardant les originales
    analysis_df['active_energy'] = pd.to_numeric(analysis_df['Active Energy (kcal)'], errors='coerce')
    analysis_df['dietary_energy'] = pd.to_numeric(analysis_df['Dietary Energy (kcal)'], errors='coerce')
    analysis_df['resting_energy'] = pd.to_numeric(analysis_df['Resting Energy (kcal)'], errors='coerce')
    # Convert comma to period before converting to numeric
    analysis_df['weight'] = pd.to_numeric(analysis_df['Weight/Body Mass (kg)'].str.replace(',', '.'), errors='coerce')

    # Initialise les colonnes de déficit calorique avec NaN
    analysis_df['calory_deficit_sensor'] = pd.NA
    analysis_df['calory_deficit_conservative'] = pd.NA
    
    # Calcule les déficits caloriques uniquement pour les jours avec des données de nutrition
    mask = analysis_df['dietary_energy'].notna()
    
    # Calcul du déficit calorique basé sur les capteurs
    analysis_df.loc[mask, 'calory_deficit_sensor'] = (
        analysis_df.loc[mask, 'dietary_energy'] 
        - analysis_df.loc[mask, 'active_energy'] 
        - analysis_df.loc[mask, 'resting_energy']
    )
    
    # Calcul du déficit calorique moins optimiste
    analysis_df.loc[mask, 'calory_deficit_conservative'] = (
        analysis_df.loc[mask, 'dietary_energy'] 
        - (analysis_df.loc[mask, 'active_energy'] / 2)  # Division par 2 pour être moins optimiste
        - 1800  # Resting energy fixé à 1800
    )
    
    # Calcul de la variation de poids théorique (1kg = 7700kcal)
    # Un déficit calorique positif = gain de poids
    # Un déficit calorique négatif = perte de poids
    KCAL_PER_KG = 7700
    
    # Variation de poids basée sur les capteurs
    analysis_df['weight_change_sensor'] = analysis_df['calory_deficit_sensor'] / KCAL_PER_KG
    
    # Variation de poids moins optimiste
    analysis_df['weight_change_conservative'] = analysis_df['calory_deficit_conservative'] / KCAL_PER_KG
    
    return analysis_df

def plot_weight_evolution(analysis_df):
    """Crée un graphique comparant l'évolution réelle et théorique du poids."""
    # Convertit la colonne Date en datetime si ce n'est pas déjà fait
    analysis_df['Date'] = pd.to_datetime(analysis_df['Date'])
    
    # Exclut le jour courant
    current_date = pd.Timestamp.now().normalize()  # Date du jour sans l'heure
    # df_filtered = analysis_df[analysis_df['Date'].dt.normalize() < current_date]

    # Only the last 30 days
    df_filtered = analysis_df[analysis_df['Date'] > (pd.Timestamp.now() - pd.Timedelta(days=30))]
    
    # Trie les données par date
    df_sorted = df_filtered.sort_values('Date')

    # Calcule les poids théoriques cumulés à partir de 82kg
    START_WEIGHT = 82
    # Maintenant on ajoute les variations de poids (qui sont déjà positives pour les gains et négatives pour les pertes)
    df_sorted['theoretical_weight_sensor'] = START_WEIGHT + df_sorted['weight_change_sensor'].cumsum()
    df_sorted['theoretical_weight_conservative'] = START_WEIGHT + df_sorted['weight_change_conservative'].cumsum()
    

    # Crée le graphique
    plt.figure(figsize=(12, 6))
    
    # Trace les trois lignes
    # Only plot non-NaN weight values and connect them
    weight_data = df_sorted[df_sorted['weight'].notna()]
    plt.plot(weight_data['Date'], weight_data['weight'], 
             label='Poids réel', marker='o', linewidth=2, linestyle='-')
    plt.plot(df_sorted['Date'], df_sorted['theoretical_weight_sensor'], 
             label='Poids théorique (capteurs)', linestyle='--')
    plt.plot(df_sorted['Date'], df_sorted['theoretical_weight_conservative'], 
             label='Poids théorique (conservateur)', linestyle=':')
    
    # Personnalise le graphique
    plt.title('Évolution du poids : réel vs théorique')
    plt.xlabel('Date')
    plt.ylabel('Poids (kg)')
    plt.grid(True, linestyle='--', alpha=0.7)
    plt.legend()
    
    # Rotation des dates pour une meilleure lisibilité
    plt.xticks(rotation=45)
    
    # Ajuste automatiquement les marges
    plt.tight_layout()
    
    # Affiche le graphique
    plt.show()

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
    
    # Analyse des données
    print("Analyse de l'évolution du poids...")
    weight_analysis = analyze_weight_evolution(combined_health_data)
    print("Analyse terminée")
    
    # Dans la fonction main, vous pouvez afficher plus de colonnes :
    print("\nDernières analyses :")
    columns_to_display = [
        'Date', 
        'Weight/Body Mass (kg)', 'weight',
        'Active Energy (kcal)', 'active_energy',
        'Dietary Energy (kcal)', 'dietary_energy',
        'Resting Energy (kcal)', 'resting_energy',
        'calory_deficit_sensor',
        'calory_deficit_conservative',
        'weight_change_sensor',
        'weight_change_conservative'
    ]
    print(weight_analysis[columns_to_display])
    
    # Création du graphique
    plot_weight_evolution(weight_analysis)
    
if __name__ == '__main__':
    main() 