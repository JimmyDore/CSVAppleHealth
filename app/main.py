import health_metrics_sync
import weight_analysis

def main():
    combined_health_data = health_metrics_sync.main()
    weight_analysis.main(combined_health_data)


if __name__ == '__main__':
    main()
