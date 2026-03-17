# 🚌 Bus-Detect — AI Detection with Roboflow Workflow

Full-stack app using **Roboflow** (inference-sdk) to run a serverless workflow and detect objects. Each detection includes **width** and **height** (pixels; optional cm with reference size).

## Stack
| Layer    | Technology                    |
|----------|-------------------------------|
| Backend  | Python · Flask · inference-sdk |
| Frontend | HTML · CSS · Vanilla JS       |
| AI       | Roboflow Serverless Workflow  |

---

## Quick Start

### 1. Python version
**Use Python 3.8–3.12.** The `inference-sdk` package does not support Python 3.13 yet. If you have 3.13, create a venv with 3.11:
```bash
python3.11 -m venv backend/venv
backend/venv/bin/pip install -r backend/requirements.txt
```

### 2. Configure backend
Edit `backend/.env`:
```
ROBOFLOW_API_KEY=your_api_key
ROBOFLOW_SERVER_URL=https://serverless.roboflow.com
ROBOFLOW_WORKFLOW_WORKSPACE=your-workspace
ROBOFLOW_WORKFLOW_ID=your-workflow-id
```

### 3. Install and run backend
```bash
cd backend
pip install -U inference-sdk
pip install -r requirements.txt
python app.py
# → http://localhost:5000
```

### 4. Run frontend
```bash
npm run dev:frontend
# → http://localhost:5500
```

---

## API

| Method | Path    | Description        |
|--------|--------|--------------------|
| GET    | /      | Status             |
| GET    | /health| Config status      |
| POST   | /detect| Run workflow on image (multipart `image` file) |

Each prediction in the response includes `width` and `height` (pixels). The frontend can show them in **cm** if you set the optional “Real-world size” (image width/height in cm).

---

## Project Structure
```
Bus-Detect/
├── backend/
│   ├── app.py             Flask + inference_sdk run_workflow
│   ├── requirements.txt  flask, flask-cors, python-dotenv, inference-sdk
│   └── .env               API key, workspace, workflow id
└── frontend/
    ├── index.html         Upload, optional ref dimensions (cm), results
    ├── style.css          Styles
    └── script.js          Detection UI, width/height per object
```
