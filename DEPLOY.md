# Deploy ProductSpy to the Web (Free)

## Option A: Deploy on Render (Recommended — Easiest)

### Step 1: Push code to GitHub
1. Go to github.com → click "New repository"
2. Name it `productspy`, make it Private, click Create
3. Upload these files to the repo:
   - `index.html`
   - `server.py`
   - `requirements.txt`
   - `Procfile`
   - `render.yaml`

### Step 2: Deploy on Render
1. Go to https://render.com and sign up (free)
2. Click **"New +"** → **"Web Service"**
3. Connect your GitHub account and select the `productspy` repo
4. Render auto-detects the settings from `render.yaml`, but verify:
   - **Build Command:** `pip install -r requirements.txt`
   - **Start Command:** `gunicorn server:app --bind 0.0.0.0:$PORT`
5. Click **"Create Web Service"**

### Step 3: Add your SerpAPI key
1. In your Render dashboard, go to your service
2. Click **"Environment"** tab
3. Add variable: `SERPAPI_KEY` = your key from serpapi.com
4. Click Save → service auto-redeploys

### Step 4: Done!
Your app is live at: `https://productspy-xxxx.onrender.com`

---

## Option B: Deploy on Railway (Alternative)

1. Go to https://railway.app and sign up
2. Click "New Project" → "Deploy from GitHub Repo"
3. Select your repo
4. Add environment variable `SERPAPI_KEY`
5. Railway gives you a public URL automatically

---

## Option C: Deploy on Vercel + Render (Split)

If you want faster frontend loading:
- Deploy `index.html` on Vercel (instant, free)
- Deploy `server.py` on Render as API
- Update the fetch URL in index.html to point to your Render API URL

---

## Important Notes

**Free tier limits:**
- Render free tier: sleeps after 15 min of inactivity (first request takes ~30s to wake up)
- SerpAPI free: 100 searches/month (~25 product analyses)

**To keep it always awake:**
- Render paid: $7/month (always on)
- Or use a free cron service like https://cron-job.org to ping your URL every 14 minutes

**Custom domain:**
- On Render: Settings → Custom Domain → add your domain
- Point your domain's DNS to Render's servers (they show you how)

**Security:**
- Never put your SerpAPI key in the HTML or JavaScript
- Always use environment variables (already set up in server.py)
- The key stays server-side only
