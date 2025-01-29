from slack_sdk import WebClient
from slack_sdk.errors import SlackApiError
import os
import logging
import requests

logger = logging.getLogger(__name__)

class SlackNotifier:
    def __init__(self, token=None):
        """Initialize Slack client with bot token.
        
        Args:
            token: Slack bot token. If None, will try to get from SLACK_BOT_TOKEN env variable
        """
        self.token = token or os.environ.get('SLACK_BOT_TOKEN')
        if not self.token:
            raise ValueError("Slack bot token is required. Set SLACK_BOT_TOKEN environment variable or pass token to constructor.")
        
        self.client = WebClient(token=self.token)

    def upload_file(self, file_path, initial_comment=None, channels=None):
        """Upload a file to Slack using the new external upload API.
        
        Args:
            file_path: Path to the file to upload
            initial_comment: Optional message to accompany the file
            channels: String or list of channel IDs to share the file to
        
        Returns:
            The response from the Slack API
        """
        try:
            # Get file size
            file_size = os.path.getsize(file_path)
            file_name = os.path.basename(file_path)
            
            # Step 1: Get upload URL
            upload_response = self.client.files_getUploadURLExternal(
                filename=file_name,
                length=file_size
            )
            
            if not upload_response["ok"]:
                raise SlackApiError("Failed to get upload URL", upload_response)
            
            upload_url = upload_response["upload_url"]
            file_id = upload_response["file_id"]
            
            # Step 2: Upload file to URL using requests instead of client.session
            with open(file_path, 'rb') as file:
                files = {'file': (file_name, file, 'application/octet-stream')}
                headers = {
                    'Authorization': f'Bearer {self.token}'
                }
                upload_result = requests.post(url=upload_url, files=files, headers=headers)
                
            if not upload_result.ok:
                raise SlackApiError("Failed to upload file", upload_result.json())
            
            # Step 3: Complete upload
            # Convert single channel to list
            if isinstance(channels, str):
                channels = [channels]
            
            # Join channels with commas if provided
            channels_str = ','.join(channels) if channels else None
            
            complete_response = self.client.files_completeUploadExternal(
                files=[{"id": file_id, "title": file_name}],
                channel_id=channels_str,
                initial_comment=initial_comment
            )
            
            if not complete_response["ok"]:
                raise SlackApiError("Failed to complete upload", complete_response)
            
            return complete_response
            
        except SlackApiError as e:
            logger.error(f"Error uploading file to Slack: {str(e)}")
            raise
        except Exception as e:
            logger.error(f"Unexpected error uploading file to Slack: {str(e)}")
            raise

    def join_channel(self, channel_id):
        """Join a channel if not already in it.
        
        Args:
            channel_id: The ID of the channel to join
        """
        try:
            self.client.conversations_join(channel=channel_id)
            logger.info(f"Successfully joined channel {channel_id}")
        except SlackApiError as e:
            logger.error(f"Error joining channel: {e.response['error']}")
            raise

    def send_weight_analysis(self, weekly_chart_path, monthly_chart_path, channel):
        """Send weight analysis charts to Slack channel.
        
        Args:
            weekly_chart_path: Path to the weekly chart image
            monthly_chart_path: Path to the monthly chart image
            channel: Channel ID to send the message to
        """
        try:
            # First try to join the channel
            self.join_channel(channel)
            
            # Then proceed with uploads
            weekly_upload = self.upload_file(
                weekly_chart_path,
                initial_comment="Analyse du poids - 7 derniers jours",
                channels=channel
            )
            
            monthly_upload = self.upload_file(
                monthly_chart_path,
                initial_comment="Analyse du poids - 30 derniers jours",
                channels=channel
            )

            # Send a message summarizing the analysis
            self.client.chat_postMessage(
                channel=channel,
                text=":chart_with_upwards_trend: *Analyse de l'évolution du poids*\n"
                     "Voici les graphiques montrant l'évolution de votre poids :\n"
                     "• Vue sur 7 jours\n"
                     "• Vue sur 30 jours\n"
                     "\nLes zones grisées représentent les weekends."
            )

        except SlackApiError as e:
            logger.error(f"Error sending weight analysis to Slack: {e.response['error']}")
            raise

    def list_channels(self):
        """List all channels the bot has access to."""
        try:
            response = self.client.conversations_list()
            for channel in response['channels']:
                print(f"Channel: {channel['name']}, ID: {channel['id']}")
        except SlackApiError as e:
            logger.error(f"Error listing channels: {e.response['error']}")
            raise
