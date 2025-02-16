# CSVAppleHealth

A Python application that analyzes Apple Health data from CSV files and can send notifications to Slack about health metrics and insights.

## Prerequisites

- Python 3.8 or higher
- Apple Health data exported as CSV files
- Google Cloud account (for authentication)
- Slack workspace with permission to create apps

## Setup

### 1. Apple Health Data Export

1. App AutoExport in apple store

### 2. Google Cloud Setup

1. Create a new project in Google Cloud Console
2. Enable necessary APIs for your project (Drive and Sheets)
3. Create a service account and download the JSON credentials
4. Rename the credentials file to `credentials.json` and place it in the project root

### 3. Slack Setup

1. Create a new Slack app at api.slack.com/apps
2. Add the following OAuth scopes:
   - chat:write
   - channels:read
3. Install the app to your workspace
4. Copy the Bot User OAuth Token
5. Copy the Channel ID

### 4. Environment Variables

Create a .env file in the project root with the following variables:

SLACK_BOT_TOKEN=your_slack_bot_token
SLACK_CHANNEL_ID=your_channel_id
GOOGLE_APPLICATION_CREDENTIALS=path_to_google_credentials.json

### 5. Installation

1. Clone the repository:
git clone https://github.com/yourusername/CSVAppleHealth.git
cd CSVAppleHealth

2. Create and activate a virtual environment:
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

3. Install dependencies:
pip install -r requirements.txt

## Usage

Run the main application:

python -m app.main

This will:
- Load your Apple Health data
- Analyze health metrics
- Send insights to your configured Slack channel

## Project Structure

CSVAppleHealth/
├── app/
│   ├── __init__.py
│   ├── main.py
│   ├── health_metrics_sync.py
│   ├── slack.py
│   └── weight_analysis.py
├── data/
│   └── your_health_data.csv
├── .env
├── requirements.txt
└── README.md

## Contributing

1. Fork the repository
2. Create a new branch for your feature
3. Submit a pull request

## License

This project is licensed under the MIT License - see the LICENSE file for details.
