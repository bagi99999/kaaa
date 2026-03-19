# ProductSpy — Setup Guide

## Quick Start (3 steps)

### 1. Get your free SerpAPI key
- Go to https://serpapi.com and sign up
- You get **100 free searches/month** (enough to research ~20 products)
- Copy your API key from the dashboard

### 2. Install & Run

```bash
cd product-spy-tool
pip install -r requirements.txt
export SERPAPI_KEY="your_key_here"
python server.py
```

### 3. Open in browser
Go to http://localhost:5000 — drop a product image and hit Analyze.

---

## What It Does

When you upload a product image, ProductSpy:

1. **Reverse image search** (Google Lens via SerpAPI) to identify the product
2. **Finds Shopify stores** selling the same product
3. **Pulls pricing** from Google Shopping + AliExpress
4. **Calculates profit margins** (supplier cost vs. retail price)
5. **Scores the product** (0-100) based on competition, margins, and demand
6. **Generates insights** — actionable recommendations for your dropshipping strategy

---

## Demo Mode

You can open `index.html` directly in your browser without the backend.
It will show simulated results so you can see the UI and workflow.

---

## Architecture

```
index.html     → Frontend (React, runs in browser)
server.py      → Backend (Flask, handles API calls)
.cache/        → Auto-created, caches API responses for 24h
```

## API Costs

SerpAPI free tier: 100 searches/month
Each product analysis uses ~3-4 searches:
- 1 Google Lens (image search)
- 1 Google Shopping (pricing)
- 1-2 Google Search (stores + AliExpress)

So you can research ~25-30 products/month for free.

## Upgrading

For more volume, SerpAPI plans start at $50/month for 5,000 searches.
That's ~1,200 product analyses per month.
