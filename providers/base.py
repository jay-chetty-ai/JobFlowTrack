"""Abstract base class for LLM providers."""

from abc import ABC, abstractmethod


class LLMProvider(ABC):
    """Abstract LLM provider interface.

    All LLM providers must implement this interface so they can be
    swapped via the JOBFLOWTRACK_LLM_PROVIDER config without code changes.
    """

    @abstractmethod
    async def analyze(self, prompt: str, context: dict | None = None) -> str:
        """Analyze content with the LLM.

        Args:
            prompt: The main instruction/question.
            context: Optional dictionary of contextual data (JD, resume text, etc.)

        Returns:
            The LLM's response text.
        """
        ...

    @abstractmethod
    async def classify(self, text: str, categories: list[str]) -> str:
        """Classify text into one of the given categories.

        Args:
            text: The text to classify.
            categories: List of valid category labels.

        Returns:
            The chosen category label.
        """
        ...

    @abstractmethod
    def get_model_name(self) -> str:
        """Return the name of the model being used."""
        ...
