"""Ingredient normalization copied from the importer's clean.py."""

MAX_MINUTES = 24 * 60

KEEP = {"molasses", "grits", "swiss"}
IRREGULAR = {
    "leaves": "leaf",
    "halves": "half",
    "loaves": "loaf",
    "cookies": "cookie",
    "brownies": "brownie",
    "pies": "pie",
    "chilies": "chili",
}
ALIASES = {"garlic clove": "garlic", "all-purpose flour": "flour"}


def singular(word):
    """Return the singular form of an English ingredient word."""
    if word in IRREGULAR:
        return IRREGULAR[word]
    if word in KEEP or len(word) <= 3:
        return word
    if word.endswith("ies"):
        return word[:-3] + "y"
    if word.endswith(("oes", "ches", "shes", "sses")):
        return word[:-2]
    if word.endswith("s") and not word.endswith(("ss", "us", "is")):
        return word[:-1]
    return word


def normalize_ingredient(name):
    """Lowercase, tidy spaces, singularize and apply aliases."""
    words = name.lower().split()
    if not words:
        return ""
    words[-1] = singular(words[-1])
    text = " ".join(words)
    return ALIASES.get(text, text)


def normalize_list(names):
    """Normalize user input, removing empty entries and duplicates."""
    result = []
    for name in names:
        normalized = normalize_ingredient(name.strip(" .,;"))
        if normalized and normalized not in result:
            result.append(normalized)
    return result
