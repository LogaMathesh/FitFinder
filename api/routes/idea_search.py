from flask import Blueprint, current_app, jsonify
import json
import logging
import re
from collections import Counter, defaultdict
from urllib.parse import parse_qsl, quote, urlencode, urlparse, urlunparse
import google.generativeai as genai
import requests
from psycopg.types.json import Jsonb
from config import Config
from database import get_connection
import rate_limit
from request_utils import json_object
from security import get_current_user, require_auth
from prompts.gemini_prompts import SMART_FASHION_SEARCH_PROMPT
from services.gemini_service import _clean_json_response
from services import search_quality
from services.search_quality import COLOR_KEYWORDS
from services.taste_profile import budget_query_hint, load_taste_profile, taste_keywords, taste_prompt_text
try:
    from serpapi import GoogleSearch
except ImportError:
    GoogleSearch = None

logger = logging.getLogger(__name__)

idea_search_bp = Blueprint('idea_search_bp', __name__)

MAX_IDEA_LENGTH = 500

# Amazon Affiliate Integration
AMAZON_AFFILIATE_TAG = "stylefinder00-21"
AMAZON_DOMAINS = {
    "amazon.in",
    "amazon.com",
    "amazon.co.uk",
    "amazon.ae",
    "amazon.ca",
    "amazon.de",
    "amazon.fr",
    "amazon.it",
    "amazon.es",
    "amazon.co.jp"
}

# Recommendation Engine V2
FASHION_KEYWORDS = {
    "shirt", "tshirt", "tee", "kurta", "kurti", "blazer", "suit", "linen",
    "cotton", "formal", "casual", "traditional", "ethnic", "dress", "gown",
    "saree", "lehenga", "jacket", "bomber", "denim", "jeans", "trouser",
    "trousers", "pants", "chinos", "sneakers", "loafers", "heels", "boots",
    "skirt", "top", "hoodie", "sweater", "cardigan", "coat", "waistcoat",
    "vest", "polo", "oversized", "slim", "regular", "relaxed", "party",
    "wedding", "office", "work", "date", "rooftop", "brunch", "vacation",
    "streetwear", "smart", "modern", "minimal", "vintage", "floral",
    "printed", "solid", "striped", "checked", "embroidered", "silk", "satin",
    "velvet", "leather", "wool", "chiffon", "georgette", "co-ord", "coord",
    "club", "night", "pub", "lounge", "beach", "resort", "summer", "relaxed",
    "temple", "festival", "fusion", "partywear", "travel", "sherwani",
    "shorts", "sandals"
}

OCCASION_EXPANSIONS = {
    "club": {
        "occasion_clusters": ["modern", "formal", "partywear", "smart_casual"],
        "category_pool": ["blazer", "satin shirt", "bomber jacket", "co-ord", "dress", "tailored trousers"]
    },
    "night": {
        "occasion_clusters": ["modern", "formal", "partywear", "smart_casual"],
        "category_pool": ["blazer", "satin shirt", "bomber jacket", "co-ord", "dress", "tailored trousers"]
    },
    "pub": {
        "occasion_clusters": ["modern", "formal", "partywear", "smart_casual"],
        "category_pool": ["blazer", "satin shirt", "bomber jacket", "co-ord", "dress", "tailored trousers"]
    },
    "lounge": {
        "occasion_clusters": ["modern", "formal", "partywear", "smart_casual"],
        "category_pool": ["blazer", "satin shirt", "bomber jacket", "co-ord", "dress", "tailored trousers"]
    },
    "rooftop": {
        "occasion_clusters": ["smart_casual", "formal", "modern", "partywear"],
        "category_pool": ["blazer", "linen shirt", "party jacket", "satin shirt", "tailored trousers", "modern fusion"]
    },
    "party": {
        "occasion_clusters": ["modern", "formal", "partywear", "smart_casual"],
        "category_pool": ["blazer", "satin shirt", "linen shirt", "bomber jacket", "co-ord", "dress"]
    },
    "wedding": {
        "occasion_clusters": ["formal", "ethnic", "dressy", "smart_casual"],
        "category_pool": ["suit", "blazer", "sherwani", "kurta", "dress", "fusion"]
    },
    "office": {
        "occasion_clusters": ["formal", "smart_casual", "minimal"],
        "category_pool": ["blazer", "formal shirt", "chinos", "tailored trousers", "loafers"]
    },
    "work": {
        "occasion_clusters": ["formal", "smart_casual", "minimal"],
        "category_pool": ["blazer", "formal shirt", "chinos", "tailored trousers", "loafers"]
    },
    "beach": {
        "occasion_clusters": ["casual", "summer", "relaxed"],
        "category_pool": ["linen shirt", "cotton shirt", "relaxed trousers", "shorts", "sundress", "sandals"]
    },
    "resort": {
        "occasion_clusters": ["casual", "summer", "relaxed"],
        "category_pool": ["linen shirt", "cotton shirt", "relaxed trousers", "shorts", "sundress", "sandals"]
    },
    "vacation": {
        "occasion_clusters": ["casual", "summer", "relaxed"],
        "category_pool": ["linen shirt", "cotton shirt", "relaxed trousers", "shorts", "sundress", "sandals"]
    },
    "brunch": {
        "occasion_clusters": ["smart_casual", "casual", "modern"],
        "category_pool": ["linen shirt", "polo", "chinos", "light jacket", "sneakers"]
    },
    "date": {
        "occasion_clusters": ["smart_casual", "modern", "formal"],
        "category_pool": ["blazer", "linen shirt", "jacket", "dark jeans", "loafers"]
    },
    "dinner": {
        "occasion_clusters": ["smart_casual", "formal", "modern"],
        "category_pool": ["blazer", "satin shirt", "linen shirt", "jacket", "tailored trousers"]
    },
    "temple": {
        "occasion_clusters": ["ethnic", "traditional"],
        "category_pool": ["kurta", "saree", "salwar suit", "traditional dress", "ethnic sandals"]
    },
    "festival": {
        "occasion_clusters": ["ethnic", "traditional"],
        "category_pool": ["kurta", "saree", "lehenga", "sherwani", "traditional dress"]
    }
}

CORE_CLUSTERS = ["ethnic", "formal", "modern", "casual", "smart_casual"]
ETHNIC_KEYWORDS = {"kurta", "kurti", "saree", "lehenga", "ethnic", "traditional", "embroidered", "sherwani"}

INTERACTION_WEIGHTS = {
    "save": 5,
    "like": 3,
    "dislike": -2
}


# Amazon Affiliate Integration
def is_amazon_link(link):
    try:
        parsed = urlparse(link or "")
        hostname = (parsed.hostname or "").lower()
        return any(hostname == domain or hostname.endswith(f".{domain}") for domain in AMAZON_DOMAINS)
    except Exception:
        return False


# Amazon Affiliate Integration
def add_amazon_affiliate(link):
    try:
        if not link or not is_amazon_link(link):
            return link

        parsed = urlparse(link)
        query_params = parse_qsl(parsed.query, keep_blank_values=True)
        query_params = [(key, value) for key, value in query_params if key.lower() != "tag"]
        query_params.append(("tag", AMAZON_AFFILIATE_TAG))

        return urlunparse((
            parsed.scheme,
            parsed.netloc,
            parsed.path,
            parsed.params,
            urlencode(query_params, doseq=True),
            parsed.fragment
        ))
    except Exception:
        return link


# Amazon Affiliate Integration
def build_amazon_search_link(title):
    try:
        if not title:
            return ""

        encoded_title = quote(str(title).strip())
        return f"https://www.amazon.in/s?k={encoded_title}&tag={AMAZON_AFFILIATE_TAG}"
    except Exception:
        return ""


# Amazon Affiliate Product Link Resolver
def extract_amazon_asin(url):
    if not url:
        return None

    match = re.search(r"/(?:dp|gp/product)/([A-Z0-9]{10})(?:[/?#]|$)", url, re.IGNORECASE)
    if match:
        return match.group(1).upper()

    return None


GOOGLE_HOST_RE = re.compile(r"(^|\.)google\.(com|co\.[a-z]{2}|com\.[a-z]{2}|[a-z]{2})$")


def _is_google_host(hostname):
    """True for google.com, www.google.co.in and the like (not google.evil.com)."""
    return bool(hostname) and bool(GOOGLE_HOST_RE.search(hostname.lower()))


# Amazon Affiliate Product Link Resolver
def resolve_final_url(url):
    try:
        if not url:
            return url

        response = requests.get(url, allow_redirects=True, timeout=5)
        return response.url or url
    except Exception:
        return url


# Amazon Affiliate Product Link
def build_amazon_product_link(asin):
    try:
        if not asin:
            return ""

        return f"https://www.amazon.in/dp/{asin}?tag={AMAZON_AFFILIATE_TAG}"
    except Exception:
        return ""


# Direct Merchant Link Resolver
def resolve_direct_product_link(item):
    try:
        original_link = item.get("link") or item.get("product_link") or item.get("product_page_url") or ""
        source = (item.get("source") or "").lower()
        title = item.get("title") or ""

        candidate_links = [
            item.get("merchant_link") or item.get("seller_link") or "",
            item.get("product_link") or item.get("product_page_url") or "",
            original_link
        ]

        for candidate_link in candidate_links:
            if is_amazon_link(candidate_link):
                asin = extract_amazon_asin(candidate_link)
                if asin:
                    final_link = build_amazon_product_link(asin)
                    return final_link
                return add_amazon_affiliate(candidate_link)

        resolved_url = original_link
        should_resolve = bool(original_link) and (
            "amazon" in source or _is_google_host(urlparse(original_link).hostname)
        )
        if should_resolve:
            resolved_url = resolve_final_url(original_link)

        asin = extract_amazon_asin(resolved_url)
        if asin:
            final_link = build_amazon_product_link(asin)
            return final_link

        if is_amazon_link(resolved_url):
            return add_amazon_affiliate(resolved_url)

        if "amazon" in source:
            amazon_search_link = build_amazon_search_link(title)
            return amazon_search_link

        return original_link
    except Exception:
        if "amazon" in (item.get("source") or "").lower():
            return build_amazon_search_link(item.get("title") or "")
        return item.get("link") or item.get("product_link") or item.get("product_page_url") or ""


# Recommendation Engine V2
def extract_keywords(text):
    if not text:
        return []

    normalized = text.lower().replace("-", " ")
    words = re.findall(r"[a-z0-9]+", normalized)
    keywords = []
    for word in words:
        if word in FASHION_KEYWORDS or word in COLOR_KEYWORDS:
            keywords.append(word)
    return keywords


# Recommendation Engine V2
def infer_cluster(title):
    keywords = set(extract_keywords(title))
    text = (title or "").lower()

    if keywords & {"kurta", "kurti", "saree", "lehenga", "ethnic", "traditional", "embroidered"}:
        return "ethnic"
    if keywords & {"partywear", "satin", "co-ord", "coord"} or "co ord" in text:
        return "partywear"
    if keywords & {"blazer", "suit", "formal", "office", "work", "waistcoat"}:
        return "formal"
    if keywords & {"shirt", "linen", "polo", "chinos", "trouser", "trousers", "smart"}:
        return "smart_casual"
    if keywords & {"jacket", "bomber", "leather", "streetwear", "modern", "hoodie", "oversized"}:
        return "modern"
    if keywords & {"sneakers", "denim", "jeans", "tee", "tshirt", "casual", "summer", "relaxed", "shorts", "sandals"}:
        return "casual"
    if keywords & {"dress", "gown", "skirt", "top", "heels", "satin", "silk"}:
        return "dressy"
    return "general"


# Recommendation Engine V2.1
def get_occasion_cluster_priorities(idea):
    tokens = set(re.findall(r"[a-z0-9]+", (idea or "").lower()))
    joined = " ".join(tokens)

    if tokens & {"club", "night", "pub", "lounge"}:
        return {
            "type": "club",
            "boosts": {"modern": 1.45, "formal": 1.25, "partywear": 1.5, "smart_casual": 1.15},
            "penalties": {"ethnic": 0.2},
            "is_ethnic_occasion": False
        }
    if tokens & {"rooftop", "date", "dinner"}:
        return {
            "type": "rooftop",
            "boosts": {"smart_casual": 1.45, "formal": 1.3, "modern": 1.25, "partywear": 1.2},
            "penalties": {"ethnic": 0.35},
            "is_ethnic_occasion": False
        }
    if "party" in tokens:
        return {
            "type": "party",
            "boosts": {"modern": 1.35, "formal": 1.25, "partywear": 1.45, "smart_casual": 1.15},
            "penalties": {"ethnic": 0.3},
            "is_ethnic_occasion": False
        }
    if tokens & {"beach", "resort", "vacation", "travel"}:
        return {
            "type": "beach",
            "boosts": {"casual": 1.55, "summer": 1.45, "relaxed": 1.4, "smart_casual": 1.1},
            "penalties": {"ethnic": 0.15, "formal": 0.55},
            "is_ethnic_occasion": False
        }
    if tokens & {"office", "work"}:
        return {
            "type": "office",
            "boosts": {"formal": 1.5, "minimal": 1.35, "smart_casual": 1.25},
            "penalties": {"ethnic": 0.45, "partywear": 0.6},
            "is_ethnic_occasion": False
        }
    if tokens & {"temple", "festival"}:
        return {
            "type": "temple",
            "boosts": {"ethnic": 1.5, "traditional": 1.45},
            "penalties": {"partywear": 0.55, "modern": 0.75},
            "is_ethnic_occasion": True
        }
    if "wedding" in tokens:
        return {
            "type": "wedding",
            "boosts": {"ethnic": 1.15, "formal": 1.15, "fusion": 1.2, "dressy": 1.1},
            "penalties": {},
            "is_ethnic_occasion": True
        }

    return {
        "type": "general",
        "boosts": {"smart_casual": 1.15, "modern": 1.1, "formal": 1.05},
        "penalties": {"ethnic": 0.65} if "party" in joined or "brunch" in joined else {},
        "is_ethnic_occasion": False
    }


# Recommendation Engine V2.1
def apply_occasion_priority_to_clusters(cluster_scores, occasion_priority):
    adjusted_scores = dict(cluster_scores or {})
    for cluster, multiplier in occasion_priority.get("boosts", {}).items():
        adjusted_scores[cluster] = adjusted_scores.get(cluster, 0.7) * multiplier
    for cluster, multiplier in occasion_priority.get("penalties", {}).items():
        adjusted_scores[cluster] = adjusted_scores.get(cluster, 0.7) * multiplier
    return adjusted_scores


# Recommendation Engine V2
def build_occasion_context(idea, gender=None):
    tokens = set(re.findall(r"[a-z0-9]+", (idea or "").lower()))
    clusters = []
    categories = []

    for trigger, expansion in OCCASION_EXPANSIONS.items():
        if trigger in tokens:
            clusters.extend(expansion["occasion_clusters"])
            categories.extend(expansion["category_pool"])

    if not clusters:
        clusters = ["smart_casual", "formal", "modern", "casual"]
    if not categories:
        categories = ["blazer", "shirt", "jacket", "trousers", "modern alternative"]

    categories = search_quality.filter_for_gender(categories, gender)
    return {
        "occasion_clusters": list(dict.fromkeys(clusters))[:5],
        "category_pool": list(dict.fromkeys(categories))[:7]
    }


# Recommendation Engine V2.1
def normalize_cluster_scores(cluster_counter):
    if not cluster_counter:
        return {}

    scores = {cluster: float(score) for cluster, score in cluster_counter.items() if score > 0}
    for cluster in CORE_CLUSTERS:
        scores.setdefault(cluster, 0.7)

    ordered = sorted(scores.items(), key=lambda item: item[1], reverse=True)
    if len(ordered) > 1:
        top_cluster, top_score = ordered[0]
        second_score = ordered[1][1]
        max_top_score = max(0.7, second_score * 2)
        scores[top_cluster] = min(top_score, max_top_score)

    second_reference = sorted(scores.values(), reverse=True)[1] if len(scores) > 1 else 1.0
    second_reference = max(second_reference, 0.1)
    normalized = {
        cluster: round(min(score / second_reference, 2.0), 2)
        for cluster, score in scores.items()
        if score > 0
    }

    return dict(sorted(normalized.items(), key=lambda item: item[1], reverse=True)[:6])


# Recommendation Engine V2.1
def summarize_interactions(interactions, occasion_priority=None):
    summary = {
        "liked_keywords": [],
        "liked_clusters": {},
        "liked_colors": [],
        "disliked_keywords": [],
        "disliked_clusters": [],
        "recent_shift": []
    }

    try:
        positive_keywords = Counter()
        positive_clusters = Counter()
        positive_colors = Counter()
        negative_keywords = Counter()
        negative_clusters = Counter()
        recent_signal = Counter()

        for index, row in enumerate(interactions or []):
            title = row[0] or ""
            interaction_type = row[1] or ""
            base_weight = INTERACTION_WEIGHTS.get(interaction_type, 0)
            if not base_weight:
                continue

            recency_multiplier = max(0.35, 1.0 - (index * 0.045))
            weighted_value = base_weight * recency_multiplier
            keywords = extract_keywords(title)
            cluster = infer_cluster(title)

            if weighted_value > 0:
                positive_clusters[cluster] += weighted_value
                recent_signal[cluster] += weighted_value
                for keyword in keywords:
                    positive_keywords[keyword] += weighted_value
                    recent_signal[keyword] += weighted_value
                    if keyword in COLOR_KEYWORDS:
                        positive_colors[keyword] += weighted_value
            else:
                negative_clusters[cluster] += abs(weighted_value)
                for keyword in keywords:
                    negative_keywords[keyword] += abs(weighted_value)

        if occasion_priority:
            ethnic_keyword_multiplier = occasion_priority.get("penalties", {}).get("ethnic")
            if ethnic_keyword_multiplier and ethnic_keyword_multiplier < 1:
                for keyword in ETHNIC_KEYWORDS:
                    if keyword in positive_keywords:
                        positive_keywords[keyword] *= ethnic_keyword_multiplier

        normalized_clusters = normalize_cluster_scores(positive_clusters)
        if occasion_priority:
            normalized_clusters = apply_occasion_priority_to_clusters(normalized_clusters, occasion_priority)
            normalized_clusters = normalize_cluster_scores(Counter(normalized_clusters))

        summary["liked_keywords"] = [word for word, _ in positive_keywords.most_common(5)]
        summary["liked_clusters"] = normalized_clusters
        summary["liked_colors"] = [color for color, _ in positive_colors.most_common(5)]
        summary["disliked_keywords"] = [word for word, _ in negative_keywords.most_common(5)]
        summary["disliked_clusters"] = [cluster for cluster, _ in negative_clusters.most_common(5)]
        summary["recent_shift"] = [signal for signal, _ in recent_signal.most_common(5)]
    except Exception as e:
        logger.warning("Failed to summarize interactions: %s", e)

    return summary


# Recommendation Engine V2
def build_debug_results():
    return [
        {"title": "Men's Slim Fit Party Blazer - Black", "price": "Debug", "link": "", "thumbnail": "", "source": "Local Debug"},
        {"title": "Men's Linen Shirt for Rooftop Party - White", "price": "Debug", "link": "", "thumbnail": "", "source": "Local Debug"},
        {"title": "Men's Modern Kurta Jacket Set - Ivory", "price": "Debug", "link": "", "thumbnail": "", "source": "Local Debug"},
        {"title": "Men's Bomber Jacket Evening Outfit - Navy", "price": "Debug", "link": "", "thumbnail": "", "source": "Local Debug"},
        {"title": "Men's Smart Casual Blazer with Trousers", "price": "Debug", "link": "", "thumbnail": "", "source": "Local Debug"},
        {"title": "Men's Satin Party Shirt - Emerald Green", "price": "Debug", "link": "", "thumbnail": "", "source": "Local Debug"},
        {"title": "Men's White Silk Blend Kurta", "price": "Debug", "link": "", "thumbnail": "", "source": "Local Debug"},
        {"title": "Men's Tailored Chinos for Evening Party", "price": "Debug", "link": "", "thumbnail": "", "source": "Local Debug"},
        {"title": "Men's Leather Jacket Night Out Look", "price": "Debug", "link": "", "thumbnail": "", "source": "Local Debug"},
        {"title": "Men's Navy Suit Separates for Party", "price": "Debug", "link": "", "thumbnail": "", "source": "Local Debug"},
        {"title": "Men's Printed Casual Shirt Rooftop Wear", "price": "Debug", "link": "", "thumbnail": "", "source": "Local Debug"},
        {"title": "Men's Ethnic Nehru Vest with Shirt", "price": "Debug", "link": "", "thumbnail": "", "source": "Local Debug"},
        {"title": "Men's Denim Jacket Casual Party Outfit", "price": "Debug", "link": "", "thumbnail": "", "source": "Local Debug"},
        {"title": "Men's Black Loafers Evening Wear", "price": "Debug", "link": "", "thumbnail": "", "source": "Local Debug"},
        {"title": "Men's Relaxed Fit Party Shirt - Blue", "price": "Debug", "link": "", "thumbnail": "", "source": "Local Debug"},
        {"title": "Men's Embroidered Kurta for Evening", "price": "Debug", "link": "", "thumbnail": "", "source": "Local Debug"},
        {"title": "Men's Slim Fit Party Blazer - Navy", "price": "Debug", "link": "", "thumbnail": "", "source": "Local Debug"},
        {"title": "Women's Satin Slip Dress - Emerald", "price": "Debug", "link": "", "thumbnail": "", "source": "Local Debug"},
        {"title": "Women's Tailored Blazer - Black", "price": "Debug", "link": "", "thumbnail": "", "source": "Local Debug"},
        {"title": "Women's Linen Co-ord Set - White", "price": "Debug", "link": "", "thumbnail": "", "source": "Local Debug"},
        {"title": "Embroidered Lehenga for Wedding", "price": "Debug", "link": "", "thumbnail": "", "source": "Local Debug"},
        {"title": "Unisex Oversized Denim Jacket", "price": "Debug", "link": "", "thumbnail": "", "source": "Local Debug"}
    ]


# Recommendation Engine V2.1
def rerank_results(results, idea, preference_summary, occasion_priority=None, recently_shown=None):
    try:
        occasion_priority = occasion_priority or get_occasion_cluster_priorities(idea)
        occasion_terms = set(extract_keywords(idea))
        idea_tokens = set(re.findall(r"[a-z0-9]+", (idea or "").lower()))
        occasion_terms.update(idea_tokens)

        liked_keywords = set(preference_summary.get("liked_keywords", []))
        liked_keywords.update(preference_summary.get("liked_colors", []))
        liked_cluster_scores = preference_summary.get("liked_clusters", {}) or {}
        if isinstance(liked_cluster_scores, list):
            liked_cluster_scores = {cluster: 1.0 for cluster in liked_cluster_scores}
        historical_clusters = set(liked_cluster_scores.keys())
        historical_clusters.update(preference_summary.get("disliked_clusters", []))
        disliked_keywords = set(preference_summary.get("disliked_keywords", []))
        recently_shown = set(recently_shown or [])

        scored_results = []
        for original_index, item in enumerate(results or []):
            title = item.get("title", "")
            title_keywords = set(extract_keywords(title))
            title_tokens = set(re.findall(r"[a-z0-9]+", (title or "").lower()))
            cluster = infer_cluster(title)

            occasion_overlap = occasion_terms.intersection(title_keywords.union(title_tokens))
            occasion_match = min(1.0, len(occasion_overlap) / 3.0)

            preference_hits = len(title_keywords.intersection(liked_keywords))
            preference_hits += float(liked_cluster_scores.get(cluster, 0))
            if title_keywords.intersection(disliked_keywords):
                preference_hits -= 0.75
            preference_match = max(0.0, min(1.0, preference_hits / 3.0))

            novelty = 0.2 if cluster in historical_clusters else 1.0
            diversity_bonus = 1.0

            score = (
                0.5 * occasion_match
                + 0.25 * preference_match
                + 0.15 * novelty
                + 0.10 * diversity_bonus
            )

            if cluster == "ethnic" and not occasion_priority.get("is_ethnic_occasion"):
                score *= 0.55
                if occasion_priority.get("type") == "club":
                    score *= 0.30
                elif occasion_priority.get("type") == "beach":
                    score *= 0.20
                elif occasion_priority.get("type") == "rooftop":
                    score *= 0.45
            elif cluster == "ethnic" and occasion_priority.get("is_ethnic_occasion"):
                score *= 1.35

            score *= occasion_priority.get("boosts", {}).get(cluster, 1.0)
            score *= occasion_priority.get("penalties", {}).get(cluster, 1.0)

            # Mild Amazon Ranking Boost
            if "amazon" in (item.get("source") or "").lower():
                score += 0.12

            # Shown in one of the user's last few searches: make room for new finds.
            if recently_shown and search_quality.family_key(title) in recently_shown:
                score *= 0.35

            scored_results.append({
                "item": item,
                "cluster": cluster,
                "score": score,
                "original_index": original_index
            })

        scored_results.sort(key=lambda result: (-result["score"], result["original_index"]))

        selected = []
        selected_counts = defaultdict(int)
        remaining = scored_results[:]
        target_limit = 16
        cluster_cap = 5

        while remaining and len(selected) < target_limit:
            best_index = 0
            best_adjusted_score = None
            for index, result in enumerate(remaining):
                cluster_count = selected_counts[result["cluster"]]
                if cluster_count >= cluster_cap and len(remaining) >= target_limit - len(selected):
                    continue
                repeat_penalty = 0.30 * max(0, cluster_count - 2)
                adjusted_score = result["score"] - repeat_penalty
                if best_adjusted_score is None or adjusted_score > best_adjusted_score:
                    best_adjusted_score = adjusted_score
                    best_index = index

            chosen = remaining.pop(best_index)
            selected.append(chosen["item"])
            selected_counts[chosen["cluster"]] += 1

        if len(selected) < len(scored_results):
            selected_ids = {id(item) for item in selected}
            selected.extend(
                result["item"]
                for result in scored_results
                if id(result["item"]) not in selected_ids
            )

        return selected
    except Exception as e:
        logger.warning("Failed to rerank results: %s", e)
        return results


RESULT_LIMIT = 16


def prepare_results(raw_results, idea, preference_summary, occasion_priority,
                    gender=None, disliked_titles=None, recently_shown=None):
    """Right gender, nothing disliked, no duplicates, then ranked; top RESULT_LIMIT."""
    results = [
        item for item in raw_results or []
        if search_quality.matches_gender(item.get("title", ""), gender)
    ]
    results = search_quality.drop_disliked(results, disliked_titles)
    results = search_quality.dedupe_results(results)
    ranked = rerank_results(results, idea, preference_summary, occasion_priority, recently_shown)
    return ranked[:RESULT_LIMIT]


def clean_result(item):
    return {
        "title": item.get("title", 'Unknown Dress'),
        "price": item.get("price", ''),
        "link": resolve_direct_product_link(item),
        "thumbnail": item.get("thumbnail", ''),
        "source": item.get("source", '')
    }


def load_recently_shown(conn, username):
    """Product families shown in the user's last few searches (empty if unavailable)."""
    try:
        # A savepoint, so a database without the shown_items column yet does
        # not abort the rest of the request's transaction.
        with conn.transaction():
            cur = conn.cursor()
            cur.execute(
                """SELECT shown_items FROM search_logs
                   WHERE username = %s AND shown_items IS NOT NULL
                   ORDER BY created_at DESC, id DESC LIMIT %s""",
                (username, search_quality.RECENT_SEARCHES),
            )
            rows = cur.fetchall()
            cur.close()
    except Exception as e:
        logger.warning("Could not load recently shown results: %s", e)
        return set()
    shown = set()
    for (items,) in rows:
        if isinstance(items, list):
            shown.update(item for item in items if isinstance(item, str))
    return shown


def remember_shown(log_id, results):
    if not log_id:
        return
    try:
        conn = get_connection()
        try:
            conn.execute(
                "UPDATE search_logs SET shown_items = %s WHERE id = %s",
                (Jsonb(search_quality.shown_families(results)), log_id),
            )
            conn.commit()
        finally:
            conn.close()
    except Exception as e:
        logger.warning("Could not remember shown results: %s", e)


def run_shopping_search(query):
    """Google Shopping results for `query`: (results, None) or (None, (json, status))."""
    if not Config.SERPAPI_KEY:
        return None, (jsonify({'error': 'SerpAPI key not configured in .env file'}), 500)
    if GoogleSearch is None:
        return None, (jsonify({'error': 'SerpAPI client is not installed. Install google-search-results==2.4.2.'}), 500)

    params = {
        "engine": "google_shopping",
        "q": query,
        "gl": Config.SERPAPI_COUNTRY,
        "hl": "en",
        "google_domain": Config.SERPAPI_GOOGLE_DOMAIN,
        "api_key": Config.SERPAPI_KEY
    }
    if Config.SERPAPI_LOCATION:
        params["location"] = Config.SERPAPI_LOCATION

    results_dict = GoogleSearch(params).get_dict()

    search_error = str(results_dict.get("error", ""))
    if (
        "location" in params
        and "location" in search_error.lower()
        and ("not supported" in search_error.lower() or "unsupported" in search_error.lower())
    ):
        logger.warning("SerpAPI rejected configured location; retrying without it: %s", search_error)
        params.pop("location")
        results_dict = GoogleSearch(params).get_dict()

    if results_dict.get("error"):
        logger.error("Shopping search provider error: %s", results_dict["error"])
        return None, (jsonify({
            'error': 'shopping_search_failed',
            'message': 'The shopping search provider could not complete this search.'
        }), 502)
    return results_dict.get("shopping_results", []), None


@idea_search_bp.route('/search-ideas', methods=['POST'])
@require_auth
def search_ideas():
    data = json_object()
    if data is None:
        return jsonify({'error': 'Invalid request'}), 400
        
    idea = data.get('idea')
    username = get_current_user().username
    # Canned results instead of SerpAPI: a development aid, never for regular users.
    debug_no_serpapi = data.get('debug_no_serpapi') is True and (
        current_app.testing or current_app.debug
        or username in current_app.config.get("ADMIN_USERNAMES", [])
    )

    if not isinstance(idea, str) or not idea.strip():
        return jsonify({'error': 'No idea provided'}), 400
    idea = idea.strip()
    if len(idea) > MAX_IDEA_LENGTH:
        return jsonify({'error': f'Please describe your idea in at most {MAX_IDEA_LENGTH} characters'}), 400

    limited, usage = rate_limit.consume("idea_search")
    if limited:
        return limited

    conn = cur = None
    try:
        conn = get_connection()
        cur = conn.cursor()
        # 1. Fetch user profile context if username is provided
        profile_context = ""
        occasion_priority = get_occasion_cluster_priorities(idea)
        preference_summary = {
            "liked_keywords": [],
            "liked_clusters": {},
            "liked_colors": [],
            "disliked_keywords": [],
            "disliked_clusters": [],
            "recent_shift": []
        }
        taste = None
        disliked_titles = []
        recently_shown = set()
        if username:
            # Static taste: profile fields, style-quiz answers and Style DNA
            taste = load_taste_profile(cur, username)
            taste_text = taste_prompt_text(taste)
            if taste_text:
                profile_context += (
                    "\nUser Profile Constraints:\n" + taste_text
                    + "\nIncorporate these profile preferences into the search query if they make sense, "
                    "but prioritize the user's explicit description."
                )

            # Fetch dynamic interactions (Phase 2 feedback loop)
            cur.execute("""
                SELECT title, interaction_type 
                FROM user_interactions 
                WHERE username = %s 
                ORDER BY created_at DESC LIMIT 15
            """, (username,))
            interactions = cur.fetchall()
            preference_summary = summarize_interactions(interactions, occasion_priority)

            cur.execute("""
                SELECT title FROM user_interactions
                WHERE username = %s AND interaction_type = 'dislike'
                ORDER BY created_at DESC LIMIT 200
            """, (username,))
            disliked_titles = [row[0] for row in cur.fetchall()]
            recently_shown = load_recently_shown(conn, username)
            # Quiz answers count as gentle likes when ranking results.
            preference_summary["liked_keywords"] = list(dict.fromkeys(
                list(preference_summary.get("liked_keywords", [])) + taste_keywords(taste)
            ))

        target_gender = search_quality.resolve_target_gender(idea, (taste or {}).get("gender"))
        occasion_context = build_occasion_context(idea, target_gender)

        # Release the connection before the slow Gemini and SerpAPI calls.
        conn.commit()
        cur.close()
        conn.close()
        cur = conn = None

        logger.debug("Occasion priority: %s", occasion_priority)

        # 2. Build a usable query first, then optionally improve it with Gemini.
        # Gemini can reject requests based on the server's deployment region, so
        # idea search must not depend on it being available.
        fallback_parts = [idea or "outfit"]
        profile_keywords = extract_keywords(profile_context)
        if profile_keywords:
            fallback_parts.extend(profile_keywords[:3])
        if budget_query_hint(taste):
            fallback_parts.append(budget_query_hint(taste))
        fallback_parts.append("outfit clothing")
        query = search_quality.gender_query(" ".join(fallback_parts).strip(), target_gender)

        occasion_context_for_prompt = dict(occasion_context)
        occasion_context_for_prompt["cluster_priority"] = occasion_priority
        prompt = SMART_FASHION_SEARCH_PROMPT.format(
            user_profile=profile_context or "No saved profile constraints.",
            summarized_likes=json.dumps({
                "liked_keywords": preference_summary.get("liked_keywords", []),
                "liked_clusters": preference_summary.get("liked_clusters", []),
                "liked_colors": preference_summary.get("liked_colors", []),
                "recent_shift": preference_summary.get("recent_shift", [])
            }),
            summarized_dislikes=json.dumps({
                "disliked_keywords": preference_summary.get("disliked_keywords", []),
                "disliked_clusters": preference_summary.get("disliked_clusters", [])
            }),
            occasion_context=json.dumps(occasion_context_for_prompt),
            target_gender=search_quality.gender_prompt_text(target_gender),
            idea=idea
        )

        if Config.GEMINI_API_KEY:
            try:
                genai.configure(api_key=Config.GEMINI_API_KEY)
                model = genai.GenerativeModel(Config.GEMINI_MODEL)
                response = model.generate_content(prompt)
                parsed_response = json.loads(_clean_json_response(response.text or ""))
                parsed_query = parsed_response.get("query") if isinstance(parsed_response, dict) else None
                if isinstance(parsed_query, str) and parsed_query.strip():
                    query = search_quality.gender_query(parsed_query.strip().replace('"', ""), target_gender)
            except Exception as e:
                logger.warning("Gemini query enhancement unavailable; using fallback query: %s", e)
        else:
            logger.info("Gemini API key is not configured; using fallback query.")

        # 3. Save to search logs
        log_id = None
        try:
            log_conn = get_connection()
            try:
                row = log_conn.execute(
                    "INSERT INTO search_logs (username, raw_prompt, generated_query) VALUES (%s, %s, %s) RETURNING id",
                    (username, idea, query)
                ).fetchone()
                log_id = row[0] if row else None
                log_conn.commit()
            finally:
                log_conn.close()
        except Exception:
            logger.exception("Failed to log search")

        result_filters = dict(gender=target_gender, disliked_titles=disliked_titles,
                              recently_shown=recently_shown)

        if debug_no_serpapi:
            shopping_results = prepare_results(build_debug_results(), idea, preference_summary,
                                               occasion_priority, **result_filters)
            clean_results = [clean_result(item) for item in shopping_results]
            remember_shown(log_id, shopping_results)

            return jsonify({
                'query_used': query,
                'results': clean_results,
                'usage': usage
            }), 200

        # 4. Search SerpAPI using the AI generated query
        raw_results, error = run_shopping_search(query)
        if error:
            return error

        shopping_results = prepare_results(raw_results, idea,
                                           preference_summary, occasion_priority, **result_filters)

        # 5. Clean up the payload before sending it to Frontend
        clean_results = [clean_result(item) for item in shopping_results]
        remember_shown(log_id, shopping_results)

        return jsonify({
            'query_used': query,
            'results': clean_results,
            'usage': usage
        }), 200
        
    except Exception:
        logger.exception("Idea search failed")
        try:
            if cur:
                cur.close()
            if conn:
                conn.close()
        except Exception:
            pass
        return jsonify({'error': 'Idea search pipeline failed'}), 500
