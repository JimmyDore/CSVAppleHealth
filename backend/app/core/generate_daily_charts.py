import traceback
import matplotlib
matplotlib.use('Agg')  # Add this at the top of the file, before importing pyplot
import pandas as pd
import matplotlib.pyplot as plt
import os
from datetime import datetime, timedelta
from sqlalchemy import select
from app.db.models import HealthMetric
from app.db.session import get_db
from app.core.config import settings
from app.core.slack import SlackNotifier
from uuid import UUID

def fetch_health_data(db, user_id, days=30):
    """Fetch health data from database for the specified user and time period."""
    end_date = datetime.now().date()
    start_date = end_date - timedelta(days=days)
    
    # Define metrics we need
    metrics = [
        'weight_body_mass',
        'active_energy',
        'dietary_energy',
        'basal_energy_burned',  # equivalent to resting energy
        'protein',
        'carbohydrates',
        'total_fat'
    ]
    
    # Query data
    stmt = select(HealthMetric).where(
        HealthMetric.user_id == user_id,
        HealthMetric.date >= start_date,
        HealthMetric.date <= end_date,
        HealthMetric.metric.in_(metrics)
    ).order_by(HealthMetric.date.asc())
    
    # Print some debug info
    print(f"Fetching data from {start_date} to {end_date}")
    
    results = db.execute(stmt).scalars().all()
    
    # Debug: print the date range we got
    if results:
        dates = [r.date for r in results]
        print(f"Got data from {min(dates)} to {max(dates)}")
    
    # Convert to DataFrame
    data = []
    for record in results:
        data.append({
            'Date': record.date,
            'metric': record.metric,
            'value': record.quantity,
            'units': record.units
        })
    
    df = pd.DataFrame(data)
    
    # Pivot the data to get metrics as columns
    pivoted_df = df.pivot(
        index='Date',
        columns='metric',
        values='value'
    ).reset_index()
    
    # Rename columns to match the old format
    column_mapping = {
        'weight_body_mass': 'Weight/Body Mass (kg)',
        'active_energy': 'Active Energy (kcal)',
        'dietary_energy': 'Dietary Energy (kcal)',
        'basal_energy_burned': 'Resting Energy (kcal)',
        'protein': 'Protein (g)',
        'carbohydrates': 'Carbohydrates (g)',
        'total_fat': 'Total Fat (g)'
    }
    
    pivoted_df.rename(columns=column_mapping, inplace=True)
    
    return pivoted_df

def calculate_bmr(weight, height_cm, age, is_male=True):
    """Calcule le métabolisme de base (BMR) selon la formule de Mifflin-St Jeor.
    
    Args:
        weight: poids en kg
        height_cm: taille en cm
        age: âge en années
        is_male: True si homme, False si femme
    
    Returns:
        BMR en kcal/jour
    """
    bmr = (10 * weight) + (6.25 * height_cm) - (5 * age)
    if is_male:
        bmr += 5
    else:
        bmr -= 161
    return bmr

def analyze_weight_evolution(health_data):
    """Analyse l'évolution du poids et calcule les déficits caloriques."""
    # Copie du DataFrame pour éviter de modifier l'original
    analysis_df = health_data.copy()
    
    # Paramètres de l'utilisateur
    HEIGHT_CM = 176  # Votre taille en cm
    AGE = 29        # Votre âge
    IS_MALE = True  # Votre genre
    
    # Check for required columns and add them if missing
    required_columns = {
        'Active Energy (kcal)': 'active_energy',
        'Dietary Energy (kcal)': 'dietary_energy', 
        'Resting Energy (kcal)': 'resting_energy',
        'Weight/Body Mass (kg)': 'weight'
    }
    
    # Add missing columns with NaN values
    for col_name in required_columns.keys():
        if col_name not in analysis_df.columns:
            print(f"Warning: Column '{col_name}' not found in data, adding with NaN values")
            analysis_df[col_name] = pd.NA
    
    # Crée des colonnes temporaires avec les nouveaux noms
    analysis_df['active_energy'] = pd.to_numeric(analysis_df['Active Energy (kcal)'], errors='coerce')
    analysis_df['dietary_energy'] = pd.to_numeric(analysis_df['Dietary Energy (kcal)'], errors='coerce')
    analysis_df['resting_energy'] = pd.to_numeric(analysis_df['Resting Energy (kcal)'], errors='coerce')
    analysis_df['weight'] = pd.to_numeric(analysis_df['Weight/Body Mass (kg)'], errors='coerce')

    # Forward fill weight values to use last known weight
    analysis_df['weight_for_bmr'] = analysis_df['weight'].ffill()
    # Backward fill for the first days if no weight is available
    analysis_df['weight_for_bmr'] = analysis_df['weight_for_bmr'].bfill()
    
    # Calcul du BMR théorique pour chaque jour en fonction du poids
    analysis_df['theoretical_bmr'] = analysis_df['weight_for_bmr'].apply(
        lambda w: calculate_bmr(w, HEIGHT_CM, AGE, IS_MALE)
    )
    
    # Shift weight data backward by one day to align with previous day's calories
    analysis_df['weight'] = analysis_df['weight'].shift(1)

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
        - (analysis_df.loc[mask, 'active_energy'] / 1.3)  # Division par 1.3 au lieu de 2
        - analysis_df.loc[mask, 'theoretical_bmr']  # Utilisation du BMR théorique au lieu de 1800 fixe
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

def plot_weight_evolution(analysis_df, days=30, save_path=None, ax=None):
    """Same implementation but uses provided axis if given"""
    if ax is None:
        fig, ax = plt.subplots(figsize=(12, 6))
        
        
    # Convertit la colonne Date en datetime si ce n'est pas déjà fait
    analysis_df['Date'] = pd.to_datetime(analysis_df['Date'])

    # Trie les données par date (ascending order)
    df_sorted = analysis_df.sort_values('Date', ascending=True)

    # Check if we have weight data to plot
    weight_mask = df_sorted['weight'].notna()
    if not weight_mask.any():
        print("No weight data found")
        return
    
    # Plot actual weight measurements
    weight_data = df_sorted[df_sorted['weight'].notna()]
    ax.plot(weight_data['Date'], weight_data['weight'], 
             label='Poids réel', marker='o', linewidth=2, linestyle='-')
    
    # Only calculate and plot theoretical weights if we have caloric data
    caloric_mask = df_sorted['weight_change_sensor'].notna()
    if caloric_mask.any():
        first_caloric_date = df_sorted[caloric_mask]['Date'].iloc[0]
        
        # Find the closest weight measurement to this date
        weight_measurements = df_sorted[weight_mask]
        time_diff = (weight_measurements['Date'] - first_caloric_date).abs()
        closest_weight_row = weight_measurements.iloc[time_diff.argmin()]
        closest_weight = closest_weight_row['weight']

        # Calculate theoretical weights from this starting point
        df_sorted['theoretical_weight_sensor'] = closest_weight + df_sorted['weight_change_sensor'].cumsum()
        df_sorted['theoretical_weight_conservative'] = closest_weight + df_sorted['weight_change_conservative'].cumsum()

        # Plot theoretical weight lines
        ax.plot(df_sorted['Date'], df_sorted['theoretical_weight_sensor'], 
                 label='Estimation du poids avec déficit calorique APPLE WATCH (énergie activité capteurs + énergie repos capteurs)', linestyle='--')
        ax.plot(df_sorted['Date'], df_sorted['theoretical_weight_conservative'], 
                 label='Estimation du poids avec déficit calorique LESS OPTIMISTIC (énergie activité capteurs / 1.3 + énergie théorique)', linestyle=':')
    
    # Personnalise le graphique
    ax.set_title(f'Évolution du poids : réel vs théorique (derniers {days} jours)')
    ax.set_xlabel('Date')
    ax.set_ylabel('Poids (kg)')
    ax.grid(True, linestyle='--', alpha=0.7)
    ax.legend()
    
    # Rotation des dates pour une meilleure lisibilité
    ax.tick_params(axis='x', rotation=45)
    
    if save_path:
        # Create directory if it doesn't exist
        os.makedirs(os.path.dirname(save_path), exist_ok=True)
        plt.savefig(save_path)
        plt.close()
    elif ax is None:  # Only show if we created our own figure
        plt.tight_layout()  # Only call tight_layout when creating own figure
        plt.show()

def analyze_macronutrient_distribution(df, days=30, save_path=None, ax=None):
    """Same implementation but uses provided axis if given"""
    if ax is None:
        fig, ax = plt.subplots(figsize=(12, 6))
        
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
    
    # Check for required macronutrient columns and add them if missing
    macro_columns = ['Protein (g)', 'Carbohydrates (g)', 'Total Fat (g)']
    for col_name in macro_columns:
        if col_name not in df.columns:
            print(f"Warning: Column '{col_name}' not found in data, adding with NaN values")
            df[col_name] = pd.NA
    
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
    
    # Tracer les lignes des valeurs cibles
    ax.axhline(y=50, color='g', linestyle='--', alpha=0.5, label='Objectif Glucides (50%)')
    ax.axhline(y=20, color='r', linestyle='--', alpha=0.5, label='Objectif Protéines (20%)')
    ax.axhline(y=30, color='b', linestyle='--', alpha=0.5, label='Objectif Lipides (30%)')
    
    # Tracer les valeurs réelles
    ax.plot(df.index, df['Pct_Glucides'], color='g', label='Glucides')
    ax.plot(df.index, df['Pct_Proteines'], color='r', label='Protéines')
    ax.plot(df.index, df['Pct_Lipides'], color='b', label='Lipides')
    
    ax.set_title(f'Répartition des macronutriments (derniers {days} jours)')
    ax.set_xlabel('Date')
    ax.set_ylabel('Pourcentage des calories totales')
    ax.legend()
    ax.grid(True, alpha=0.3)
    
    # Rotation des dates pour une meilleure lisibilité
    ax.tick_params(axis='x', rotation=45)
    
    if save_path:
        # Create directory if it doesn't exist
        os.makedirs(os.path.dirname(save_path), exist_ok=True)
        plt.savefig(save_path)
        plt.close()
    elif ax is None:  # Only show if we created our own figure
        plt.tight_layout()  # Only call tight_layout when creating own figure
        plt.show()
    return ax

def plot_daily_calories(analysis_df, days=30, save_path=None, ax=None):
    """Same implementation but uses provided axis if given"""
    if ax is None:
        fig, ax = plt.subplots(figsize=(14, 8))  # Increased height from 6 to 8
        
    # Convertit la colonne Date en datetime si ce n'est pas déjà fait
    analysis_df['Date'] = pd.to_datetime(analysis_df['Date'])
    
    # Exclut le jour courant
    current_date = pd.Timestamp.now().normalize()
    df_filtered = analysis_df[analysis_df['Date'].dt.normalize() < current_date]

    # Filter for the specified number of days
    df_filtered = df_filtered[df_filtered['Date'] > (pd.Timestamp.now() - pd.Timedelta(days=days))]
    
    # Trie les données par date
    df_sorted = df_filtered.sort_values('Date')

    # Calcul des calories totales dépensées selon les capteurs
    df_sorted['total_calories_sensor'] = df_sorted['active_energy'] + df_sorted['resting_energy']
    
    # Calcul des calories totales dépensées (version conservative)
    df_sorted['total_calories_conservative'] = (df_sorted['active_energy'] / 1.3) + df_sorted['theoretical_bmr']

    # Add weekend highlighting
    date_range = pd.date_range(start=df_sorted['Date'].min(), end=df_sorted['Date'].max())
    for date in date_range:
        if date.weekday() >= 5:  # 5 = Saturday, 6 = Sunday
            ax.axvspan(date, date + pd.Timedelta(days=1), 
                       alpha=0.1, color='gray', label=None)
    
    # Calculate y-axis limits before plotting, handling NaN values
    valid_values = []
    for col in ['dietary_energy', 'total_calories_sensor', 'total_calories_conservative']:
        col_values = df_sorted[col].dropna()
        if not col_values.empty:
            valid_values.extend(col_values.tolist())
    
    if valid_values:
        max_calories = max(valid_values)
        min_calories = min(valid_values)
        y_range = max_calories - min_calories
        
        # Set y-axis limits with extra space for annotations
        ax.set_ylim(min_calories - (y_range * 0.1), max_calories + (y_range * 0.3))
    else:
        # If no valid data, set default limits
        ax.set_ylim(0, 3000)  # Default calorie range
    
    # Trace les trois lignes
    ax.plot(df_sorted['Date'], df_sorted['dietary_energy'], 
             label='Calories ingérées', marker='o', linewidth=2, linestyle='-', color='green')
    ax.plot(df_sorted['Date'], df_sorted['total_calories_sensor'], 
             label='Calories dépensées (capteurs)', linestyle='--', color='red')
    ax.plot(df_sorted['Date'], df_sorted['total_calories_conservative'], 
             label='Calories dépensées (conservateur)', linestyle=':', color='orange')
    
    # Add debug prints
    print(f"Number of days with dietary data: {df_sorted['dietary_energy'].notna().sum()}")
    
    # Calculate deficits for annotation
    df_sorted['deficit_sensor'] = df_sorted['dietary_energy'] - df_sorted['total_calories_sensor']
    df_sorted['deficit_conservative'] = df_sorted['dietary_energy'] - df_sorted['total_calories_conservative']
    
    # Add deficit annotations for each day
    annotation_count = 0
    for i, (idx, row) in enumerate(df_sorted.iterrows()):
        if pd.notna(row['dietary_energy']):  # Only annotate days with dietary data
            # Format deficit strings with + sign for surplus
            sensor_deficit = int(row['deficit_sensor']) if pd.notna(row['deficit_sensor']) else None
            cons_deficit = int(row['deficit_conservative']) if pd.notna(row['deficit_conservative']) else None
            
            sensor_text = f"S: {'+' if sensor_deficit > 0 else ''}{sensor_deficit}" if sensor_deficit is not None else "S: N/A"
            cons_text = f"C: {'+' if cons_deficit > 0 else ''}{cons_deficit}" if cons_deficit is not None else "C: N/A"
            
            # Position annotation above the highest line for that day
            valid_values_row = [v for v in [row['dietary_energy'], row['total_calories_sensor'], row['total_calories_conservative']] if pd.notna(v)]
            if valid_values_row:
                y_pos = max(valid_values_row) + (y_range * 0.15 if 'y_range' in locals() else 200)
            else:
                y_pos = 2000  # Default position if no valid data
                        
            # Add text annotation using the date directly instead of index
            annotation = ax.annotate(
                f"{sensor_text}\n{cons_text}",
                xy=(row['Date'], y_pos),
                xytext=(0, 5),
                textcoords='offset points',
                ha='center',
                va='bottom',
                fontsize=8,
                bbox=dict(boxstyle='round,pad=0.3', fc='white', ec='gray', alpha=0.8)
            )
            annotation_count += 1
        
    # Calculate total deficits for the period
    total_sensor_deficit = df_sorted['deficit_sensor'].sum() if df_sorted['deficit_sensor'].notna().any() else 0
    total_conservative_deficit = df_sorted['deficit_conservative'].sum() if df_sorted['deficit_conservative'].notna().any() else 0
    avg_sensor_deficit = df_sorted['deficit_sensor'].mean() if df_sorted['deficit_sensor'].notna().any() else 0
    avg_conservative_deficit = df_sorted['deficit_conservative'].mean() if df_sorted['deficit_conservative'].notna().any() else 0
    
    # Add explanation to legend with totals
    ax.plot([], [], label='S: Déficit capteurs', linestyle='', marker='')
    ax.plot([], [], label='C: Déficit conservateur', linestyle='', marker='')
    ax.plot([], [], label=f'Total S: {int(total_sensor_deficit):,} kcal ({int(avg_sensor_deficit):,} kcal/jour)', 
             linestyle='', marker='')
    ax.plot([], [], label=f'Total C: {int(total_conservative_deficit):,} kcal ({int(avg_conservative_deficit):,} kcal/jour)', 
             linestyle='', marker='')
    
    # Personnalise le graphique
    ax.set_title(f'Bilan calorique quotidien (derniers {days} jours)')
    ax.set_xlabel('Date')
    ax.set_ylabel('Calories (kcal)')
    ax.grid(True, linestyle='--', alpha=0.7)
    ax.legend(bbox_to_anchor=(1.05, 1), loc='upper left')
    
    # Rotation des dates pour une meilleure lisibilité
    ax.tick_params(axis='x', rotation=45)
    
    if save_path:
        # Create directory if it doesn't exist
        os.makedirs(os.path.dirname(save_path), exist_ok=True)
        plt.savefig(save_path, bbox_inches='tight', dpi=300, facecolor='white')
        plt.close()
    elif ax is None:  # Only show if we created our own figure
        plt.tight_layout()  # Only call tight_layout when creating own figure
        plt.show()

def fetch_cardio_data(db, user_id, days=30):
    """Fetch cardiovascular-related metrics from database."""
    end_date = datetime.now().date()
    start_date = end_date - timedelta(days=days)
    
    metrics = [
        'heart_rate',              # Heart rate (count/min)
        'vo2_max',                 # VO2 max (ml/(kg·min))
        'cardio_recovery',         # Recovery rate (count/min)
        'physical_effort',         # Exercise intensity (kcal/hr·kg)
        'apple_exercise_time'      # Exercise duration (min)
    ]
    
    # Query data
    stmt = select(HealthMetric).where(
        HealthMetric.user_id == user_id,
        HealthMetric.date >= start_date,
        HealthMetric.date <= end_date,
        HealthMetric.metric.in_(metrics)
    ).order_by(HealthMetric.date.asc())
    
    results = db.execute(stmt).scalars().all()
    
    # Convert to DataFrame
    data = []
    for record in results:
        data.append({
            'Date': record.date,
            'metric': record.metric,
            'value': record.quantity,
            'units': record.units
        })
    
    df = pd.DataFrame(data)
    
    # Pivot the data to get metrics as columns
    pivoted_df = df.pivot(
        index='Date',
        columns='metric',
        values='value'
    ).reset_index()
    
    # Rename columns to more readable format
    column_mapping = {
        'heart_rate': 'Resting Heart Rate (bpm)',
        'vo2_max': 'VO2 Max (ml/kg/min)',
        'cardio_recovery': 'Heart Rate Recovery (bpm)',
        'apple_exercise_time': 'Exercise Duration (min)',
        'physical_effort': 'Exercise Intensity (kcal/hr·kg)'
    }
    pivoted_df.rename(columns=column_mapping, inplace=True)
    
    return pivoted_df

def plot_cardio_dashboard(cardio_data, days=30, save_path=None):
    """Create a multi-panel cardiovascular health dashboard."""
    # Convert Date to datetime if needed and sort
    cardio_data['Date'] = pd.to_datetime(cardio_data['Date'])
    cardio_data = cardio_data.sort_values('Date')
    
    # Filter for the last N days
    cutoff_date = pd.Timestamp.now() - pd.Timedelta(days=days)
    cardio_data = cardio_data[cardio_data['Date'] > cutoff_date]
    
    # Create figure with 3 subplots
    fig = plt.figure(figsize=(15, 12))
    gs = fig.add_gridspec(3, 1, height_ratios=[1, 1, 1], hspace=0.3)
    
    # Panel 1: VO2 Max and Resting Heart Rate
    ax1 = fig.add_subplot(gs[0])
    
    # Plot Resting Heart Rate with interpolation
    mask = cardio_data['Resting Heart Rate (bpm)'].notna()
    line1 = ax1.plot(cardio_data.loc[mask, 'Date'], 
                     cardio_data.loc[mask, 'Resting Heart Rate (bpm)'],
                     color='red', label='Resting Heart Rate', 
                     marker='o', linestyle='-', linewidth=1.5)
    ax1.set_ylabel('Resting Heart Rate (bpm)', color='red')
    ax1.tick_params(axis='y', labelcolor='red')
    
    # Create second y-axis for VO2 Max
    ax1_twin = ax1.twinx()
    mask = cardio_data['VO2 Max (ml/kg/min)'].notna()
    line2 = ax1_twin.plot(cardio_data.loc[mask, 'Date'],
                         cardio_data.loc[mask, 'VO2 Max (ml/kg/min)'],
                         color='blue', label='VO2 Max',
                         marker='s', linestyle='-', linewidth=1.5)
    ax1_twin.set_ylabel('VO2 Max (ml/kg/min)', color='blue')
    ax1_twin.tick_params(axis='y', labelcolor='blue')
    
    # Add legend
    lines = line1 + line2
    labels = [l.get_label() for l in lines]
    ax1.legend(lines, labels, loc='upper left')
    
    # Panel 2: Exercise Duration and Intensity
    ax2 = fig.add_subplot(gs[1])
    
    # Plot Exercise Duration as bars
    mask = cardio_data['Exercise Duration (min)'].notna()
    bars = ax2.bar(cardio_data.loc[mask, 'Date'], 
                   cardio_data.loc[mask, 'Exercise Duration (min)'],
                   alpha=0.3, color='green', label='Exercise Duration')
    ax2.set_ylabel('Exercise Duration (min)', color='green')
    ax2.tick_params(axis='y', labelcolor='green')
    
    # Create second y-axis for Intensity
    ax2_twin = ax2.twinx()
    mask = cardio_data['Exercise Intensity (kcal/hr·kg)'].notna()
    line3 = ax2_twin.plot(cardio_data.loc[mask, 'Date'],
                         cardio_data.loc[mask, 'Exercise Intensity (kcal/hr·kg)'],
                         color='orange', label='Intensity',
                         marker='o', linestyle='-', linewidth=1.5)
    ax2_twin.set_ylabel('Exercise Intensity (kcal/hr·kg)', color='orange')
    ax2_twin.tick_params(axis='y', labelcolor='orange')
    
    # Add legend
    lines = [bars, line3[0]]
    labels = [l.get_label() for l in lines]
    ax2.legend(lines, labels, loc='upper left')
    
    # Panel 3: Heart Rate Recovery
    ax3 = fig.add_subplot(gs[2])
    mask = cardio_data['Heart Rate Recovery (bpm)'].notna()
    ax3.plot(cardio_data.loc[mask, 'Date'],
             cardio_data.loc[mask, 'Heart Rate Recovery (bpm)'],
             color='purple', label='Heart Rate Recovery',
             marker='o', linestyle='-', linewidth=1.5)
    ax3.set_ylabel('Heart Rate Recovery (bpm)')
    ax3.legend(loc='upper left')
    
    # Add weekend highlighting to all panels
    for ax in [ax1, ax2, ax3]:
        date_range = pd.date_range(start=cardio_data['Date'].min(),
                                 end=cardio_data['Date'].max())
        for date in date_range:
            if date.weekday() >= 5:  # Weekend
                ax.axvspan(date, date + pd.Timedelta(days=1),
                          alpha=0.1, color='gray')
    
    # Common formatting
    for ax in [ax1, ax2, ax3]:
        ax.grid(True, linestyle='--', alpha=0.7)
        ax.tick_params(axis='x', rotation=45)
    
    # Set title
    fig.suptitle(f'Cardiovascular Health Dashboard (Last {days} Days)',
                 fontsize=16, y=0.95)
    
    # Adjust layout
    plt.tight_layout()
    
    if save_path:
        # Create directory if it doesn't exist
        os.makedirs(os.path.dirname(save_path), exist_ok=True)
        plt.savefig(save_path, bbox_inches='tight', dpi=300)
        plt.close()
    else:
        plt.show()

def _add_weekend_highlighting(ax, start_date, end_date):
    """Add weekend highlighting to the given axis.
    
    Args:
        ax: Matplotlib axis object
        start_date: Start date for the highlighting
        end_date: End date for the highlighting
    """
    date_range = pd.date_range(start=start_date, end=end_date)
    for date in date_range:
        if date.weekday() >= 5:  # Weekend
            ax.axvspan(date, date + pd.Timedelta(days=1),
                      alpha=0.1, color='gray', label=None)

def _apply_common_formatting(ax):
    """Apply common formatting to an axis."""
    ax.grid(True, linestyle='--', alpha=0.7)
    ax.tick_params(axis='x', rotation=45)
    ax.spines['top'].set_visible(False)  # Remove top border
    ax.spines['right'].set_visible(False)  # Remove right border

def plot_weight_and_calories_dashboard(analysis_df, health_data, days=30, save_path=None):
    """Create a multi-panel weight and calories dashboard using existing chart functions.
    
    Args:
        analysis_df: DataFrame containing weight analysis data
        health_data: DataFrame containing health metrics data
        days: Number of days to display
        save_path: Path to save the figure, if None the figure is displayed
    """
    # Create figure with better dimensions and spacing
    fig = plt.figure(figsize=(15, 14))  # Increased height
    gs = fig.add_gridspec(3, 1, height_ratios=[1, 1.2, 0.8], hspace=0.4)  # Adjusted ratios and spacing
    
    # Panel 1: Weight Evolution
    ax1 = fig.add_subplot(gs[0])
    plot_weight_evolution(analysis_df, days=days, ax=ax1)
    
    # Panel 2: Daily Calories
    ax2 = fig.add_subplot(gs[1])
    plot_daily_calories(analysis_df, days=days, ax=ax2)
    
    # Panel 3: Macronutrient Distribution
    ax3 = fig.add_subplot(gs[2])
    analyze_macronutrient_distribution(health_data, days=days, ax=ax3)
    
    # Set title
    fig.suptitle(f'Weight and Nutrition Dashboard (Last {days} Days)',
                 fontsize=16, y=0.95)
    
    # Adjust layout
    plt.tight_layout()
    
    # Add weekend highlighting to all panels
    start_date = analysis_df['Date'].min()
    end_date = analysis_df['Date'].max()
    for ax in [ax1, ax2, ax3]:
        _add_weekend_highlighting(ax, start_date, end_date)
    
    for ax in [ax1, ax2, ax3]:
        _apply_common_formatting(ax)
    
    if save_path:
        # Create directory if it doesn't exist
        os.makedirs(os.path.dirname(save_path), exist_ok=True)
        plt.savefig(save_path, bbox_inches='tight', dpi=300)
        plt.close()
    else:
        plt.show()

def generate_daily_charts(days: int = 60):
    try:
        user_id = UUID("a3ded56b-a4c6-49ef-8953-b8f1b0648145")
        """Generate and send daily health charts for a user."""
        # Create images directory if it doesn't exist
        os.makedirs('images', exist_ok=True)
        
        # Get database session
        db = next(get_db())
        
        # Fetch health data
        health_data = fetch_health_data(db, user_id, days)
        cardio_data = fetch_cardio_data(db, user_id, days)
        
        # Analyze weight evolution
        weight_analysis = analyze_weight_evolution(health_data)
        
        # Generate and save dashboards
        plot_weight_and_calories_dashboard(
            weight_analysis,
            health_data,
            days=days,
            save_path='images/weight_nutrition_dashboard.png'
        )
        
        # Add cardiovascular dashboard
        plot_cardio_dashboard(
            cardio_data,
            days=days,
            save_path='images/cardio_dashboard_month.png'
        )
        
        # Send charts to Slack
        slack = SlackNotifier()
        
        if not settings.SLACK_CHANNEL_ID:
            print("Warning: SLACK_CHANNEL_ID not set in environment variables")
            return
            
        slack.send_weight_analysis(
            weight_nutrition_dashboard_path='images/weight_nutrition_dashboard.png',
            cardio_dashboard_path='images/cardio_dashboard_month.png',
            channel=settings.SLACK_CHANNEL_ID
        )
            
        db.close()
    except Exception as e:
        slack = SlackNotifier()
        slack.send_error_message(error_message=f"Error generating daily charts: {traceback.format_exc()}", channel=settings.SLACK_CHANNEL_ID)
        raise

if __name__ == "__main__":
    # For testing purposes  # Replace with actual user ID
    generate_daily_charts()