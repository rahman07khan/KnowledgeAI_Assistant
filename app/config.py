from pydantic_settings import BaseSettings, SettingsConfigDict
class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file='.env', extra='ignore')
    database_url: str = 'postgresql+asyncpg://rag:rag@localhost:5432/rag_database'
    sync_database_url: str = 'postgresql+psycopg://rag:rag@localhost:5432/rag_database'
    broker_url: str = 'amqp://rag:rag@localhost:5672//'
    jwt_secret: str = 'local-development-only-change-this-secret'
    google_api_key: str = ''
    embedding_model: str = 'models/gemini-embedding-001'
    generation_model: str = 'gemini-3.5-flash-lite'
    storage_dir: str = './uploads'
    max_upload_bytes: int = 20 * 1024 * 1024
    similarity_threshold: float = 0.45
settings = Settings()
