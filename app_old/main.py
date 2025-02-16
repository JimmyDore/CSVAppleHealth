import sys
import health_metrics_sync
import weight_analysis
import uvicorn
from api import app

def run_analysis():
    combined_health_data = health_metrics_sync.main()
    weight_analysis.main(combined_health_data)

def run_api():
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=8000,
        reload=True,
        reload_dirs=["app"]
    )

if __name__ == '__main__':
    if len(sys.argv) > 1 and sys.argv[1] == "api":
        run_api()
    else:
        run_analysis()
