"""Anthropic Claude LLM provider."""

from providers.base import LLMProvider


class ClaudeProvider(LLMProvider):
    """Anthropic Claude provider using the anthropic SDK."""

    def __init__(self, api_key: str, model: str = "claude-sonnet-4-20250514") -> None:
        self._api_key = api_key
        self._model_name = model
        self._client = None

    def _get_client(self):
        """Lazy-initialize the Anthropic client."""
        if self._client is None:
            import anthropic
            self._client = anthropic.Anthropic(api_key=self._api_key)
        return self._client

    async def analyze(self, prompt: str, context: dict | None = None) -> str:
        """Analyze content using Claude."""
        client = self._get_client()
        full_prompt = prompt
        if context:
            context_str = "\n".join(f"{k}: {v}" for k, v in context.items())
            full_prompt = f"{context_str}\n\n{prompt}"
        message = client.messages.create(
            model=self._model_name,
            max_tokens=4096,
            messages=[{"role": "user", "content": full_prompt}],
        )
        return message.content[0].text

    async def classify(self, text: str, categories: list[str]) -> str:
        """Classify text using Claude."""
        client = self._get_client()
        prompt = (
            f"Classify the following text into exactly one of these categories: {', '.join(categories)}.\n"
            f"Respond with ONLY the category name, nothing else.\n\n"
            f"Text: {text}"
        )
        message = client.messages.create(
            model=self._model_name,
            max_tokens=100,
            messages=[{"role": "user", "content": prompt}],
        )
        result = message.content[0].text.strip()
        if result in categories:
            return result
        for cat in categories:
            if cat.lower() in result.lower():
                return cat
        return categories[-1]

    def get_model_name(self) -> str:
        return self._model_name
