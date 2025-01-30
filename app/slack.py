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

    def send_weight_analysis(self, weekly_chart_path, monthly_chart_path, 
                            macronutrients_week_path, macronutrients_month_path,
                            body_composition_week_path, body_composition_month_path,
                            channel):
        """Send weight analysis charts to Slack."""
        try:
            # Upload all charts
            weekly_chart = self.client.files_upload_v2(
                channel=channel,
                file=weekly_chart_path,
                title="Évolution du poids (7 jours)"
            )
            monthly_chart = self.client.files_upload_v2(
                channel=channel,
                file=monthly_chart_path,
                title="Évolution du poids (30 jours)"
            )
            macro_week = self.client.files_upload_v2(
                channel=channel,
                file=macronutrients_week_path,
                title="Macronutriments (7 jours)"
            )
            macro_month = self.client.files_upload_v2(
                channel=channel,
                file=macronutrients_month_path,
                title="Macronutriments (30 jours)"
            )
            body_comp_week = self.client.files_upload_v2(
                channel=channel,
                file=body_composition_week_path,
                title="Composition corporelle (7 jours)"
            )
            body_comp_month = self.client.files_upload_v2(
                channel=channel,
                file=body_composition_month_path,
                title="Composition corporelle (30 jours)"
            )
            
            # Send a message with all the charts
            self.client.chat_postMessage(
                channel=channel,
                text="Analyse du poids et de la composition corporelle mise à jour"
            )
            
        except Exception as e:
            print(f"Error sending charts to Slack: {e}")

    def list_channels(self):
        """List all channels the bot has access to."""
        try:
            response = self.client.conversations_list()
            for channel in response['channels']:
                print(f"Channel: {channel['name']}, ID: {channel['id']}")
        except SlackApiError as e:
            logger.error(f"Error listing channels: {e.response['error']}")
            raise
