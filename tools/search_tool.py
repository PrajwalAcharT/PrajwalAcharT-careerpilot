from dotenv import load_dotenv
from langchain_core.tools import tool          # @tool turns a function into an agent tool
from langchain_tavily import TavilySearch      # official web-search API built for AI agents

load_dotenv()   # load TAVILY_API_KEY from .env

# Why Tavily (and not a free scraper)? It returns clean, ranked, up-to-date snippets that
# an LLM can use directly — far more accurate than raw HTML. Free tier: 1,000 searches/month.
_search = TavilySearch(max_results=2)   # only 2 results -> smaller requests (avoids 413)


# The @tool decorator registers this as a tool the LLM is allowed to call.
# The LLM reads the docstring to decide WHEN to use it, and picks its own query.
@tool
def web_search(query):
    """Search the web for recent, up-to-date information.

    Use this to research today's trending topics in a field, or recent news about a
    company, before writing emails or a post.

    Args:
        query: what to search for, e.g. 'latest machine learning trends 2026'
               or 'OpenAI recent news'

    Returns:
        A short block of text with the top result snippets.
    """
    results = _search.invoke({"query": query})   # returns a dict with a "results" list

    # Glue the top snippets into one readable string (each truncated to keep it small).
    snippets = []
    for item in results["results"]:
        snippets.append("- " + item["title"] + ": " + item["content"][:400])
    return "\n".join(snippets)
