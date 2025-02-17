from fastapi.testclient import TestClient

API_KEY = "your-secret-api-key"

def test_create_metrics_success(client: TestClient):
    """Test successful creation of health metrics with real Apple Health data"""
    metrics_data = {
        "data": {
            "metrics": [
                {
                    "name": "apple_stand_time",
                    "units": "min",
                    "data": [
                        {
                            "source": "Apple\xa0Watch de Jimmy|iPhone de Jimmy",
                            "date": "2025-02-10 00:00:00 +0100",
                            "qty": 132
                        }
                    ]
                },
                {
                    "name": "heart_rate",
                    "units": "count/min",
                    "data": [
                        {
                            "Min": 36,
                            "Max": 176,
                            "Avg": 71.74578800227474,
                            "source": "Apple\xa0Watch de Jimmy",
                            "date": "2025-02-10 00:00:00 +0100"
                        }
                    ]
                },
                {
                    "name": "sleep_analysis",
                    "units": "hr",
                    "data": [
                        {
                            "sleepEnd": "2025-02-10 09:09:08 +0100",
                            "deep": 0.8416666666666666,
                            "asleep": 0,
                            "source": "iPhone de Jimmy|Apple\xa0Watch de Jimmy",
                            "core": 5.249999999999999,
                            "awake": 0.18333333333333332,
                            "inBedStart": "2025-02-09 23:23:17 +0100",
                            "rem": 2.041666666666667,
                            "inBedEnd": "2025-02-10 09:09:08 +0100",
                            "sleepStart": "2025-02-09 23:23:17 +0100",
                            "date": "2025-02-10 09:09:05 +0100",
                            "inBed": 8.737221483058399
                        }
                    ]
                }
            ]
        }
    }
    
    response = client.post(
        "/api/health/metrics",
        json=metrics_data,
        headers={"X-API-Key": API_KEY}
    )
    
    assert response.status_code == 201
    data = response.json()
    assert len(data) == 3
    
    # Verify stand time metric
    stand_metric = next(m for m in data if m["metric"] == "apple_stand_time")
    assert stand_metric["quantity"] == 132
    assert stand_metric["units"] == "min"
    
    # Verify heart rate metric
    heart_metric = next(m for m in data if m["metric"] == "heart_rate")
    assert heart_metric["quantity"] == 71.74578800227474
    assert heart_metric["units"] == "count/min"
    
    # Verify sleep metric
    sleep_metric = next(m for m in data if m["metric"] == "sleep_analysis")
    assert sleep_metric["quantity"] == 8.737221483058399
    assert sleep_metric["units"] == "hr"

def test_create_metrics_invalid_data(client: TestClient):
    """Test that invalid metrics data is skipped but request succeeds"""
    metrics_data = {
        "data": {
            "metrics": [
                {
                    "name": "apple_stand_time",
                    "units": "min",
                    "data": [
                        {
                            "date": "invalid-date",  # Invalid date format
                            "qty": "invalid"  # Invalid quantity
                        }
                    ]
                }
            ]
        }
    }
    
    response = client.post(
        "/api/health/metrics",
        json=metrics_data,
        headers={"X-API-Key": API_KEY}
    )
    
    # Should succeed but return empty array since no valid data was processed
    assert response.status_code == 201
    data = response.json()
    assert isinstance(data, list)
    assert len(data) == 0, "No metrics should be saved when data is invalid"

def test_create_metrics_unauthorized(client: TestClient):
    """Test rejection of requests without valid API key"""
    metrics_data = {
        "data": {
            "metrics": [
                {
                    "name": "step_count",
                    "units": "count",
                    "data": [
                        {
                            "date": "2025-02-10 00:00:00 +0100",
                            "qty": 5634,
                            "source": "Apple\xa0Watch de Jimmy|iPhone de Jimmy"
                        }
                    ]
                }
            ]
        }
    }
    
    response = client.post(
        "/api/health/metrics",
        json=metrics_data,
        headers={"X-API-Key": "invalid-key"}
    )
    
    assert response.status_code == 401

def test_create_metrics_update_existing(client: TestClient):
    """Test updating existing metrics"""
    metrics_data = {
        "data": {
            "metrics": [
                {
                    "name": "step_count",
                    "units": "count",
                    "data": [
                        {
                            "date": "2025-02-10 00:00:00 +0100",
                            "qty": 5634,
                            "source": "Apple\xa0Watch de Jimmy|iPhone de Jimmy"
                        }
                    ]
                }
            ]
        }
    }
    
    # First creation
    client.post(
        "/api/health/metrics",
        json=metrics_data,
        headers={"X-API-Key": API_KEY}
    )
    
    # Update with new quantity
    metrics_data["data"]["metrics"][0]["data"][0]["qty"] = 6000
    response = client.post(
        "/api/health/metrics",
        json=metrics_data,
        headers={"X-API-Key": API_KEY}
    )
    
    assert response.status_code == 201
    data = response.json()
    updated_metric = next(m for m in data if m["metric"] == "step_count")
    assert updated_metric["quantity"] == 6000