# Clip Studio

## One-time setup (Ubuntu)

Install system tools, then install the Python and Node dependencies:

```bash
sudo apt install ffmpeg python3-venv nodejs npm
python3 -m venv .venv
.venv/bin/pip install -r backend/requirements.txt
npm install
```

## Start the full app

From the project root, run this in one terminal:

```bash
npm start
```

This starts the Flask API at http://127.0.0.1:5000 and the React app at http://127.0.0.1:5173. Open the frontend URL. Press Ctrl+C in that terminal to stop both servers. Stop any separately launched Flask/Vite processes first so ports `5000` and `5173` are free.
