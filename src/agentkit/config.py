from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file='.env', env_file_encoding='utf-8', extra='ignore', case_sensitive=False)

    database_url: str = 'postgresql+psycopg://agentkit:agentkit@localhost:5432/agentkit'
    atlassian_client_id: str = ''
    atlassian_client_secret: str = ''
    atlassian_redirect_uri: str = 'http://localhost:8000/auth/atlassian/callback'
    atlassian_scopes: str = (
        'read:jira-work write:jira-work read:jira-user '
        'read:confluence-content.all write:confluence-content read:confluence-space.summary '
        'read:space:confluence read:page:confluence write:page:confluence '
        'offline_access'
    )
    atlassian_site_url: str = ''
    atlassian_email: str = ''
    atlassian_api_token: str = ''
    
    groq_api_key: str = ''
    llm_model: str = 'openai/gpt-oss-120b'
    judge_llm_model: str = 'openai/gpt-oss-20b'
    llm_base_url: str = ''
    groq_models_doc_url: str = 'https://console.groq.com/docs/models.md'
    groq_prompt_caching_doc_url: str = 'https://console.groq.com/docs/prompt-caching.md'
    
    llm_pricing_ttl_seconds: int = 3600
    app_env: str = 'dev'
    token_encryption_key: str = ''
    
    oauth_state_ttl_seconds: int = 600
    auth_base_url: str = 'https://auth.atlassian.com'
    api_base_url: str = 'https://api.atlassian.com'
    
    plugins_dir: str = 'plugins'
    pii_enabled: bool = True
    pii_use_presidio: bool = False
    
    ollama_base_url: str = 'http://localhost:11434'
    rag_embed_model: str = 'nomic-embed-text'
    rag_embed_dim: int = 768
    rag_chunk_size: int = 800
    rag_chunk_overlap: int = 120
    rag_top_k: int = 5
    rag_allow_hash_fallback: bool = False

    # Human-in-the-loop
    hitl_enabled: bool = True
    hitl_ttl_seconds: int = 900

    # Webhooks
    webhook_secret: str = ''
    webhook_signature_header: str = 'x-atlassian-webhook-signature'
    webhook_require_timestamp: bool = False
    webhook_timestamp_tolerance_s: int = 300
    webhook_trigger_agent: bool = False

@lru_cache()
def get_settings() -> Settings:
    return Settings()