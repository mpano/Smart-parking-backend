from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import Field

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    SECRET_KEY: str = Field("dev-secret")
    ACCESS_TOKEN_EXPIRE_MINUTES: int = Field(60 * 24 * 30)  # 30 days MVP
    DATABASE_URL: str = Field("sqlite+aiosqlite:///./dev.db")
    BASE_URL: str = Field("http://localhost:8000")
    UPLOAD_DIR: str = Field("./uploads")
    DEFAULT_CURRENCY: str = Field("RWF")
    OCR_SPACE_API_KEY: str = Field("HelloWorld")

settings = Settings()
