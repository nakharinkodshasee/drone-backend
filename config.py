from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    llm_base_url: str
    llm_api_key: str
    llm_model: str
    database_url: str
    # ที่อยู่ของบริการแปลงข้อความเป็นเสียง (docker-compose ตั้งทับให้เป็น http://tts:8001)
    tts_url: str = "http://127.0.0.1:8001"

    class Config:
        env_file = ".env"


settings = Settings()
