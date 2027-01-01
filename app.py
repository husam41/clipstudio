import os
import re
import subprocess
import threading
import uuid

from flask import Flask, request, jsonify, send_from_directory, render_template_string
import whisper

CLIP_LEN = 30.0
MODEL_NAME = "small"
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "clips")
os.makedirs(OUT, exist_ok=True)

app = Flask(__name__)
jobs = {}
model = None
model_lock = threading.Lock()

HOOK = {"secret", "never", "nobody", "everyone", "truth", "mistake", "stop", "wait", "imagine", "why", "how", "biggest", "worst", "best", "shocking", "crazy", "insane", "unbelievable", "warning", "changed"}
EMO = {"love", "hate", "afraid", "scared", "amazing", "incredible", "terrible", "angry", "cried", "laughed", "died", "won", "lost", "dream", "proud", "sorry", "thank", "wow"}
PUNCH = {"but", "until", "turns", "actually", "surprise", "guess", "joke", "funny", "haha"}

PAGE = """
<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Clip maker</title>
  <style>
    body { font-family: sans-serif; max-width: 600px; margin: 40px auto; padding: 0 16px; }
    input { box-sizing: border-box; }
    #msg { min-height: 24px; }
  </style>
</head>
<body>
  <h2>Clip maker</h2>
  <input id="url" placeholder="Paste a video link" style="width:100%;padding:8px">
  <p><button id="go" style="padding:8px 16px">Make clip</button></p>
  <p id="msg"></p>
  <video id="vid" controls style="display:none;max-height:480px;width:100%"></video>
  <p><a id="dl" style="display:none">Download clip</a></p>
  <script>
    const msg = document.getElementById('msg');
    document.getElementById('go').onclick = async () => {
      const url = document.getElementById('url').value.trim();
      if (!url) { msg.textContent = 'Paste a link first.'; return; }

      msg.textContent = 'Starting...';
      const r = await fetch('/start', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({url})
      });

      if (!r.ok) {
        msg.textContent = 'Could not start the clip.';
        return;
      }

      const {id} = await r.json();
      const timer = setInterval(async () => {
        const s = await (await fetch('/status/' + id)).json();
        msg.textContent = s.message;
        if (s.state === 'done') {
          clearInterval(timer);
          const v = document.getElementById('vid');
          v.src = '/clip/' + encodeURIComponent(s.file);
          v.style.display = 'block';
          const d = document.getElementById('dl');
          d.href = '/clip/' + encodeURIComponent(s.file);
          d.download = s.file;
          d.style.display = 'inline';
        }
        if (s.state === 'error') clearInterval(timer);
      }, 1500);
    };
  </script>
</body>
</html>
"""


def score(text):
    words = re.findall(r"[a-z']+", text.lower())
    s = 2.0 * sum(w in HOOK for w in words) + 1.5 * sum(w in EMO for w in words) + 1.0 * sum(w in PUNCH for w in words)
    return s + 1.5 * text.count("?") + 1.0 * text.count("!")


def best_start(segs):
    best, pick = -1.0, 0.0
    for seg in segs:
        start = seg["start"]
        inside = [s for s in segs if s["start"] >= start and s["end"] <= start + CLIP_LEN]
        if not inside:
            continue
        total = sum(score(s["text"]) for s in inside) + 2.0 * score(inside[0]["text"])
        spoken = sum(s["end"] - s["start"] for s in inside)
        total *= 0.5 + spoken / CLIP_LEN
        if total > best:
            best, pick = total, start
    return pick


def work(job_id, url):
    global model
    job = jobs[job_id]
    src = os.path.join(OUT, job_id + "_src.mp4")
    dst = job_id + ".mp4"
    dst_path = os.path.join(OUT, dst)

    try:
        job.update(state="running", message="Downloading the video...")
        subprocess.run([
            "yt-dlp",
            "-f", "bv*[height<=1080]+ba/b",
            "--merge-output-format", "mp4",
            "-o", src,
            url
        ], check=True)

        job["message"] = "Transcribing with Whisper (this is the slow part)..."
        with model_lock:
            if model is None:
                model = whisper.load_model(MODEL_NAME)
            segs = model.transcribe(src, fp16=False)["segments"]

        if not segs:
            raise RuntimeError("No speech found in that video.")

        job["message"] = "Picking the best 30 seconds..."
        start = best_start(segs)

        job["message"] = "Cutting and cropping to vertical..."
        subprocess.run([
            "ffmpeg", "-y", "-loglevel", "error",
            "-ss", str(start), "-i", src,
            "-t", str(CLIP_LEN),
            "-vf", "crop=ih*9/16:ih,scale=1080:1920:flags=lanczos",
            "-c:v", "libx264", "-preset", "fast",
            "-c:a", "aac",
            "-movflags", "+faststart",
            dst_path
        ], check=True)

        if os.path.exists(src):
            os.remove(src)

        job.update(
            state="done",
            file=dst,
            message=f"Done. The clip starts at {start:.1f} seconds."
        )
    except Exception as e:
        if os.path.exists(src):
            os.remove(src)
        if os.path.exists(dst_path):
            os.remove(dst_path)
        job.update(state="error", message=f"Something went wrong: {e}")


@app.route("/")
def home():
    return render_template_string(PAGE)


@app.route("/start", methods=["POST"])
def start():
    data = request.get_json(silent=True) or {}
    url = (data.get("url") or "").strip()
    if not url:
        return jsonify(error="Paste a video link first."), 400

    job_id = uuid.uuid4().hex[:10]
    jobs[job_id] = {"state": "running", "message": "Queued...", "file": None}
    threading.Thread(target=work, args=(job_id, url), daemon=True).start()
    return jsonify(id=job_id)


@app.route("/status/<job_id>")
def status(job_id):
    return jsonify(jobs.get(job_id, {"state": "error", "message": "Unknown job."}))


@app.route("/clip/<name>")
def clip(name):
    return send_from_directory(OUT, name)


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000)
