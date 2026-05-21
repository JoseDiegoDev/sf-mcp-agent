from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    sf_instance_url: str
    sf_client_id: str
    sf_mcp_base_url: str
    openai_api_key: str

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8", "extra": "ignore"}


settings = Settings()
