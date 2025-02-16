from datetime import datetime
from typing import List, Optional, Dict, Any, Union
from uuid import UUID
from pydantic import BaseModel, Field, field_validator, model_validator
from decimal import Decimal

class BaseMetricDataPoint(BaseModel):
    date: str
    source: Optional[str] = None

    @model_validator(mode='before')
    @classmethod
    def convert_data(cls, data: Any) -> Any:
        if isinstance(data, dict):
            if 'qty' in data and isinstance(data['qty'], str):
                data['qty'] = float(data['qty'])
            if 'Avg' in data and isinstance(data['Avg'], str):
                data['Avg'] = float(data['Avg'])
            for key in ['awake', 'core', 'deep', 'inBed', 'rem']:
                if key in data and isinstance(data[key], str):
                    data[key] = float(data[key])
        return data

class SimpleMetricDataPoint(BaseMetricDataPoint):
    qty: Union[float, int]

class HeartRateDataPoint(BaseMetricDataPoint):
    Avg: float
    Min: int
    Max: int

class SleepDataPoint(BaseMetricDataPoint):
    asleep: Union[int, float]
    awake: float
    core: float
    deep: float
    inBed: float
    inBedEnd: str
    inBedStart: str
    rem: float
    sleepEnd: str
    sleepStart: str

class MetricData(BaseModel):
    name: str
    units: str
    data: List[Dict[str, Any]]

    @model_validator(mode='after')
    def validate_data_points(self) -> 'MetricData':
        metric_name = self.name.lower()
        validated_data = []
        
        for point in self.data:
            try:
                if 'heart_rate' in metric_name:
                    validated_data.append(HeartRateDataPoint(**point))
                elif 'sleep' in metric_name:
                    validated_data.append(SleepDataPoint(**point))
                else:
                    validated_data.append(SimpleMetricDataPoint(**point))
            except Exception as e:
                # Si la validation échoue, on continue avec le point suivant
                continue
                
        self.data = validated_data
        return self

class HealthMetricsInput(BaseModel):
    data: Dict[str, List[MetricData]] = Field(..., description="Metrics data grouped by category")

    @field_validator('data')
    def validate_metrics_structure(cls, v):
        if 'metrics' not in v:
            raise ValueError('Data must contain a "metrics" key')
        return v

class HealthMetricResponse(BaseModel):
    id: UUID
    user_id: UUID
    metric: str
    quantity: float
    units: str
    date: datetime
    source: Optional[str] = None

    class Config:
        from_attributes = True

class HealthMetricCreate(BaseModel):
    metric: str = Field(..., description="Type of health metric (e.g., 'Step Count', 'Heart Rate')")
    quantity: float = Field(..., description="Value of the metric")
    units: str = Field(..., description="Units of measurement (e.g., 'steps', 'bpm')")
    date: datetime = Field(..., description="Date of the measurement")

class HealthMetricsCreate(BaseModel):
    metrics: List[HealthMetricCreate] 