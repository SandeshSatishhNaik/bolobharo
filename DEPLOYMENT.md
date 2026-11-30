# BoloBharo V2 — Production Deployment Guide
**Architecture**: Vercel (Frontend Static & Edge Proxy) + Render (FastAPI Web Service) + PostgreSQL (Managed Relational DB)

---

## 🏗 Architecture Overview

```
                      [ Client Web Browsers ]
                                 │
           ┌─────────────────────┴─────────────────────┐
           ▼                                           ▼
   [ Vercel Edge CDN ]                       [ Direct API Calls ]
   bolobharo.vercel.app                                │
     ├── / (ASHA Voice UI)                             │
     ├── /anm (Supervisor Triage)                      │
     ├── /presentation (4K Deck)                       │
     └── /api/* (Edge Proxy Rewrite)                   │
           │                                           │
           └─────────────────────┬─────────────────────┘
                                 ▼
                     [ Render Web Service ]
                 bolobharo-backend.onrender.com
                     ├── FastAPI Python 3.11
                     ├── /api/health (Health check)
                     ├── Unified Speech & Grammars
                     └── Audio Prompt Disk Cache
                                 │
                                 ▼
                    [ Render Managed PostgreSQL ]
                           bolobharo-db
                     ├── PostgreSQL 15+
                     ├── Automatic Schema DDL
                     └── Encrypted SSL Connection
```

---

## 🚀 1-Click Render Deployment (Backend + PostgreSQL)

Render natively supports our Infrastructure-as-Code blueprint (`render.yaml`).

### Step 1: Push Branch to GitHub
```bash
git push -u origin deploy/render-vercel-production
```

### Step 2: Create Blueprint on Render
1. Log in to [dashboard.render.com](https://dashboard.render.com/).
2. Click **New +** $\rightarrow$ **Blueprint**.
3. Connect your repository: `https://github.com/SandeshSatishhNaik/bolobharo`.
4. Select the branch: `deploy/render-vercel-production`.
5. Render will detect `render.yaml` and automatically configure:
   - **Service**: `bolobharo-backend` (FastAPI, Python 3.11, `uvicorn backend:app --host 0.0.0.0 --port $PORT`)
   - **Database**: `bolobharo-db` (PostgreSQL 15)
   - **Environment Variables**: Automatically binds `DATABASE_URL` between them.
6. Under Environment Variables, input your optional keys if available:
   - `SARVAM_API_KEY`: *(Optional, for cloud neural voices)*
   - `GEMINI_API_KEY`: *(Optional, for fallback assist)*
7. Click **Apply**.
8. Once built, note your live backend URL (e.g., `https://bolobharo-backend.onrender.com`).

---

## ⚡ 1-Click Vercel Deployment (Frontend)

### Step 1: Import Repository to Vercel
1. Log in to [vercel.com](https://vercel.com/).
2. Click **Add New...** $\rightarrow$ **Project**.
3. Import your GitHub repository (`SandeshSatishhNaik/bolobharo`).
4. Select branch: `deploy/render-vercel-production`.

### Step 2: Configure Project Settings
- **Framework Preset**: `Other`
- **Root Directory**: `./` (Default root)
- **Build Command**: Leave empty (Static site)
- **Output Directory**: Leave default (`.` or `static`)

### Step 3: Set Backend URL Rewrite (Optional)
If your Render service URL differs from `https://bolobharo-backend.onrender.com`:
- In `vercel.json`, update the destination URL:
  ```json
  {
    "source": "/api/:match*",
    "destination": "https://YOUR-ACTUAL-RENDER-URL.onrender.com/api/:match*"
  }
  ```
- Or set Environment Variable on Vercel:
  - Key: `BOLOBHARO_API_URL`
  - Value: `https://YOUR-ACTUAL-RENDER-URL.onrender.com`

### Step 4: Click Deploy
Vercel will deploy in ~15 seconds and assign a live production domain:
`https://bolobharo.vercel.app` (or `https://bolobharo-YOURNAME.vercel.app`).

---

## 🔍 Verification & Health Checks

Once both services are deployed, verify the endpoints:

1. **Backend Health Check**:
   ```bash
   curl -I https://YOUR-BACKEND.onrender.com/api/health
   ```
   *Expected Response: HTTP 200 `{"status": "healthy", "database": {"type": "postgresql", "connected": true}}`*

2. **Frontend UI**:
   - Visit: `https://YOUR-APP.vercel.app/`
   - Test microphone or type input: *"Day 3 baby weight 2.6 kg breastfeeding well"*.
   - Verify supervisor dashboard: `https://YOUR-APP.vercel.app/anm`
   - Verify presentation: `https://YOUR-APP.vercel.app/presentation`

3. **National Health Stack (ABDM FHIR R4)**:
   - `https://YOUR-APP.vercel.app/api/v1/fhir/Bundle`
