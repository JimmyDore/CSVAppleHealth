from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
import logging
from typing import Dict, Any, List, Optional
from health_metrics_sync import update_sheet, get_google_auth
from googleapiclient.discovery import build
import pandas as pd
from datetime import datetime
from pydantic import BaseModel

# Configure basic logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

app = FastAPI(title="Health Data API")

# Configure CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Restrict this in production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

class DataPoint(BaseModel):
    date: str
    qty: float
    source: Optional[str] = None
    # For heart rate specific fields
    Min: Optional[float] = None
    Max: Optional[float] = None
    Avg: Optional[float] = None
    # For sleep analysis specific fields
    inBedStart: Optional[str] = None
    inBedEnd: Optional[str] = None
    sleepStart: Optional[str] = None
    sleepEnd: Optional[str] = None
    rem: Optional[float] = None
    core: Optional[float] = None
    deep: Optional[float] = None
    awake: Optional[float] = None
    asleep: Optional[float] = None
    inBed: Optional[float] = None

class Metric(BaseModel):
    name: str
    units: Optional[str] = None
    data: List[DataPoint]

class HealthData(BaseModel):
    metrics: List[Metric]

class HealthDataWrapper(BaseModel):
    data: HealthData

def process_health_data(data: Dict[Any, Any]) -> pd.DataFrame:
    """Convert Health Auto Export JSON data to DataFrame."""
    # Validate input data using Pydantic
    health_data = HealthDataWrapper(**data)
    
    processed_data = []
    
    # Process metrics
    for metric in health_data.data.metrics:
        metric_name = metric.name
        # Convert snake_case to Title Case
        display_name = ' '.join(word.capitalize() for word in metric_name.split('_'))
        units = metric.units or ''
        
        for point in metric.data:
            base_data = {
                'Date': datetime.fromisoformat(point.date.replace(' +0100', '+01:00'))
            }
            
            # Handle special cases
            if metric_name == 'heart_rate':
                if point.Min is not None:
                    base_data[f'Heart Rate [Min] (bpm)'] = point.Min
                if point.Max is not None:
                    base_data[f'Heart Rate [Max] (bpm)'] = point.Max
                if point.Avg is not None:
                    base_data[f'Heart Rate [Avg] (bpm)'] = point.Avg
            elif metric_name == 'sleep_analysis':
                if point.core is not None:
                    base_data['Sleep Analysis [Core] (hr)'] = point.core
                if point.deep is not None:
                    base_data['Sleep Analysis [Deep] (hr)'] = point.deep
                if point.rem is not None:
                    base_data['Sleep Analysis [REM] (hr)'] = point.rem
                if point.awake is not None:
                    base_data['Sleep Analysis [Awake] (hr)'] = point.awake
                if point.asleep is not None:
                    base_data['Sleep Analysis [Asleep] (hr)'] = point.asleep
                if point.inBed is not None:
                    base_data['Sleep Analysis [In Bed] (hr)'] = point.inBed
            else:
                # Standard metrics
                column_name = f"{display_name} ({units})" if units else display_name
                base_data[column_name] = point.qty
            
            processed_data.append(base_data)
    
    # Convert to DataFrame
    df = pd.DataFrame(processed_data)
    
    # Sort by date and remove duplicates
    if not df.empty:
        df = df.sort_values('Date')
        df = df.loc[~df.index.duplicated(keep='first')]
    
    return df

@app.post("/data")
async def receive_health_data(data: Dict[Any, Any]):
    logger.info("Received health data")
    
    # Process the received data
    df = process_health_data(data)

    if df.empty:
        raise ValueError("No valid data received")
    
    # Get Google credentials
    creds = get_google_auth()
    
    # Create Google Sheets service
    sheets_service = build('sheets', 'v4', credentials=creds)
    
    # Update Google Sheet
    SPREADSHEET_ID = '1cNtmpindZrsDM98fdglMkMi5We_eRY9pyewOnfEm5gI'
    result = update_sheet(sheets_service, SPREADSHEET_ID, [df])
    
    logger.info("Data successfully processed and stored")
    return {
        "status": "success",
        "message": "Data processed and stored successfully",
        "rows_processed": len(df)
    }

@app.get("/health")
async def health_check():
    return {"status": "healthy"}