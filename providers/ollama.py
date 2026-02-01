"""Ollama (local model) LLM provider."""

from providers.base import LLMProvider


class OllamaProvider(LLMProvider):
    """Ollama provider for local models, using the OpenAI-compatible API."""

    def __init__(self, base_url: str = "http://localhost:11434", model: str = "llama3") -> None:
        self._base_url = base_url.rstrip("/")
        self._model_name = model
        self._client = None

    def _get_client(self):
        """Lazy-initialize via openai SDK pointing at Ollama."""
        if self._client is None:
            import openai
            self._client = openai.OpenAI(
                api_key="ollama",  # Ollama doesn't need a real key
                base_url=f"{self._base_url}/v1",
            )
        return self._client

    async def analyze(self, prompt: str, context: dict | None = None) -> str:
        """Analyze content using Ollama."""
        client = self._get_client()
        full_prompt = prompt
        if context:
            context_str = "\n".join(f"{k}: {v}" for k, v in context.items())
            full_prompt = f"{context_str}\n\n{prompt}"
        response = client.chat.completions.create(
            model=self._model_name,
            messages=[{"role": "user", "content": full_prompt}],
        )
        return response.choices[0].message.content or ""

    async def classify(self, text: str, categories: list[str]) -> str:
        """Classify text using Ollama."""
        client = self._get_client()
        prompt = (
            f"Classify the following text into exactly one of these categories: {', '.join(categories)}.\n"
            f"Respond with ONLY the category name, nothing else.\n\n"
            f"Text: {text}"
        )
        response = client.chat.completions.create(
            model=self._model_name,
            messages=[{"role": "user", "content": prompt}],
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
