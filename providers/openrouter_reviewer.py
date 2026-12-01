from providers.openai_compatible import OpenAICompatibleReviewer


class OpenRouterReviewer(OpenAICompatibleReviewer):
    """AI code reviewer backed by the OpenRouter Chat Completions API."""

    provider_name = "openrouter"
    display_name = "OpenRouter"
    base_url = "https://openrouter.ai/api/v1"
    model_env_vars = ("OPENROUTER_MODEL", "OPENRouter_MODEL")
    api_key_env_vars = ("OPENROUTER_API_KEY", "openrouter.ai_API_KEY")
