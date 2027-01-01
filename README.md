# Clip Studio

Clip Studio turns a video link or a video file on your computer into a short, vertical or landscape-ready highlight. It transcribes the source, chooses a promising moment, reframes it for a selected canvas, and renders an MP4 clip.

## Features

- Start from a public video URL or upload an MP4, MOV, MKV, WebM, or AVI file. The upload limit is 2 GB.
- Download the complete source video from a public URL or uploaded file without creating a clip. Download progress includes transfer speed and estimated time remaining; prepared full videos are removed after one hour.
- Choose 15, 30, 45, or 60 seconds, or enter a custom duration from 1 to 180 seconds. The requested duration is limited to the source video's actual duration.
- Export to one of four canvases:
	- **Vertical 9:16:** 1080 × 1920
	- **Square 1:1:** 1080 × 1080
	- **Portrait 4:5:** 1080 × 1350
	- **Landscape 16:9:** 1920 × 1080
- Choose **Fit whole video** to retain the complete source frame over a blurred background, or **Follow speaker** to detect the main face and smoothly follow it with a shape-matched crop. If face detection finds no face, rendering falls back to Fit whole video. Matching source and output aspect ratios are scaled without reframing.
- Apply 0.3-second audio and video fades, then encode H.264 MP4 with CRF 20, `yuv420p`, and faststart metadata.
- Track upload and processing progress, cancel jobs, preview results, and access recent clips for the current browser session.

## Requirements

- Linux (the setup commands below target Ubuntu), Python 3.12 recommended, Node.js/npm, and FFmpeg with `ffmpeg` and `ffprobe` on `PATH`.
- `yt-dlp` is installed as a Python dependency. URL downloads also use Node.js as the JavaScript runtime for supported sites.
- The backend requirements include Faster Whisper, MediaPipe 0.10.21, and headless OpenCV. MediaPipe is used for face detection; OpenCV's bundled Haar detector is the fallback.
- Transcription runs on CPU using the Faster Whisper `base` model by default. The model files are downloaded the first time a job needs transcription.

## Setup (Ubuntu)

From the repository root, install system tools and create the isolated Python environment:

```bash
sudo apt update
sudo apt install ffmpeg python3.12-venv nodejs npm
python3.12 -m venv .venv
./.venv/bin/python -m pip install --upgrade pip
./.venv/bin/python -m pip install -r backend/requirements.txt
npm install
```

If the system does not provide `python3.12`, install a supported Python 3.12 interpreter first. MediaPipe is pinned to 0.10.21 for compatibility with the legacy Face Detection solution API used by this project.

## Run the application

From the repository root:

```bash
npm start
```

Open <http://127.0.0.1:5173>. The command starts the Flask API at <http://127.0.0.1:5000> and the Vite development server; Vite proxies `/api` requests to Flask. Press Ctrl+C to stop both services. Ensure ports `5000` and `5173` are free before starting.

For separate terminals, start the backend with `./.venv/bin/python backend/app.py` and the frontend with `npm run dev --workspace frontend -- --host 127.0.0.1` from the repository root.

## Create a clip

1. Paste a public video URL or choose a supported local video file (drag-and-drop onto the creation card also works).
2. Select the desired clip duration, output shape, and framing mode.
3. Choose **Make my clip**. File uploads show transfer progress before transcription and rendering stages.
4. Preview the completed clip or download it from the player or recent-clips list.

For uploaded videos, the original uploaded source is deleted when its job completes, fails, or is cancelled. Downloaded URL sources and incomplete render artifacts are cleaned by the existing job lifecycle.

## API

The frontend uses these Flask endpoints:

| Endpoint | Purpose |
| --- | --- |
| `POST /api/start` | Start a URL-based job. JSON body includes `url`, `clip_seconds`, `aspect`, and `framing`. |
| `POST /api/upload` | Start a file-based job. Send multipart form data with a `file` field plus `clip_seconds`, `aspect`, and `framing` fields. |
| `POST /api/download` | Download a full video without clipping. Send a JSON `url` or multipart form data with a `file` field. |
| `GET /api/status/<job_id>` | Read job state, stage, progress, and result filenames. |
| `POST /api/cancel/<job_id>` | Request cancellation of an active job. |
| `GET /api/clip/<name>` | Stream the finished MP4 clip. |
| `GET /api/source/<name>` | Download a URL-based job's retained source file. |
| `GET /api/video/<name>` | Download a prepared full video. Full-video files expire after one hour. |

Settings accepted by both job-creation endpoints:

| Field | Accepted values | Default |
| --- | --- | --- |
| `clip_seconds` | Number from 1 through 180 | `30` |
| `aspect` | `vertical`, `square`, `portrait`, `landscape` | `vertical` |
| `framing` | `fit`, `follow` | `fit` |

Invalid settings and unsupported upload extensions return a JSON `error` message. Uploads larger than 2 GB return HTTP 413. URL-based jobs begin in the downloading stage; uploaded-file jobs skip downloading and begin with transcription.

## Project layout

- `backend/app.py` — Flask API, job lifecycle, transcription, face tracking, and FFmpeg rendering.
- `backend/requirements.txt` — Python dependencies.
- `frontend/src/` — React interface, components, hooks, and API client.
- `frontend/vite.config.js` — Development server and API proxy configuration.
- `clips/` and `backend/clips/` — Runtime-generated media directories; their contents are ignored by Git.

## Troubleshooting

- **FFmpeg/ffprobe not found:** Install FFmpeg and verify both executables are available on `PATH`.
- **Upload too large:** The Flask application accepts requests up to 2 GB. A reverse proxy or hosting platform may impose a lower independent limit.
- **Face following falls back to fit:** The selected clip may not contain a detectable face, or the source and output shapes may already match.
- **First transcription takes a while:** Faster Whisper may need to download the configured model before it can process the first job.
- **Port already in use:** Stop the other Flask/Vite instance or free ports `5000` and `5173` before running `npm start`.
