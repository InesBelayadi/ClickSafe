# ClickSafe

Phishing detection that explains itself. ClickSafe scores an email, then argues both sides:
what makes it suspicious and what speaks in its favour.

![The ClickSafe inbox scanner](docs/inbox.png)

| Home page | One email, explained |
|---|---|
| ![Home page](docs/home.png) | ![Analysis of one email](docs/analysis.png) |

## Quick start (Windows)

1. Install **[Python 3.10](https://www.python.org/downloads/release/python-31011/)** (`winget install Python.Python.3.10`)
   and **[Node.js](https://nodejs.org) 20.19 or newer**. Other Python versions will not work with the pinned packages.
2. Download this repository: **Code > Download ZIP**, then extract it. Or use `git clone`.
3. Double-click **`start.bat`**.

The first run installs everything (several minutes, about 1.5 GB). After that it starts in seconds.
The site opens at <http://localhost:8000/app/>. Choose **Try the full tool** to enter as a guest.
Guests get every page with a fictional inbox, so no account, API key or Gmail is needed.

Keep the black window open while you use ClickSafe. Close it to stop.

## Manual setup (Windows, macOS, Linux)

```bash
# 1. Website
cd frontend
cp firebase-config.example.js public/firebase-config.js
npm install
npm run build

# 2. API
cd ../clicksafe-ml
python3.10 -m venv .venv          # Windows: py -3.10 -m venv .venv
source .venv/bin/activate         # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env
python -m uvicorn app.main:app --port 8000
```

Open <http://localhost:8000/app/>. The first start downloads the MiniLM text model (about 90 MB).
In the old Windows Command Prompt, use `copy` with backslashes instead of `cp`.
Do not add `--reload` on Windows: it can leave the port in use.

To work on the site, keep the API running and use `npm run dev` in `frontend`, then open
<http://localhost:3000/app/>. Run `npm run build` to update the version the API serves.

### Docker

```bash
docker build -f clicksafe-ml/Dockerfile -t clicksafe .
docker run -p 8000:8000 -e DEMO_MODE=true clicksafe
```

The Docker build has not been tested yet.

### If something goes wrong

| Problem | Fix |
|---|---|
| "Python 3.10 is needed" | Install 3.10 next to your current Python. Both can stay. |
| Port 8000 is in use | Close the other ClickSafe window, or start the API with `--port 8001`. |
| The page is blank or old | Run `npm run build` in `frontend`, then press Ctrl+F5. |
| The page opens, but analysis fails | Wait for the model to load. <http://localhost:8000/health> must show `"model_loaded":true`. |
| No guest button | Set `DEMO_MODE=true` in `clicksafe-ml/.env` and restart. |

## Use your own accounts (optional)

### Login

Create a Firebase project, enable Email/Password and Google sign-in, fill in `frontend/public/firebase-config.js`, and set
`FIREBASE_PROJECT_ID` in `clicksafe-ml/.env`. Run `npm run build` again. Restrict the API key to your domains.
Firestore is not used.

### Gmail

Gmail needs a real login first. In Google Cloud, enable the Gmail API and create an OAuth client. Save it as `clicksafe-ml/credentials.json`.
A "Web application" client needs `http://localhost:8000` as a redirect URI; a "Desktop app" client needs nothing.
While the consent screen is in testing, add each Gmail address as a test user. Then use **Connect Gmail** in the tool.

### Optional: Ollama

Set `OLLAMA_ENABLED=true` to let a local model reword the two arguments. The verdict stays fixed.
If the model is slow or breaks the format, the built-in text is shown. In testing,
`phi3.5` took over 20 seconds and did not keep the format, so leave this off for demos.

## What it does

- **Analyze**: score, Devil's Advocate, and the signals behind the score
- **Inbox scanner**: Gmail or a sample inbox, a reason for each email, move to spam
- **Auto-scan**: background checks; reports only, unless allowed to move mail
- **Sender history**: risk over time, to catch slow-burn attacks
- **Sender profile**: writing habits of senders in the public dataset
- **Plans**: monthly limits enforced by the server; no payments

## How it fits together

```mermaid
flowchart LR
  Site[React site] -->|login| Firebase
  Site -->|token + email| API[FastAPI]
  API -->|verify token| Google[Google public keys]
  API --> F[Features + MiniLM] --> X[XGBoost] --> S[SHAP] --> D[Devil's Advocate]
  API <--> Gmail[Gmail API]
  API --> DB[(SQLite: plan, usage)]
  D -.optional.-> Ollama
```

Accuracy, data sources and known defects: [docs/MODEL.md](docs/MODEL.md).
Endpoints and examples: <http://localhost:8000/docs> while the server runs.

## What is in the repository

| Folder | Content |
|---|---|
| `frontend/` | React website and tool |
| `clicksafe-ml/app/` | API, scoring, explanations, Gmail |
| `clicksafe-ml/models/`, `data/` | The trained model and the small files it needs |
| `notebooks/` | Data collection, features, training |
| `docs/MODEL.md` | Data, results and known defects |

The training data (over 1 GB) is not included. **Sender history** and **Sender profile** come with two example
senders from the public datasets. The full versions, `sender_profiles.pkl` and `sender_history.csv`, are created by
`notebooks/04_innovative_features.ipynb` and `python scripts/build_serving_data.py`. Both need the training data.

## Tests

```
cd clicksafe-ml
pip install -r requirements-dev.txt
pytest
ruff check .
```

Tests marked `model` use the real model and are skipped when its files are missing.

## Limits

- English only. Trained on older public emails, with a known defect in the Enron part.
- Rate limits, guest sessions and auto-scan live in memory: run one server process.
- Gmail tokens are stored unencrypted in `clicksafe-ml/tokens/`. Do not host this publicly as it is.
- This is a student project. Plans, prices and accounts are placeholders, and no payment is taken.
- A low score is not proof that an email is safe.

## License

[MIT](LICENSE)
