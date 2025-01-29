import pandas as pd
import matplotlib.pyplot as plt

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
    df_filtered = analysis_df[analysis_df['Date'].dt.normalize() < current_date]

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

def main(combined_health_data):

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
