import sys
from importlib.metadata import version
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "shared"))

print("Python", sys.version.split()[0])
for pkg in ["langgraph", "langchain", "langchain-core", "langgraph-checkpoint-sqlite", "fastapi"]:
    print(f"{pkg:28} {version(pkg)}")

from langgraph.graph import StateGraph
from langgraph.types import interrupt
from langgraph.checkpoint.sqlite import SqliteSaver
from arcade import is_fake, llm_settings

print("\nImports OK. Provider:", "fake" if is_fake() else llm_settings()["LLM_MODEL"])

if "--real" in sys.argv:
    s = llm_settings()
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from llm import get_llm
    llm = get_llm("interrogate")
    reply = llm.invoke("Reply with the single word: ready")
    print("Model says:", reply.content)
    print("Tokens:", reply.usage_metadata)
