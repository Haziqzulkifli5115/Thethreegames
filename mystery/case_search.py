import re
from pathlib import Path

FILES = Path(__file__).parent / "data" / "case_files"
TOP_K = 3
STOP_WORDS = {
    "the", "and", "was", "were", "what", "when", "where", "who", "why", "how", "did", "does", "for",
    "with", "that", "this", "from", "about", "there", "their", "they", "his", "her", "him", "she",
    "are", "any", "you", "tell", "show", "file", "files", "case", "into", "have", "has", "had",
}
SYNONYMS = {
    "die": "death", "died": "death", "dead": "death", "dies": "death", "killed": "death", "murder": "death", "murdered": "death",
    "sleep": "sleeps", "slept": "sleeps", "bedroom": "room", "rooms": "room", "song": "music", "piece": "music",
    "weapon": "object", "hit": "blow", "struck": "blow", "locked": "lock", "key": "lock",
}
SUFFIXES = ("ing", "ed", "es", "s")
WORD = re.compile(r"[a-z0-9']+")


def stem(word):
    word = SYNONYMS.get(word, word)
    for suffix in SUFFIXES:
        if len(word) > len(suffix) + 3 and word.endswith(suffix):
            return word[: -len(suffix)]
    return word


def words(text):
    found = (w.strip("'") for w in WORD.findall(text.lower()))
    return {stem(w) for w in found if len(w) >= 3 and w not in STOP_WORDS}


def load_passages():
    passages = []
    for path in sorted(FILES.glob("*.md")):
        heading, body = path.stem, []
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.startswith("## "):
                if body:
                    passages.append({"source": path.name, "heading": heading, "text": " ".join(body).strip()})
                heading, body = line[3:].strip(), []
            elif line.startswith("# "):
                continue
            elif line.strip():
                body.append(line.strip())
        if body:
            passages.append({"source": path.name, "heading": heading, "text": " ".join(body).strip()})
    return passages


PASSAGES = load_passages()


def search(question, top_k=TOP_K):
    asked = words(question)
    scored = []
    for passage in PASSAGES:
        score = len(asked & words(passage["text"])) + 2 * len(asked & words(passage["heading"]))
        if score > 0:
            scored.append((score, passage))
    scored.sort(key=lambda item: item[0], reverse=True)
    return [passage for _, passage in scored[:top_k]]
