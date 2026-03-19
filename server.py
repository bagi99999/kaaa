"""
ProductSpy Backend Server
=========================
Handles reverse image search, Shopify store detection, and product data aggregation.

Requirements: pip install flask flask-cors serpapi requests beautifulsoup4
"""

import os
import json
import time
import base64
import hashlib
import re
from datetime import datetime
from flask import Flask, request, jsonify
from flask_cors import CORS
import requests
from bs4 import BeautifulSoup
from urllib.parse import urlparse, quote_plus

app = Flask(__name__)
CORS(app)

# ============================================================
# CONFIG
# ============================================================
SERPAPI_KEY = os.environ.get("SERPAPI_KEY", "")
CACHE_DIR = os.path.join(os.path.dirname(__file__), ".cache")
os.makedirs(CACHE_DIR, exist_ok=True)

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
}


# ============================================================
# UTILITIES
# ============================================================
def cache_get(key):
    path = os.path.join(CACHE_DIR, hashlib.md5(key.encode()).hexdigest() + ".json")
    if os.path.exists(path):
        data = json.load(open(path))
        if time.time() - data["ts"] < 86400:  # 24h cache
            return data["value"]
    return None


def cache_set(key, value):
    path = os.path.join(CACHE_DIR, hashlib.md5(key.encode()).hexdigest() + ".json")
    json.dump({"ts": time.time(), "value": value}, open(path, "w"))


def is_shopify_store(url):
    """Check if a URL is a Shopify store by looking for Shopify signatures."""
    try:
        resp = requests.get(url, headers=HEADERS, timeout=8, allow_redirects=True)
        html = resp.text.lower()

        shopify_signals = [
            "shopify.com",
            "cdn.shopify.com",
            "myshopify.com",
            "shopify-assets",
            '"shopify"',
            "window.shopifyanalytics",
            "shopify.theme",
        ]
        score = sum(1 for s in shopify_signals if s in html)
        return score >= 2
    except Exception:
        return False


def extract_price(html):
    """Try to extract product price from page HTML."""
    patterns = [
        r'\$[\d,]+\.?\d{0,2}',
        r'\"price\":\"?([\d.]+)',
        r'data-price=\"([\d.]+)',
        r'class=\"price[^\"]*\"[^>]*>\s*\$?([\d,.]+)',
    ]
    for pat in patterns:
        match = re.search(pat, html)
        if match:
            return match.group(0) if '$' in match.group(0) else f"${match.group(1)}"
    return None


def extract_product_name(html):
    """Try to extract the product name from a page."""
    soup = BeautifulSoup(html, "html.parser")

    # Try Open Graph title
    og = soup.find("meta", property="og:title")
    if og and og.get("content"):
        return og["content"].strip()

    # Try <title>
    title = soup.find("title")
    if title:
        text = title.get_text().strip()
        # Remove store name suffix
        for sep in [" – ", " - ", " | ", " — "]:
            if sep in text:
                return text.split(sep)[0].strip()
        return text

    return None


# ============================================================
# SERPAPI: REVERSE IMAGE SEARCH (Google Lens)
# ============================================================
def reverse_image_search(image_url_or_base64, api_key):
    """
    Use SerpAPI's Google Lens to do a reverse image search.
    Returns visual matches and shopping results.
    """
    cache_key = f"lens:{hashlib.md5(image_url_or_base64[:100].encode()).hexdigest()}"
    cached = cache_get(cache_key)
    if cached:
        return cached

    params = {
        "engine": "google_lens",
        "api_key": api_key,
        "no_cache": "false",
    }

    # If it's a data URI, we need to upload it first
    if image_url_or_base64.startswith("data:"):
        # SerpAPI accepts URL, so we upload to a temp image host
        # Alternative: use the file upload endpoint
        params["url"] = image_url_or_base64
    else:
        params["url"] = image_url_or_base64

    try:
        resp = requests.get("https://serpapi.com/search", params=params, timeout=30)
        data = resp.json()
        cache_set(cache_key, data)
        return data
    except Exception as e:
        return {"error": str(e)}


def search_google_shopping(query, api_key):
    """Search Google Shopping for product pricing and seller info."""
    cache_key = f"shopping:{query}"
    cached = cache_get(cache_key)
    if cached:
        return cached

    params = {
        "engine": "google_shopping",
        "q": query,
        "api_key": api_key,
    }

    try:
        resp = requests.get("https://serpapi.com/search", params=params, timeout=20)
        data = resp.json()
        cache_set(cache_key, data)
        return data
    except Exception as e:
        return {"error": str(e)}


def search_google(query, api_key, num=20):
    """Regular Google search to find stores."""
    cache_key = f"google:{query}"
    cached = cache_get(cache_key)
    if cached:
        return cached

    params = {
        "engine": "google",
        "q": query,
        "api_key": api_key,
        "num": num,
    }

    try:
        resp = requests.get("https://serpapi.com/search", params=params, timeout=20)
        data = resp.json()
        cache_set(cache_key, data)
        return data
    except Exception as e:
        return {"error": str(e)}


# ============================================================
# PRODUCT ANALYSIS PIPELINE
# ============================================================
def analyze_product(image_data, api_key):
    """
    Full analysis pipeline:
    1. Reverse image search to identify the product
    2. Find Shopify stores selling it
    3. Gather pricing and competition data
    4. Calculate product score
    """
    results = {
        "name": "Unknown Product",
        "category": "Unknown",
        "aliPrice": "N/A",
        "avgSellPrice": "N/A",
        "profitMargin": "N/A",
        "firstSeen": "N/A",
        "stores": [],
        "score": 0,
        "verdict": "potential",
        "saturation": "Unknown",
        "trend": "Unknown",
        "totalStores": 0,
        "monthlySearches": "N/A",
        "socialMentions": "N/A",
        "insights": [],
    }

    # Step 1: Reverse image search
    lens_data = reverse_image_search(image_data, api_key)

    if "error" in lens_data:
        results["insights"].append({
            "icon": "❌",
            "text": f"Image search failed: {lens_data['error']}"
        })
        return results

    # Extract product name from visual matches
    product_name = None
    visual_matches = lens_data.get("visual_matches", [])
    knowledge_graph = lens_data.get("knowledge_graph", [])

    if knowledge_graph:
        product_name = knowledge_graph[0].get("title", "")
        results["name"] = product_name

    if not product_name and visual_matches:
        product_name = visual_matches[0].get("title", "Unknown Product")
        results["name"] = product_name

    # Extract category from knowledge graph
    if knowledge_graph:
        for item in knowledge_graph:
            if "subtitle" in item:
                results["category"] = item["subtitle"]
                break

    # Step 2: Find Shopify stores
    shopify_query = f'"{product_name}" site:myshopify.com OR "powered by shopify"'
    shopify_results = search_google(shopify_query, api_key, num=30)

    organic = shopify_results.get("organic_results", [])
    shopify_stores = []

    for result in organic[:15]:
        url = result.get("link", "")
        domain = urlparse(url).netloc
        title = result.get("title", "")

        store = {
            "name": title.split(" – ")[0].split(" - ")[0].strip() if title else domain,
            "url": domain,
            "price": "N/A",
            "status": "Active",
        }

        # Try to extract price from snippet
        snippet = result.get("snippet", "")
        price_match = re.search(r'\$[\d,.]+', snippet)
        if price_match:
            store["price"] = price_match.group(0)

        shopify_stores.append(store)

    # Also check visual matches for Shopify stores
    for match in visual_matches[:20]:
        url = match.get("link", "")
        source = match.get("source", "")
        if "shopify" in url.lower() or "shopify" in source.lower():
            domain = urlparse(url).netloc
            shopify_stores.append({
                "name": source or domain,
                "url": domain,
                "price": match.get("price", {}).get("extracted_value", "N/A"),
                "status": "Active",
            })

    # Deduplicate stores by domain
    seen_domains = set()
    unique_stores = []
    for store in shopify_stores:
        if store["url"] not in seen_domains:
            seen_domains.add(store["url"])
            unique_stores.append(store)

    results["stores"] = unique_stores[:20]
    results["totalStores"] = len(unique_stores)

    # Step 3: Google Shopping data for pricing
    shopping_data = search_google_shopping(product_name, api_key)
    shopping_results = shopping_data.get("shopping_results", [])

    if shopping_results:
        prices = []
        for item in shopping_results:
            price = item.get("extracted_price")
            if price and isinstance(price, (int, float)):
                prices.append(price)

        if prices:
            min_p = min(prices)
            max_p = max(prices)
            results["avgSellPrice"] = f"${min_p:.2f} - ${max_p:.2f}"

    # Step 4: AliExpress search for supplier pricing
    ali_query = f"{product_name} site:aliexpress.com"
    ali_data = search_google(ali_query, api_key, num=10)

    ali_prices = []
    for result in ali_data.get("organic_results", []):
        snippet = result.get("snippet", "")
        price_matches = re.findall(r'\$[\d,.]+', snippet)
        for pm in price_matches:
            try:
                val = float(pm.replace("$", "").replace(",", ""))
                if 0.5 < val < 50:  # Reasonable supplier price range
                    ali_prices.append(val)
            except ValueError:
                pass

    if ali_prices:
        results["aliPrice"] = f"${min(ali_prices):.2f} - ${max(ali_prices):.2f}"

        # Calculate profit margin
        if shopping_results:
            avg_sell = sum(prices) / len(prices) if prices else 0
            avg_cost = sum(ali_prices) / len(ali_prices)
            if avg_sell > 0:
                margin = ((avg_sell - avg_cost) / avg_sell) * 100
                results["profitMargin"] = f"{max(0, margin-10):.0f}-{min(99, margin+5):.0f}%"

    # Step 5: Trend analysis via Google Trends proxy
    trend_query = f"{product_name} trend"
    trend_data = search_google(trend_query, api_key, num=5)

    # Step 6: Calculate product score
    score = 50  # Base score

    # Store count affects score
    store_count = len(unique_stores)
    if store_count < 10:
        score += 25  # Low competition = good
    elif store_count < 50:
        score += 10
    elif store_count > 100:
        score -= 15  # High competition

    # Profit margin affects score
    if ali_prices and prices:
        avg_margin = ((sum(prices)/len(prices)) - (sum(ali_prices)/len(ali_prices))) / (sum(prices)/len(prices)) * 100
        if avg_margin > 70:
            score += 15
        elif avg_margin > 50:
            score += 5
        elif avg_margin < 30:
            score -= 10

    # Shopping results count indicates demand
    if len(shopping_results) > 20:
        score -= 5  # Very saturated in Google Shopping
    elif len(shopping_results) < 5:
        score += 10  # Low competition

    score = max(10, min(95, score))
    results["score"] = score

    # Determine verdict
    if score >= 70:
        results["verdict"] = "winner"
    elif score >= 45:
        results["verdict"] = "potential"
    else:
        results["verdict"] = "saturated"

    # Saturation label
    if store_count > 100:
        results["saturation"] = "Very High"
    elif store_count > 50:
        results["saturation"] = "High"
    elif store_count > 20:
        results["saturation"] = "Medium"
    else:
        results["saturation"] = "Low"

    # Step 7: Generate insights
    results["insights"] = generate_insights(results, store_count, shopping_results)

    return results


def generate_insights(results, store_count, shopping_results):
    """Generate actionable insights based on the analysis."""
    insights = []

    # Competition insight
    if store_count > 50:
        insights.append({
            "icon": "⚠️",
            "text": f"High competition detected — {store_count} Shopify stores found selling this product. You'll need a strong differentiator."
        })
    elif store_count < 10:
        insights.append({
            "icon": "✅",
            "text": f"Low competition — only {store_count} stores found. This could be an untapped opportunity."
        })
    else:
        insights.append({
            "icon": "📊",
            "text": f"Moderate competition — {store_count} stores found. Viable with good marketing."
        })

    # Pricing insight
    if results["aliPrice"] != "N/A" and results["avgSellPrice"] != "N/A":
        insights.append({
            "icon": "💰",
            "text": f"Supplier price: {results['aliPrice']} → Selling at {results['avgSellPrice']}. Margin looks {'strong' if 'N/A' not in results['profitMargin'] else 'unclear'}."
        })

    # Shopping results insight
    if len(shopping_results) > 0:
        insights.append({
            "icon": "🛒",
            "text": f"Found in {len(shopping_results)} Google Shopping listings — product has established market demand."
        })

    # General recommendations
    insights.append({
        "icon": "🎯",
        "text": "For organic dropshipping: focus on UGC-style TikTok content, problem-solution angles, and seasonal targeting."
    })

    insights.append({
        "icon": "📱",
        "text": "Test with 3-5 different video creatives before scaling. Track CPA and ROAS closely in the first week."
    })

    return insights


# ============================================================
# API ROUTES
# ============================================================
@app.route("/api/analyze", methods=["POST"])
def api_analyze():
    """
    POST /api/analyze
    Body: { "image": "<base64 data URI or URL>", "api_key": "..." }
    """
    data = request.json
    image_data = data.get("image", "")
    api_key = data.get("api_key", "") or SERPAPI_KEY

    if not api_key:
        return jsonify({"error": "No API key provided. Set SERPAPI_KEY env var or pass api_key in request."}), 400

    if not image_data:
        return jsonify({"error": "No image provided."}), 400

    try:
        results = analyze_product(image_data, api_key)
        return jsonify(results)
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/health", methods=["GET"])
def health():
    return jsonify({"status": "ok", "has_api_key": bool(SERPAPI_KEY)})


@app.route("/", methods=["GET"])
def index():
    """Serve the frontend."""
    return open(os.path.join(os.path.dirname(__file__), "index.html")).read()


# ============================================================
# MAIN
# ============================================================
if __name__ == "__main__":
    print("\n🔍 ProductSpy Server Starting...")
    print(f"   API Key: {'✅ Set' if SERPAPI_KEY else '❌ Not set (use SERPAPI_KEY env var)'}")
    print(f"   Open: http://localhost:5000\n")
    app.run(host="0.0.0.0", port=5000, debug=True)
