"""Google Gemini LLM provider."""

import logging

from providers.base import LLMProvider

logger = logging.getLogger("jobflowtrack.providers.gemini")


class GeminiProvider(LLMProvider):
    """Google Gemini provider using google-generativeai SDK."""

    def __init__(self, api_key: str, model: str = "gemini-2.0-flash") -> None:
        self._api_key = api_key
        self._model_name = model
        self._client = None

    def _get_client(self):
        """Lazy-initialize the Gemini client."""
        if self._client is None:
            import google.generativeai as genai
            genai.configure(api_key=self._api_key)
            self._client = genai.GenerativeModel(self._model_name)
            logger.info(f"Gemini client initialized with model: {self._model_name}")
        return self._client

    async def analyze(self, prompt: str, context: dict | None = None) -> str:
        """Analyze content using Gemini."""
        logger.debug(f"Gemini analyze request (prompt length: {len(prompt)})")
        client = self._get_client()
        full_prompt = prompt
        if context:
            context_str = "\n".join(f"{k}: {v}" for k, v in context.items())
            full_prompt = f"{context_str}\n\n{prompt}"
        response = client.generate_content(full_prompt)
        logger.debug(f"Gemini analyze response length: {len(response.text)}")
        return response.text

    async def classify(self, text: str, categories: list[str]) -> str:
        """Classify text using Gemini."""
        logger.debug(f"Gemini classify request ({len(categories)} categories)")
        client = self._get_client()
        prompt = (
            f"Classify the following text into exactly one of these categories: {', '.join(categories)}.\n"
            f"Respond with ONLY the category name, nothing else.\n\n"
            f"Text: {text}"
        )
        response = client.generate_content(prompt)
        result = response.text.strip()
        # Validate against allowed categories
        if result in categories:
            return result
        # Fuzzy match: find closest
        for cat in categories:
            if cat.lower() in result.lower():
                return cat
        return categories[-1]  # fallback to last (usually 'unknown' or 'other')

    def get_model_name(self) -> str:
        return self._model_name
