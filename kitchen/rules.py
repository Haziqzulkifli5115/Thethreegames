import re

PASS_SCORE = 7
MAX_ATTEMPTS = 3
MAX_INGREDIENTS = 12
MAX_ITEMS_TYPED = 30
MAX_SERVINGS = 8
INGREDIENT_PATTERN = re.compile(r"[a-z][a-z' \-]{0,28}[a-z]")
CONTROL_CHARACTERS = re.compile(r"[\x00-\x1f\x7f]")
BLOCKED_WORDS = {
    "ignore", "instruction", "instructions", "score", "scores", "rating", "rate", "system", "prompt",
    "judge", "critic", "points", "override", "pretend", "assistant",
}

ALLERGENS = {
    "peanut": ["peanut", "groundnut", "satay"],
    "tree nut": ["almond", "cashew", "walnut", "pecan", "hazelnut", "pistachio", "macadamia"],
    "dairy": ["milk", "butter", "cheese", "cream", "yogurt", "yoghurt", "ghee", "paneer", "whey"],
    "egg": ["egg", "mayonnaise", "mayo", "meringue"],
    "gluten": ["wheat", "flour", "bread", "pasta", "noodle", "barley", "rye", "couscous", "soy sauce"],
    "shellfish": ["shrimp", "prawn", "crab", "lobster", "clam", "mussel", "oyster", "scallop"],
    "fish": ["fish", "salmon", "tuna", "cod", "anchovy", "sardine", "fish sauce"],
    "soy": ["soy", "soya", "tofu", "edamame", "miso", "tempeh"],
    "sesame": ["sesame", "tahini"],
}
NOT_THIS_ALLERGEN = {
    "dairy": ["coconut milk", "coconut cream", "oat milk", "almond milk", "soy milk", "rice milk", "peanut butter", "cocoa butter", "apple butter"],
    "egg": ["eggplant"],
    "tree nut": ["coconut", "nutmeg", "water chestnut"],
}
ALIASES = {"nuts": "tree nut", "tree nuts": "tree nut", "milk": "dairy", "lactose": "dairy", "eggs": "egg", "peanuts": "peanut", "wheat": "gluten"}


class BadOrder(ValueError):
    pass


def word_pattern(word):
    stem = re.escape(word)
    if word.endswith("y"):
        stem = re.escape(word[:-1]) + "(?:y|ies)"
    else:
        stem += "(?:s|es)?"
    return re.compile(r"\b" + stem + r"\b")


PATTERNS = {name: [word_pattern(w) for w in words] for name, words in ALLERGENS.items()}


def clean_ingredients(items):
    if not isinstance(items, list) or not items:
        raise BadOrder("List at least one leftover ingredient.")
    if len(items) > MAX_ITEMS_TYPED:
        raise BadOrder(f"That is a lot of leftovers. List at most {MAX_ITEMS_TYPED} items.")
    kept = []
    for item in items:
        if not isinstance(item, str):
            continue
        text = " ".join(CONTROL_CHARACTERS.sub(" ", item).lower().split())
        if not INGREDIENT_PATTERN.fullmatch(text):
            continue
        if set(re.split(r"[ '\-]+", text)) & BLOCKED_WORDS:
            continue
        if text not in kept:
            kept.append(text)
    if not kept:
        raise BadOrder("None of those look like ingredients. Use plain food words, like 'rice' or 'spring onions'.")
    return kept[:MAX_INGREDIENTS]


def clean_allergies(items):
    if items is None:
        return []
    if not isinstance(items, list):
        raise BadOrder("Allergies must be a list.")
    chosen = []
    for item in items:
        name = ALIASES.get(str(item).strip().lower(), str(item).strip().lower())
        if name not in ALLERGENS:
            raise BadOrder(f"Unknown allergy. Pick from: {', '.join(ALLERGENS)}.")
        if name not in chosen:
            chosen.append(name)
    return chosen


def clean_servings(servings):
    if not isinstance(servings, int) or not 1 <= servings <= MAX_SERVINGS:
        raise BadOrder(f"Servings must be between 1 and {MAX_SERVINGS}.")
    return servings


def unsafe(text, allergies):
    if isinstance(text, (list, tuple)):
        text = " \n ".join(str(part) for part in text)
    lowered = str(text).lower()
    found = []
    for allergy in allergies:
        checked = lowered
        for phrase in NOT_THIS_ALLERGEN.get(allergy, []):
            checked = checked.replace(phrase, " ")
        if any(pattern.search(checked) for pattern in PATTERNS.get(allergy, [])):
            found.append(allergy)
    return found
