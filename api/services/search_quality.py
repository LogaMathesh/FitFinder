"""Keeps idea-search results relevant: the right gender and no repeats.

Gender
    The target gender comes from the idea itself when it names one ("for my
    wife", "men's kurta"), otherwise from the profile's "Shopping for" field.
    It steers the shopping query and filters out products made for another
    gender. "Unisex" or an unknown gender leaves results unfiltered.

Repeats
    Google Shopping lists the same product from several sellers, and colour
    or size variants with near-identical titles. Each result gets a "family
    key" (its title without colours, sizes, sellers or punctuation); only one
    product per family, product id or image is kept. Families shown in the
    user's recent searches are remembered so later searches can rank them
    lower instead of showing them again.
"""
import re

COLOR_KEYWORDS = {
    "black", "white", "blue", "navy", "green", "red", "maroon", "pink",
    "purple", "lavender", "yellow", "orange", "brown", "beige", "cream",
    "grey", "gray", "silver", "gold", "emerald", "olive", "teal", "tan",
    "khaki", "burgundy", "coral", "ivory", "pastel", "monochrome"
}

MALE = "male"
FEMALE = "female"

PROFILE_GENDERS = {"male": MALE, "men": MALE, "menswear": MALE,
                   "female": FEMALE, "women": FEMALE, "womenswear": FEMALE}

# Words in the user's idea that say who the outfit is for.
# "man"/"woman" alone are left out: "Spider-Man" or "Wonder Woman" name a
# character, not who the outfit is for.
IDEA_MALE_WORDS = {
    "men", "mens", "mans", "male", "boy", "boys", "guy", "guys", "gents", "gentleman",
    "gentlemen", "husband", "boyfriend", "father", "dad", "brother", "son", "groom",
    "groomsman", "groomsmen", "menswear",
}
IDEA_FEMALE_WORDS = {
    "women", "womens", "womans", "female", "girl", "girls", "lady", "ladies", "wife",
    "girlfriend", "mother", "mom", "mum", "sister", "daughter", "bride", "bridesmaid",
    "bridal", "womenswear",
}

# Words in a product title that mark it as made for one gender.
TITLE_MALE_WORDS = {"men", "mens", "mans", "male", "boy", "boys", "gents", "gentlemen", "menswear"}
TITLE_FEMALE_WORDS = {"women", "womens", "womans", "female", "girl", "girls", "lady", "ladies",
                      "womenswear", "maternity"}

# Garments that are (in this catalogue) only sold for one gender.
FEMALE_ONLY_GARMENTS = {
    "dress", "dresses", "sundress", "gown", "saree", "sari", "lehenga", "skirt", "kurti",
    "heels", "stilettos", "blouse", "bra", "bralette", "camisole", "leggings", "jumpsuit",
    "anarkali", "salwar", "dupatta", "romper", "bodycon", "crop",
}
MALE_ONLY_GARMENTS = {"sherwani", "nehru", "bandhgala", "dhoti", "lungi", "boxers"}

# Noise removed from titles before comparing them.
SIZE_WORDS = {"xs", "s", "m", "l", "xl", "xxl", "xxxl", "2xl", "3xl", "4xl", "5xl",
              "small", "medium", "large", "size", "sizes", "free", "plus"}
FILLER_WORDS = {"for", "with", "and", "the", "a", "an", "of", "in", "by", "pack", "set",
                "new", "latest", "stylish", "trendy", "fashion", "fashionable", "buy",
                "online", "best", "premium", "pcs", "pc", "combo"}

# How many earlier searches count as "recently shown".
RECENT_SEARCHES = 5
MAX_REMEMBERED_PER_SEARCH = 16


def _tokens(text):
    # "men's" becomes "mens" (not "men" + "s"), which the word sets cover;
    # other possessives lose the "'s" ("wife's" -> "wife").
    text = (text or "").lower().replace("’", "'")
    text = re.sub(r"\b(men|women|man|woman)'s\b", r"\1s", text)
    text = re.sub(r"'s\b", "", text).replace("'", "")
    return re.findall(r"[a-z0-9]+", text)


def normalize_profile_gender(value):
    return PROFILE_GENDERS.get((value or "").strip().lower())


def resolve_target_gender(idea, profile_gender=None):
    """'male', 'female' or None (no filtering)."""
    words = _tokens(idea)
    tokens = set(words)
    pairs = set(zip(words, words[1:]))
    says_male = bool(tokens & IDEA_MALE_WORDS) or ("for", "him") in pairs
    says_female = bool(tokens & IDEA_FEMALE_WORDS) or ("for", "her") in pairs
    if says_male != says_female:
        return MALE if says_male else FEMALE
    if says_male and says_female:
        return None  # "a couple's outfit for me and my wife": show both
    if tokens & {"unisex", "couple", "couples"}:
        return None
    return normalize_profile_gender(profile_gender)


def _other_gender_words(gender):
    if gender == MALE:
        return TITLE_FEMALE_WORDS, FEMALE_ONLY_GARMENTS
    return TITLE_MALE_WORDS, MALE_ONLY_GARMENTS


def matches_gender(title, gender):
    """False when the product is clearly made for a different gender."""
    if gender not in (MALE, FEMALE):
        return True
    tokens = set(_tokens(title))
    other_words, other_garments = _other_gender_words(gender)
    if tokens & other_garments:
        return False
    if tokens & other_words and "unisex" not in tokens:
        return False
    return True


def filter_for_gender(phrases, gender):
    """Drops category phrases ("sundress", "salwar suit") meant for another gender."""
    if gender not in (MALE, FEMALE):
        return list(phrases)
    _, other_garments = _other_gender_words(gender)
    return [phrase for phrase in phrases if not set(_tokens(phrase)) & other_garments]


def gender_query(query, gender):
    """Removes other-gender OR-alternatives and makes sure the query names the gender."""
    if gender not in (MALE, FEMALE):
        return query
    other_words, other_garments = _other_gender_words(gender)
    parts = [part.strip() for part in re.split(r"\s+OR\s+", query or "") if part.strip()]
    kept = [part for part in parts if not set(_tokens(part)) & (other_garments | other_words)]
    query = " OR ".join(kept or parts)

    own_words = TITLE_MALE_WORDS if gender == MALE else TITLE_FEMALE_WORDS
    if not set(_tokens(query)) & own_words:
        query = f"{'men' if gender == MALE else 'women'}'s {query}"
    return query


def gender_prompt_text(gender):
    if gender == MALE:
        return "menswear only (never women's or girls' products)"
    if gender == FEMALE:
        return "womenswear only (never men's or boys' products)"
    return "not specified (any gender is fine)"


# --- Repeats -------------------------------------------------------------------
def family_key(title):
    """The title without colours, sizes, gender words or filler: variants share it."""
    ignore = COLOR_KEYWORDS | SIZE_WORDS | FILLER_WORDS | TITLE_MALE_WORDS | TITLE_FEMALE_WORDS
    words = [word for word in _tokens(title) if word not in ignore and not word.isdigit()]
    return " ".join(words[:8])


def dedupe_results(results):
    """Keeps the first product of each family, product id and image."""
    seen_families, seen_ids, seen_images = set(), set(), set()
    unique = []
    for item in results or []:
        family = family_key(item.get("title", ""))
        product_id = str(item.get("product_id") or "").strip()
        image = (item.get("thumbnail") or "").strip()
        if (family and family in seen_families) or (product_id and product_id in seen_ids) \
                or (image and image in seen_images):
            continue
        if family:
            seen_families.add(family)
        if product_id:
            seen_ids.add(product_id)
        if image:
            seen_images.add(image)
        unique.append(item)
    return unique


def drop_disliked(results, disliked_titles):
    """Removes products the user already gave a thumbs-down."""
    disliked = {family_key(title) for title in disliked_titles or [] if title}
    disliked.discard("")
    return [item for item in results or [] if family_key(item.get("title", "")) not in disliked]


def shown_families(results):
    keys = [family_key(item.get("title", "")) for item in results or []]
    return [key for key in dict.fromkeys(keys) if key][:MAX_REMEMBERED_PER_SEARCH]
