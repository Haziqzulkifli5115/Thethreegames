import sys
from importlib.metadata import version
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "shared"))

print("Python", sys.version.split()[0])
for pkg in ["langgraph", "langchain-core", "langchain-openai", "langgraph-checkpoint-sqlite", "fastapi", "openai"]:
    print(f"{pkg:28} {version(pkg)}")

from langgraph.graph import StateGraph
from langgraph.types import interrupt
from langgraph.checkpoint.sqlite import SqliteSaver
from langchain_openai import ChatOpenAI
from arcade import is_fake, llm_settings

print("\nImports OK. Provider:", "fake" if is_fake() else llm_settings()["LLM_MODEL"])

if "--real" in sys.argv:
    s = llm_settings()
    llm = ChatOpenAI(model=s["LLM_MODEL"], api_key=s["LLM_API_KEY"], timeout=30)
    reply = llm.invoke("Reply with the single word: ready")
    print("Model says:", reply.content)
    print("Tokens:", reply.usage_metadata)
