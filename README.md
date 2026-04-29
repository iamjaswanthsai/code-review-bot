# 🤖 AI Code Review Bot

An intelligent code review bot that analyzes GitHub Pull Requests using **Google Gemini** and provides categorized, inline feedback covering bugs, security, performance, and best practices.

![Python](https://img.shields.io/badge/Python-3.10+-blue?logo=python)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115-009688?logo=fastapi)
![Gemini](https://img.shields.io/badge/Gemini%201.5%20Pro-4285F4?logo=google)
![GitHub](https://img.shields.io/badge/GitHub%20API-181717?logo=github)

---

## ✨ Features

| Feature | Description |
|---------|-------------|
| 🔍 **Intelligent Code Analysis** | Gemini-powered review of PR diffs |
| 📍 **Inline Comments** | Posts comments on specific lines in GitHub PRs |
| 🏷️ **Categorized Feedback** | 🐛 Bug, 🔒 Security, ⚡ Performance, 📝 Best Practice, 🎨 Style |
| 📊 **Severity Levels** | Critical, Warning, Info, Style |
| 💰 **Cost Tracking** | Token usage and cost per review |
| 📋 **Review Dashboard** | History, stats, and per-repo analytics |
| 🔗 **GitHub Webhooks** | Automatic reviews on PR open/sync |
| 🎯 **Diff-Aware** | Only reviews changed lines, not entire files |
| ⚙️ **Configurable** | Per-repo `.codereview.yml` configuration |

---

## 🏗️ Architecture

```
GitHub PR Event (webhook or manual trigger)
        │
        ▼
┌─────────────────────────────────────┐
│       FastAPI Backend               │
│  ┌─────────┐  ┌──────────────────┐  │
│  │ Webhook  │  │ Manual Review    │  │
│  │ Handler  │  │ Endpoint         │  │
│  └────┬─────┘  └────────┬────────┘  │
│       └────────┬─────────┘           │
│                ▼                     │
│  ┌──────────────────────────┐       │
│  │  GitHub API Client       │       │
│  │  (Fetch Diffs, Post)     │       │
│  └────────────┬─────────────┘       │
│               ▼                     │
│  ┌──────────────────────────┐       │
│  │  Diff Parser             │       │
│  │  (Unified → Structured)  │       │
│  └────────────┬─────────────┘       │
│               ▼                     │
│  ┌──────────────────────────┐       │
│  │  Gemini Code Analyzer    │       │
│  │  (Per-file analysis)     │       │
│  └────────────┬─────────────┘       │
│               ▼                     │
│  ┌──────────────────────────┐       │
│  │  Review Builder          │       │
│  │  (Format + Post to GH)   │       │
│  └──────────────────────────┘       │
│               │                     │
│  ┌────────────▼─────────────┐       │
│  │  SQLite (Review History) │       │
│  └──────────────────────────┘       │
└─────────────────────────────────────┘
```

---

## 🚀 Quick Start

### Prerequisites
- Python 3.10+
- [Google Gemini API key](https://aistudio.google.com/apikey)
- [GitHub Personal Access Token](https://github.com/settings/tokens) with `repo` scope

### Setup

```bash
cd code-review-bot
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# Edit .env: add GEMINI_API_KEY and GITHUB_TOKEN
uvicorn backend.main:app --reload --port 8001
```

### Usage

1. Open `http://localhost:8001`
2. Enter a GitHub repo (e.g., `owner/repo`) and PR number
3. Click **Run Review** to analyze the PR
4. View categorized feedback with severity labels
5. Optionally check "Post to GitHub" to add comments to the PR

### Webhook Setup (Optional)

For automatic reviews on PR creation:
1. Use `ngrok http 8001` to expose your server
2. In GitHub repo settings → Webhooks → Add webhook
3. Payload URL: `https://your-ngrok-url/api/webhook`
4. Content type: `application/json`
5. Secret: your `GITHUB_WEBHOOK_SECRET`
6. Events: Pull requests

---

## 📁 Project Structure

```
code-review-bot/
├── backend/
│   ├── main.py                # FastAPI entry point
│   ├── config.py              # Configuration
│   ├── routers/
│   │   ├── webhook.py         # Manual review + webhook handler
│   │   └── dashboard.py       # Review history API
│   ├── services/
│   │   ├── github_client.py   # GitHub API wrapper
│   │   ├── diff_parser.py     # Unified diff parser
│   │   └── analyzer.py        # Gemini code analysis
│   └── models/
│       ├── schemas.py         # Pydantic models
│       └── database.py        # SQLite review storage
├── frontend/
│   ├── index.html             # Dashboard UI
│   ├── style.css              # Dark theme
│   └── app.js                 # Dashboard logic
├── requirements.txt
├── .env.example
└── README.md
```

---

## 📄 License

MIT License
