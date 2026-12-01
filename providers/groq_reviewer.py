from providers.openai_compatible import OpenAICompatibleReviewer


class GroqReviewer(OpenAICompatibleReviewer):
    """AI code reviewer backed by the Groq Chat Completions API."""

    provider_name = "groq"
    display_name = "Groq"
    base_url = "https://api.groq.com/openai/v1"
    model_env_vars = ("GROQ_MODEL",)
    api_key_env_vars = ("GROQ_API_KEY",)
