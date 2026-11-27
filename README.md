# Daily Data & AI Instagram Course Pipeline

Automated 24/7 cloud pipeline using **GitHub Actions** + **Zapier**:
1. **GitHub Actions** runs daily at `12:30 UTC` (**6:00 PM IST**) + a random `0–90 minute` delay (`6:00 PM – 7:30 PM IST`).
2. `cloud/generate_post.py` reads `curriculum.json` & `history.json`, generates a 7-slide sequential Data & AI lesson + caption via Gemini (`gemini-2.5-flash`), renders `1080x1350` PNGs (`Pillow`), commits them to `main`, and publishes a **GitHub Release** with the caption as release notes and the slide PNGs as assets.
3. **Zapier (2-step Zap)** triggers on **GitHub → New Release** and calls **Instagram for Business → Publish Photo(s)** using the Release assets + Release body caption.

---

## Setup Checklist

1. **Create a public GitHub repository** (e.g., `instagram-data-ai-pipeline`) and push this folder:
   ```bash
   git remote add origin https://github.com/<YOUR_USERNAME>/instagram-data-ai-pipeline.git
   git push -u origin main
   ```
2. **Add `GEMINI_API_KEY` to GitHub Repository Secrets:**
   - Repo → **Settings → Secrets and variables → Actions → New repository secret**
   - Name: `GEMINI_API_KEY` (get a free key from Google AI Studio)
3. **Link a Facebook Page to `@dataaimentor` (required by Meta / Zapier):**
   - Instagram app → **Edit Profile → Page → Create or Connect a Facebook Page**
   - Re-authorize Zapier: https://mcp.zapier.com/api/v1/connect-auth/InstagramBusinessCLIAPI?accountId=29369335
4. **Create the 2-step Zap at https://zapier.com:**
   - **Trigger:** **GitHub → New Release** (select your `instagram-data-ai-pipeline` repo)
   - **Action:** **Instagram for Business → Publish Photo(s)**
     - **Instagram Account to Use:** `@dataaimentor`
     - **Media:** Release `Assets Browser Download Url` list (`slide-1.png` .. `slide-7.png`)
     - **Caption:** Release `Body`
   - Turn the Zap **ON**, then test anytime from GitHub → **Actions → Daily Data & AI Instagram Course → Run workflow**!
