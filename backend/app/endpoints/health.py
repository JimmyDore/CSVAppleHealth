from datetime import datetime
from typing import List, Dict, Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Security
from fastapi.security import APIKeyHeader
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

from app.db.session import get_db
from app.db.models import HealthMetric
from app.schemas.health import HealthMetricResponse, HealthMetricsInput, SimpleMetricDataPoint, HeartRateDataPoint, SleepDataPoint

router = APIRouter()

# Hardcoded API key and user_id for now
API_KEY = "your-secret-api-key"
FIXED_USER_ID = UUID("a3ded56b-a4c6-49ef-8953-b8f1b0648145")

api_key_header = APIKeyHeader(name="X-API-Key")

def verify_api_key(api_key: str = Security(api_key_header)):
    if api_key != API_KEY:
        raise HTTPException(
            status_code=401,
            detail="Invalid API key"
        )
    return api_key

@router.post("/metrics", 
    response_model=List[HealthMetricResponse], 
    status_code=201,
    summary="Create new health metrics"
)
def create_metrics(
    metrics: HealthMetricsInput,
    db: Session = Depends(get_db),
    api_key: str = Depends(verify_api_key)
):
    """Create new health metrics from Apple Health data"""
    db_metrics = []
    
    metrics_data = metrics.data['metrics']
    
    for metric_group in metrics_data:
        metric_name = metric_group.name
        units = metric_group.units
        
        for point in metric_group.data:
            try:
                date_obj = datetime.strptime(point.date, '%Y-%m-%d %H:%M:%S %z')
            except (ValueError, TypeError):
                continue

            # Determine quantity based on data type
            if isinstance(point, SimpleMetricDataPoint):
                quantity = point.qty
            elif isinstance(point, HeartRateDataPoint):
                quantity = float(point.Avg)
            elif isinstance(point, SleepDataPoint):
                quantity = float(point.inBed)
            else:
                continue
                
            try:
                existing_metric = db.query(HealthMetric).filter(
                    HealthMetric.user_id == FIXED_USER_ID,
                    HealthMetric.date == date_obj.date(),
                    HealthMetric.metric == metric_name
                ).first()
                
                if existing_metric:
                    existing_metric.quantity = quantity
                    existing_metric.units = units
                    existing_metric.source = point.source
                    db_metrics.append(existing_metric)
                else:
                    new_metric = HealthMetric(
                        user_id=FIXED_USER_ID,
                        metric=metric_name,
                        quantity=quantity,
                        units=units,
                        date=date_obj.date(),
                        source=point.source
                    )
                    db.add(new_metric)
                    db_metrics.append(new_metric)
                
                # Commit after each metric to avoid bulk insert issues
                db.commit()
                
            except IntegrityError:
                db.rollback()
                # Skip duplicates silently
                continue

    # Refresh all metrics to get their complete data
    for metric in db_metrics:
        db.refresh(metric)
    return db_metrics