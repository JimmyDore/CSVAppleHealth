from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    ENVIRONMENT: str = "local"

    # Slack Settings
    SLACK_BOT_TOKEN: str = ""
    SLACK_CHANNEL_ID: str = ""

    class Config:
        env_file = ".env"


settings = Settings()
