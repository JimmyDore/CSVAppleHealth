import pandas as pd
import matplotlib.pyplot as plt
import os
from slack import SlackNotifier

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

def plot_weight_evolution(analysis_df, days=30, save_path=None):
    """Crée un graphique comparant l'évolution réelle et théorique du poids.
    
    Args:
        analysis_df: DataFrame contenant les données d'analyse
        days: Nombre de jours précédents à afficher
        save_path: Chemin où sauvegarder l'image. Si None, affiche le graphique
    """
    # Convertit la colonne Date en datetime si ce n'est pas déjà fait
    analysis_df['Date'] = pd.to_datetime(analysis_df['Date'])
    
    # Exclut le jour courant
    current_date = pd.Timestamp.now().normalize()
    df_filtered = analysis_df[analysis_df['Date'].dt.normalize() < current_date]

    # Filter for the specified number of days
    df_filtered = df_filtered[df_filtered['Date'] > (pd.Timestamp.now() - pd.Timedelta(days=days))]
    
    # Trie les données par date
    df_sorted = df_filtered.sort_values('Date')

    # Calcule les poids théoriques cumulés à partir de 82kg
    START_WEIGHT = 82
    df_sorted['theoretical_weight_sensor'] = START_WEIGHT + df_sorted['weight_change_sensor'].cumsum()
    df_sorted['theoretical_weight_conservative'] = START_WEIGHT + df_sorted['weight_change_conservative'].cumsum()

    # Crée le graphique
    plt.figure(figsize=(12, 6))
    
    # Add weekend highlighting without legend entry
    date_range = pd.date_range(start=df_sorted['Date'].min(), end=df_sorted['Date'].max())
    for date in date_range:
        if date.weekday() >= 5:  # 5 = Saturday, 6 = Sunday
            plt.axvspan(date, date + pd.Timedelta(days=1), 
                       alpha=0.1, color='gray', label=None)
    
    # Trace les trois lignes
    weight_data = df_sorted[df_sorted['weight'].notna()]
    plt.plot(weight_data['Date'], weight_data['weight'], 
             label='Poids réel', marker='o', linewidth=2, linestyle='-')
    plt.plot(df_sorted['Date'], df_sorted['theoretical_weight_sensor'], 
             label='Poids théorique (capteurs)', linestyle='--')
    plt.plot(df_sorted['Date'], df_sorted['theoretical_weight_conservative'], 
             label='Poids théorique (conservateur)', linestyle=':')
    
    # Personnalise le graphique
    plt.title(f'Évolution du poids : réel vs théorique (derniers {days} jours)')
    plt.xlabel('Date')
    plt.ylabel('Poids (kg)')
    plt.grid(True, linestyle='--', alpha=0.7)
    plt.legend()
    
    # Rotation des dates pour une meilleure lisibilité
    plt.xticks(rotation=45)
    
    # Ajuste automatiquement les marges
    plt.tight_layout()
    
    if save_path:
        # Create directory if it doesn't exist
        os.makedirs(os.path.dirname(save_path), exist_ok=True)
        plt.savefig(save_path)
        plt.close()
    else:
        plt.show()

def analyze_macronutrient_distribution(df, days=30, save_path=None):
    """
    Analyse la répartition des macronutriments et compare avec les valeurs cibles
    
    Args:
        df: DataFrame contenant les données
        days: Nombre de jours à afficher
        save_path: Chemin où sauvegarder l'image. Si None, affiche le graphique
    """
    # S'assurer que la Date est en datetime et définir comme index
    df = df.copy()
    df['Date'] = pd.to_datetime(df['Date'])
    
    # Exclut le jour courant
    current_date = pd.Timestamp.now().normalize()
    df = df[df['Date'].dt.normalize() < current_date]
    
    df.set_index('Date', inplace=True)
    df = df.sort_index()
    
    # Filtrer les derniers jours
    cutoff_date = current_date - pd.Timedelta(days=days)
    df = df[df.index > cutoff_date]
    
    # Convertir les colonnes en numérique
    df['Protein (g)'] = pd.to_numeric(df['Protein (g)'], errors='coerce')
    df['Carbohydrates (g)'] = pd.to_numeric(df['Carbohydrates (g)'], errors='coerce')
    df['Total Fat (g)'] = pd.to_numeric(df['Total Fat (g)'], errors='coerce')
    
    # Calculer les calories de chaque macronutriment
    # 1g de protéines = 4 kcal, 1g de glucides = 4 kcal, 1g de lipides = 9 kcal
    df['Calories_Proteines'] = df['Protein (g)'] * 4
    df['Calories_Glucides'] = df['Carbohydrates (g)'] * 4
    df['Calories_Lipides'] = df['Total Fat (g)'] * 9
    
    # Calculer le total des calories
    df['Total_Calories'] = df['Calories_Proteines'] + df['Calories_Glucides'] + df['Calories_Lipides']
    
    # Calculer les pourcentages réels
    df['Pct_Proteines'] = (df['Calories_Proteines'] / df['Total_Calories']) * 100
    df['Pct_Glucides'] = (df['Calories_Glucides'] / df['Total_Calories']) * 100
    df['Pct_Lipides'] = (df['Calories_Lipides'] / df['Total_Calories']) * 100
    
    # Créer le graphique
    plt.figure(figsize=(12, 6))
    
    # Tracer les lignes des valeurs cibles
    plt.axhline(y=50, color='g', linestyle='--', alpha=0.5, label='Objectif Glucides (50%)')
    plt.axhline(y=20, color='r', linestyle='--', alpha=0.5, label='Objectif Protéines (20%)')
    plt.axhline(y=30, color='b', linestyle='--', alpha=0.5, label='Objectif Lipides (30%)')
    
    # Tracer les valeurs réelles
    plt.plot(df.index, df['Pct_Glucides'], color='g', label='Glucides')
    plt.plot(df.index, df['Pct_Proteines'], color='r', label='Protéines')
    plt.plot(df.index, df['Pct_Lipides'], color='b', label='Lipides')
    
    plt.title(f'Répartition des macronutriments (derniers {days} jours)')
    plt.xlabel('Date')
    plt.ylabel('Pourcentage des calories totales')
    plt.legend()
    plt.grid(True, alpha=0.3)
    
    # Rotation des dates pour une meilleure lisibilité
    plt.xticks(rotation=45)
    
    plt.tight_layout()
    
    if save_path:
        # Create directory if it doesn't exist
        os.makedirs(os.path.dirname(save_path), exist_ok=True)
        plt.savefig(save_path)
        plt.close()
    else:
        plt.show()
    return plt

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
    
    # Generate and save all charts
    plot_weight_evolution(weight_analysis, days=7, save_path='images/weight_evolution_week.png')
    plot_weight_evolution(weight_analysis, days=30, save_path='images/weight_evolution_month.png')
    analyze_macronutrient_distribution(combined_health_data, days=7, save_path='images/macronutrients_week.png')
    analyze_macronutrient_distribution(combined_health_data, days=30, save_path='images/macronutrients_month.png')
        
    # Send charts to Slack
    try:
        slack = SlackNotifier()
        channel_id = os.environ.get('SLACK_CHANNEL_ID')
        if not channel_id:
            print("Warning: SLACK_CHANNEL_ID not set in environment variables")
            return
            
        slack.send_weight_analysis(
            weekly_chart_path='images/weight_evolution_week.png',
            monthly_chart_path='images/weight_evolution_month.png',
            macronutrients_week_path='images/macronutrients_week.png',
            macronutrients_month_path='images/macronutrients_month.png',
            body_composition_week_path='images/body_composition_week.png',
            body_composition_month_path='images/body_composition_month.png',
            channel=channel_id
        )
    except Exception as e:
        print(f"Failed to send charts to Slack: {e}")


