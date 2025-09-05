import time
from slack_sdk import WebClient
from slack_sdk.errors import SlackApiError
import os
import logging
import requests
from app.core.config import settings

logger = logging.getLogger(__name__)

class SlackNotifier:
    def __init__(self, token=None):
        """Initialize Slack client with bot token.
        
        Args:
            token: Slack bot token. If None, will try to get from SLACK_BOT_TOKEN env variable
        """
        self.token = token or settings.SLACK_BOT_TOKEN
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

    def send_weight_analysis(self, 
                            weight_nutrition_dashboard_path, 
                            cardio_dashboard_path,
                            channel
                            ):
        """Send weight analysis charts to Slack."""
        try:
            # Send initial message
            self.client.chat_postMessage(
                channel=channel,
                text="📊 *Mise à jour des analyses de santé*"
            )

            self.upload_file(
                file_path=weight_nutrition_dashboard_path,
                channels=channel,
                initial_comment="⚖️ *Poids et Nutrition (30 jours)*\n\n"
                              "• 📈 Évolution du poids\n"
                              "• 🥑 Distribution des macronutriments\n"
                              "• 🔥 Bilan calorique quotidien"
            )

            time.sleep(3)

            self.upload_file(
                file_path=cardio_dashboard_path,
                channels=channel,
                initial_comment="❤️ *Santé Cardiovasculaire (30 jours)*\n\n"
                              "• 💗 Fréquence cardiaque au repos et VO2 Max\n"
                              "• ⏱️ Durée et intensité des exercices\n"
                              "• 📉 Récupération cardiaque"
            )

        except Exception as e:
            logger.error(f"Error sending charts to Slack: {str(e)}")
            raise

    def send_error_message(self, error_message, channel):
        """Send an error message to Slack."""
        try:
            self.client.chat_postMessage(
                channel=channel,
                text=f"❌ *Erreur* : {error_message}"
            )
        except Exception as e:
            logger.error(f"Error sending error message to Slack: {str(e)}")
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
