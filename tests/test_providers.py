"""Tests for LLM provider abstraction layer."""

import os
import pytest
from unittest.mock import patch, MagicMock

from providers.base import LLMProvider
from providers.gemini import GeminiProvider
from providers.claude import ClaudeProvider
from providers.openai import OpenAIProvider
from providers.ollama import OllamaProvider
from providers.factory import get_provider


class TestLLMProviderABC:
    """Test the abstract base class contract."""

    def test_cannot_instantiate_abc(self) -> None:
        with pytest.raises(TypeError):
            LLMProvider()

    def test_concrete_class_must_implement_methods(self) -> None:
        class IncompleteProvider(LLMProvider):
            pass

        with pytest.raises(TypeError):
            IncompleteProvider()


class TestGeminiProvider:
    """Tests for GeminiProvider."""

    def test_init(self) -> None:
        p = GeminiProvider(api_key="test-key", model="gemini-2.0-flash")
        assert p.get_model_name() == "gemini-2.0-flash"
        assert isinstance(p, LLMProvider)

    def test_default_model(self) -> None:
        p = GeminiProvider(api_key="test-key")
        assert p.get_model_name() == "gemini-2.0-flash"


class TestClaudeProvider:
    """Tests for ClaudeProvider."""

    def test_init(self) -> None:
        p = ClaudeProvider(api_key="test-key", model="claude-sonnet-4-20250514")
        assert p.get_model_name() == "claude-sonnet-4-20250514"
        assert isinstance(p, LLMProvider)

    def test_default_model(self) -> None:
        p = ClaudeProvider(api_key="test-key")
        assert "claude" in p.get_model_name()


class TestOpenAIProvider:
    """Tests for OpenAIProvider."""

    def test_init(self) -> None:
        p = OpenAIProvider(api_key="test-key", model="gpt-4o")
        assert p.get_model_name() == "gpt-4o"
        assert isinstance(p, LLMProvider)

    def test_custom_base_url(self) -> None:
        p = OpenAIProvider(api_key="key", model="gpt-4o", base_url="https://custom.api.com")
        assert p._base_url == "https://custom.api.com"


class TestOllamaProvider:
    """Tests for OllamaProvider."""

    def test_init(self) -> None:
        p = OllamaProvider(base_url="http://localhost:11434", model="llama3")
        assert p.get_model_name() == "llama3"
        assert isinstance(p, LLMProvider)

    def test_default_values(self) -> None:
        p = OllamaProvider()
        assert p.get_model_name() == "llama3"
        assert "localhost" in p._base_url


class TestProviderFactory:
    """Tests for the provider factory."""

    @patch("providers.factory.get_settings")
    def test_factory_gemini(self, mock_settings) -> None:
        mock_settings.return_value = MagicMock(
            llm_provider="gemini",
            llm_model="gemini-2.0-flash",
            gemini_api_key="test-key",
        )
        provider = get_provider()
        assert isinstance(provider, GeminiProvider)

    @patch("providers.factory.get_settings")
    def test_factory_claude(self, mock_settings) -> None:
        mock_settings.return_value = MagicMock(
            llm_provider="claude",
            llm_model="claude-sonnet-4-20250514",
            anthropic_api_key="test-key",
        )
        provider = get_provider()
        assert isinstance(provider, ClaudeProvider)

    @patch("providers.factory.get_settings")
    def test_factory_openai(self, mock_settings) -> None:
        mock_settings.return_value = MagicMock(
            llm_provider="openai",
            llm_model="gpt-4o",
            openai_api_key="test-key",
        )
        provider = get_provider()
        assert isinstance(provider, OpenAIProvider)

    @patch("providers.factory.get_settings")
    def test_factory_ollama(self, mock_settings) -> None:
        mock_settings.return_value = MagicMock(
            llm_provider="ollama",
            llm_model="llama3",
            ollama_base_url="http://localhost:11434",
        )
        provider = get_provider()
        assert isinstance(provider, OllamaProvider)

    @patch("providers.factory.get_settings")
    def test_factory_invalid_provider(self, mock_settings) -> None:
        mock_settings.return_value = MagicMock(
            llm_provider="invalid_provider",
            llm_model="test",
        )
        with pytest.raises(ValueError, match="Unknown LLM provider"):
            get_provider()
