from langchain_groq import ChatGroq
from langchain_google_genai import ChatGoogleGenerativeAI
from core.config import settings
import logging

logger = logging.getLogger(__name__)

def get_llm(max_tokens: int = None):
    """
    Returns an LLM runner configured with automatic fallback from Groq to Gemini.
    Uses Groq llama-3.3-70b-versatile as primary and Gemini 1.5 Flash as fallback.
    """
    # 1. Initialize primary LLM (Groq)
    primary_kwargs = {
        "api_key": settings.GROQ_API_KEY,
        "model": "llama-3.3-70b-versatile",
    }
    if max_tokens is not None:
        primary_kwargs["max_tokens"] = max_tokens
        
    primary_llm = ChatGroq(**primary_kwargs)

    # 2. Initialize fallback LLM (Gemini) if key exists
    if settings.GOOGLE_GEMINI_API_KEY:
        fallback_kwargs = {
            "google_api_key": settings.GOOGLE_GEMINI_API_KEY,
            "model": "gemini-1.5-flash",
        }
        if max_tokens is not None:
            fallback_kwargs["max_output_tokens"] = max_tokens
            
        fallback_llm = ChatGoogleGenerativeAI(**fallback_kwargs)
        
        # Attach the fallback to the primary LLM
        # This will automatically catch RateLimitError, APIError etc.
        # and retry with Gemini
        logger.info("LLM initialized with Groq -> Gemini fallback.")
        return primary_llm.with_fallbacks([fallback_llm])
        
    logger.warning("Google Gemini API Key not set. Running without fallback LLM.")
    return primary_llm
