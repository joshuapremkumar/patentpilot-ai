<h1 align="center">
  <img src="https://img.shields.io/badge/⚓-PatentPilot%20AI-1a56db?style=for-the-badge&logoColor=white" alt="PatentPilot AI"/>
</h1>

<p align="center">
  <strong>Autonomous patent intelligence, powered by real browser agents.</strong><br/>
  Search Google Patents · WIPO · USPTO simultaneously — then get an AI-generated IP risk report in minutes.
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.11+-3776AB?style=flat-square&logo=python&logoColor=white"/>
  <img src="https://img.shields.io/badge/Streamlit-1.35+-FF4B4B?style=flat-square&logo=streamlit&logoColor=white"/>
  <img src="https://img.shields.io/badge/TinyFish-Web%20Agent-00b4d8?style=flat-square"/>
  <img src="https://img.shields.io/badge/OpenAI-GPT--4o-412991?style=flat-square&logo=openai&logoColor=white"/>
  <img src="https://img.shields.io/badge/License-MIT-22c55e?style=flat-square"/>
  <img src="https://img.shields.io/badge/Status-Hackathon%20Build-f59e0b?style=flat-square"/>
</p>

---

## 🧭 The Problem

Every year, thousands of startups and inventors file patents that already exist — or inadvertently infringe on existing claims. A professional patent search with a law firm costs **$3,000–$8,000** and takes **2–4 weeks**.

Most teams skip it entirely and ship blind.

---

## 🚀 The Solution

**PatentPilot AI** is a fully autonomous patent research agent that:

1. **Deploys a real browser agent** (via TinyFish) to navigate live patent databases — not stale snapshots
2. **Extracts prior art** from Google Patents, WIPO PatentScope, and USPTO simultaneously
3. **Scores claim similarity** using a GPT-4o USPTO examiner persona (0.0 → 1.0 per patent)
4. **Generates an IP risk report** from a patent attorney AI persona — with a 0–100 risk score, `FILE / MODIFY / AVOID` recommendation, overlapping concept tags, and a concrete claim strategy

What used to cost $5,000 and two weeks now takes **under 5 minutes**.

---

## ✨ Key Features

| Feature | Description |
|---|---|
| 🤖 **Real Browser Automation** | TinyFish navigates live patent databases with 20+ step-by-step instructions per source |
| 🔍 **Multi-Source Search** | Parallel retrieval from Google Patents, WIPO, and USPTO in a single query |
| 📊 **AI Risk Score (0–100)** | GPT-4o patent attorney persona synthesises a numeric IP risk assessment |
| 🎯 **FILE / MODIFY / AVOID** | Clear, actionable filing recommendation with confidence level |
| 🔬 **Claim Proximity Analysis** | Per-patent similarity scores with overlapping concept and differentiator tags |
| 💡 **Claim Strategy** | Numbered list of claim amendments to reduce infringement risk |
| 🗺️ **Prior Art Landscape** | Executive summary of the prior art environment written in patent counsel voice |
| 🧹 **Deduplication** | Cross-source deduplication by patent ID with relevance-score ranking |
| 🖥️ **SaaS Dashboard UI** | Professional Streamlit UI with live pipeline tracker, risk gauge, and patent cards |

---

## 🏗️ Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                        PatentPilot AI                           │
├─────────────────────────────────────────────────────────────────┤
│                                                                 │
│   User Input (Invention Description)                           │
│          │                                                      │
│          ▼                                                      │
│   ┌──────────────────────────────────────────┐                 │
│   │          agents/tinyfish_client.py        │                 │
│   │   BrowserTaskConfig → POST /v1/agent/run  │                 │
│   │   mode: "browser" · max_steps: 50         │                 │
│   └──────────┬──────────┬──────────┬──────────┘                │
│              │          │          │                            │
│      Google Patents  WIPO PCST  USPTO PPUBS                    │
│      (22 steps)     (21 steps)  (24 steps)                     │
│              │          │          │                            │
│          ────┴──────────┴──────────┴────                       │
│                         │                                       │
│          ▼                                                      │
│   ┌──────────────────────────────────────────┐                 │
│   │       research/orchestrator.py           │                 │
│   │  NormalizedPatent · relevance_score       │                 │
│   │  deduplication by patent_id              │                 │
│   └──────────────────────┬───────────────────┘                 │
│                          │                                      │
│          ▼                                                      │
│   ┌──────────────────────────────────────────┐                 │
│   │       analysis/similarity.py             │                 │
│   │  GPT-4o USPTO Examiner persona           │                 │
│   │  similarity_score · overlapping_concepts  │                 │
│   └──────────────────────┬───────────────────┘                 │
│                          │                                      │
│          ▼                                                      │
│   ┌──────────────────────────────────────────┐                 │
│   │       analysis/risk_analyzer.py          │                 │
│   │  GPT-4o Patent Attorney persona          │                 │
│   │  risk_score · recommendation · strategy  │                 │
│   └──────────────────────┬───────────────────┘                 │
│                          │                                      │
│          ▼                                                      │
│   ┌──────────────────────────────────────────┐                 │
│   │           ui/ (Streamlit)                │                 │
│   │  Pipeline tracker · Risk gauge           │                 │
│   │  Patent cards · Claim strategy           │                 │
│   └──────────────────────────────────────────┘                 │
└─────────────────────────────────────────────────────────────────┘
```

### Module Map

```
patentpilot-ai/
├── app.py                      # Streamlit entry point — 4-stage pipeline
├── requirements.txt
├── .env.example
│
├── agents/
│   ├── tinyfish_client.py      # TinyFish REST client (submit → poll → result)
│   └── web_agent.py            # PatentWebAgent: 20-24 step instructions per source
│
├── research/
│   └── orchestrator.py         # Unified retrieval + NormalizedPatent schema
│
├── analysis/
│   ├── similarity.py           # GPT-4o per-patent similarity scoring
│   └── risk_analyzer.py        # GPT-4o IP risk report + RiskReport dataclass
│
├── ui/
│   ├── components.py           # Reusable components: tracker, gauge, banners
│   └── results_view.py         # Results dashboard: cards, metrics, expanders
│
├── config/
│   └── settings.py             # Environment-driven config with validation
│
└── utils/
    ├── helpers.py              # String utilities: clean_whitespace, truncate
    └── logger.py               # JSON structured logger
```

---

## 🎬 Demo

> **Live demo:** *(deploy to Streamlit Cloud and paste URL here)*

**Example query:**
```
A wireless intraoral scanner that uses structured blue light and AI-based 3D reconstruction
to generate real-time dental models without physical impressions, integrated with
cloud-based CAD/CAM workflows for same-day crown fabrication.
```

**Expected output:**
- 10–15 prior art patents retrieved across all three databases
- Per-patent similarity scores (0–100%)
- Risk score, e.g. `72/100 — HIGH RISK`
- Recommendation: `MODIFY & FILE` with numbered claim strategy

---

## ⚙️ Local Setup

### Prerequisites

- Python 3.11+
- A [TinyFish API key](https://tinyfish.io) *(required — drives the live browser agent)*
- An OpenAI API key *(optional — enables deep AI analysis; falls back to rule-based scoring)*

### 1. Clone the repository

```bash
git clone https://github.com/YOUR_USERNAME/patentpilot-ai.git
cd patentpilot-ai
```

### 2. Create a virtual environment

```bash
python -m venv .venv
source .venv/bin/activate        # macOS / Linux
.venv\Scripts\activate           # Windows
```

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

### 4. Configure environment variables

```bash
cp .env.example .env
```

Open `.env` and fill in your keys:

```env
TINYFISH_API_KEY=tf_live_xxxxxxxxxxxxxxxxxxxx
OPENAI_API_KEY=sk-xxxxxxxxxxxxxxxxxxxxxxxx   # optional
```

### 5. Run the app

```bash
streamlit run app.py
```

The app opens at **http://localhost:8501** 🎉

---

## ☁️ Deploy to Streamlit Cloud

1. Push this repo to GitHub (see [GitHub Setup](#-github-setup) below)
2. Go to [share.streamlit.io](https://share.streamlit.io) → **New app**
3. Select your repo → Branch: `main` → Main file: `app.py`
4. Click **Advanced settings** → **Secrets** and add:

```toml
TINYFISH_API_KEY = "tf_live_xxxxxxxxxxxxxxxxxxxx"
OPENAI_API_KEY  = "sk-xxxxxxxxxxxxxxxxxxxxxxxx"
```

5. Click **Deploy** — your public URL is live in ~60 seconds

---

## 🐙 GitHub Setup

Run these commands from inside the project directory:

```bash
# 1. Initialise git
git init

# 2. Stage all files
git add .

# 3. Create the initial commit
git commit -m "feat: initial PatentPilot AI — autonomous patent intelligence agent"

# 4. Rename default branch to main
git branch -M main

# 5. Create a new repo on GitHub (via CLI — install gh first: https://cli.github.com)
gh repo create patentpilot-ai --public --description "Autonomous patent research agent powered by TinyFish + GPT-4o"

# 6. Link and push
git remote add origin https://github.com/YOUR_USERNAME/patentpilot-ai.git
git push -u origin main
```

### Verify the repo is live

```bash
# Opens your new GitHub repo in the browser
gh repo view --web
```

Or visit: `https://github.com/YOUR_USERNAME/patentpilot-ai`

---

## 🌍 Why This Matters

Patent research is a **$14 billion industry** dominated by large law firms and enterprise tools like Derwent and PatSnap — none of which are accessible to early-stage founders, solo inventors, or developers.

PatentPilot AI changes that.

By combining **real autonomous browser automation** (TinyFish) with **LLM-powered legal reasoning** (GPT-4o), we can deliver professional-grade prior art analysis to anyone with an API key — in minutes, not weeks.

This is not a patent database wrapper. This is a **live browsing agent** that navigates the same URLs a human researcher would, extracts the same data, and synthesises the same conclusions — at machine speed.

---

## 🗺️ Roadmap

| Phase | Feature | Status |
|---|---|---|
| **v1.0** | Multi-source browser agent (Google Patents, WIPO, USPTO) | ✅ Complete |
| **v1.0** | GPT-4o similarity + risk analysis | ✅ Complete |
| **v1.0** | SaaS dashboard UI with pipeline tracker | ✅ Complete |
| **v1.1** | PDF export of full IP risk report | 🔜 Planned |
| **v1.1** | Espacenet + EPO database support | 🔜 Planned |
| **v1.2** | Patent claim diff editor (suggest exact claim rewrites) | 🔜 Planned |
| **v1.2** | Multi-query comparison (compare 2 inventions) | 🔜 Planned |
| **v2.0** | IP portfolio monitoring (watch list + alerting) | 💡 Concept |
| **v2.0** | Attorney API integration (file directly from app) | 💡 Concept |
| **v2.0** | White-label SaaS for law firms | 💡 Concept |

---

## 🔧 Environment Variables Reference

| Variable | Required | Default | Description |
|---|---|---|---|
| `TINYFISH_API_KEY` | ✅ Yes | — | TinyFish Web Agent API key |
| `TINYFISH_BASE_URL` | No | `https://api.tinyfish.io/v1` | TinyFish API endpoint |
| `TINYFISH_TIMEOUT` | No | `300` | Max seconds to wait per browser task |
| `OPENAI_API_KEY` | No | — | OpenAI key (enables AI analysis; rule-based fallback if absent) |
| `AI_MODEL` | No | `gpt-4o-mini` | OpenAI model for similarity + risk analysis |
| `MAX_RESULTS_PER_SOURCE` | No | `5` | Max patents to extract per database |
| `LOG_LEVEL` | No | `INFO` | Logging verbosity: DEBUG / INFO / WARNING |

---

## 📄 License

This project is licensed under the **MIT License** — see [LICENSE](LICENSE) for details.

---

## 🙌 Built With

- [TinyFish](https://tinyfish.io) — real browser-based web agent API
- [Streamlit](https://streamlit.io) — Python web app framework
- [OpenAI GPT-4o](https://openai.com) — LLM for patent analysis
- [Google Patents](https://patents.google.com) · [WIPO PatentScope](https://patentscope.wipo.int) · [USPTO PPUBS](https://ppubs.uspto.gov)

---

<p align="center">
  Made with ⚓ by the PatentPilot AI team &nbsp;·&nbsp;
  <a href="https://tinyfish.io">Powered by TinyFish</a>
</p>
