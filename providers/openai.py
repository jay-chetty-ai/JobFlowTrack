"""OpenAI / OpenAI-compatible LLM provider."""

from providers.base import LLMProvider


class OpenAIProvider(LLMProvider):
    """OpenAI provider using the openai SDK."""

    def __init__(self, api_key: str, model: str = "gpt-4o", base_url: str | None = None) -> None:
        self._api_key = api_key
        self._model_name = model
        self._base_url = base_url
        self._client = None

    def _get_client(self):
        """Lazy-initialize the OpenAI client."""
        if self._client is None:
            import openai
            kwargs: dict = {"api_key": self._api_key}
            if self._base_url:
                kwargs["base_url"] = self._base_url
            self._client = openai.OpenAI(**kwargs)
        return self._client

    async def analyze(self, prompt: str, context: dict | None = None) -> str:
        """Analyze content using OpenAI."""
        client = self._get_client()
        full_prompt = prompt
        if context:
            context_str = "\n".join(f"{k}: {v}" for k, v in context.items())
            full_prompt = f"{context_str}\n\n{prompt}"
        response = client.chat.completions.create(
            model=self._model_name,
            messages=[{"role": "user", "content": full_prompt}],
            max_tokens=4096,
        )
        return response.choices[0].message.content or ""

    async def classify(self, text: str, categories: list[str]) -> str:
        """Classify text using OpenAI."""
        client = self._get_client()
        prompt = (
            f"Classify the following text into exactly one of these categories: {', '.join(categories)}.\n"
            f"Respond with ONLY the category name, nothing else.\n\n"
            f"Text: {text}"
        )
        response = client.chat.completions.create(
            model=self._model_name,
            messages=[{"role": "user", "content": prompt}],
            max_tokens=100,
        )
        result = (response.choices[0].message.content or "").strip()
        if result in categories:
            return result
        for cat in categories:
            if cat.lower() in result.lower():
                return cat
        return categories[-1]

    def get_model_name(self) -> str:
        return self._model_name
