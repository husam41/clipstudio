import json
import re
import shutil
import subprocess
import threading
import uuid
from pathlib import Path
from urllib.parse import urlparse

from faster_whisper import WhisperModel
from flask import Flask, jsonify, request, send_from_directory
from flask_cors import CORS

CLIP_LEN = 30.0
MODEL_NAME = "base"
MODEL_DEVICE = "cpu"
MODEL_COMPUTE_TYPE = "int8"
BASE_DIR = Path(__file__).resolve().parent
OUT = BASE_DIR / "clips"
OUT.mkdir(exist_ok=True)

app = Flask(__name__)
CORS(
    app,
    resources={r"/api/*": {"origins": ["http://localhost:5173", "http://127.0.0.1:5173"]}},
    methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Content-Type"],
)

jobs = {}
jobs_lock = threading.Lock()
model = None
model_lock = threading.Lock()

HOOK = {"secret", "never", "nobody", "everyone", "truth", "mistake", "stop", "wait", "imagine", "why", "how", "biggest", "worst", "best", "shocking", "crazy", "insane", "unbelievable", "warning", "changed"}
EMO = {"love", "hate", "afraid", "scared", "amazing", "incredible", "terrible", "angry", "cried", "laughed", "died", "won", "lost", "dream", "proud", "sorry", "thank", "wow"}
PUNCH = {"but", "until", "turns", "actually", "surprise", "guess", "joke", "funny", "haha"}


def score(text):
    words = re.findall(r"[a-z']+", text.lower())
    value = (
        2.0 * sum(word in HOOK for word in words)
        + 1.5 * sum(word in EMO for word in words)
        + sum(word in PUNCH for word in words)
    )
    return value + 1.5 * text.count("?") + text.count("!")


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


def set_progress(job, stage, progress, message):
    with job["lock"]:
        if not job["cancel_event"].is_set():
            job.update(stage=stage, progress=round(max(0.0, min(100.0, progress)), 1), message=message)


def check_cancelled(job):
    if job["cancel_event"].is_set():
        raise JobCancelled()


class JobCancelled(Exception):
    pass


def cleanup_files(job_id):
    for path in OUT.glob(f"{job_id}*"):
        try:
            if path.is_file() or path.is_symlink():
                path.unlink(missing_ok=True)
            elif path.is_dir():
                shutil.rmtree(path, ignore_errors=True)
        except OSError:
            app.logger.exception("Failed to remove temporary job file %s", path)


def terminate_process(job, process):
    with job["lock"]:
        job["process"] = process
        should_stop = job["cancel_event"].is_set()
    if should_stop and process.poll() is None:
        process.terminate()


def run_process(job, args, *, on_output=None):
    check_cancelled(job)
    process = subprocess.Popen(
        args,
        stdout=subprocess.PIPE if on_output else subprocess.DEVNULL,
        stderr=subprocess.STDOUT if on_output else subprocess.DEVNULL,
        text=True,
        bufsize=1,
    )
    terminate_process(job, process)
    try:
        output_lines = []
        if on_output:
            from queue import Empty, Queue

            output_queue = Queue()

            def read_output():
                assert process.stdout is not None
                for output_line in process.stdout:
                    output_queue.put(output_line)
                output_queue.put(None)

            threading.Thread(target=read_output, daemon=True).start()
            output_open = True
        while process.poll() is None or (on_output and output_open):
            if job["cancel_event"].wait(0.1):
                if process.poll() is None:
                    process.terminate()
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()
                raise JobCancelled()
            if on_output:
                try:
                    output_line = output_queue.get_nowait()
                    if output_line is None:
                        output_open = False
                    else:
                        output_lines.append(output_line.strip())
                        if len(output_lines) > 40:
                            output_lines.pop(0)
                        on_output(output_line.strip())
                except Empty:
                    pass
        if process.poll() is None:
            process.wait()
        if process.returncode:
            details = "\n".join(output_lines[-10:])
            raise RuntimeError(details or f"External process failed with exit code {process.returncode}.")
    finally:
        with job["lock"]:
            if job["process"] is process:
                job["process"] = None
    check_cancelled(job)


def probe_duration(path):
    result = subprocess.run(
        [
            "ffprobe", "-v", "error",
            "-show_entries", "format=duration:stream=codec_type,duration",
            "-of", "json", str(path),
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    metadata = json.loads(result.stdout)
    audio_streams = [stream for stream in metadata.get("streams", []) if stream.get("codec_type") == "audio"]
    duration_text = audio_streams[0].get("duration") if audio_streams else None
    duration = float(duration_text or metadata["format"]["duration"])
    if duration <= 0:
        raise RuntimeError("The downloaded video has no usable duration.")
    return duration


def extract_video_with_ytdlp(job, url, output_path):
    set_progress(job, "downloading", 0, "Downloading the video...")

    def update_download(output_line):
        if output_line.startswith("download:"):
            try:
                percent = float(output_line.removeprefix("download:").strip().rstrip("%"))
            except ValueError:
                return
            set_progress(job, "downloading", percent, f"Downloading: {percent:.1f}%")

    run_process(
        job,
        [
            "yt-dlp",
            "--js-runtimes", "node",
            "-f", "bv*[height<=720]+ba/b[height<=720]",
            "--merge-output-format", "mp4",
            "--newline",
            "--progress-template", "download:%(progress._percent_str)s",
            "-o", str(output_path),
            url,
        ],
        on_output=update_download,
    )
    check_cancelled(job)
    set_progress(job, "downloading", 100, "Download complete.")


def transcribe(job, src, duration):
    global model
    with model_lock:
        check_cancelled(job)
        if model is None:
            model = WhisperModel(MODEL_NAME, device=MODEL_DEVICE, compute_type=MODEL_COMPUTE_TYPE)

        segments, _info = model.transcribe(str(src), vad_filter=True)
        output = []
        for segment in segments:
            check_cancelled(job)
            data = {
                "start": float(segment.start),
                "end": float(segment.end),
                "text": segment.text,
            }
            output.append(data)
            percent = (data["end"] / duration) * 100.0
            set_progress(
                job,
                "transcribing",
                percent,
                f"Transcribing: {min(percent, 100.0):.1f}%",
            )
        return output


def work(job_id, url):
    with jobs_lock:
        job = jobs[job_id]

    src = OUT / f"{job_id}_source.mp4"
    dst = f"{job_id}.mp4"
    dst_path = OUT / dst
    try:
        extract_video_with_ytdlp(job, url, src)
        check_cancelled(job)

        duration = probe_duration(src)
        set_progress(job, "transcribing", 0, "Transcribing audio...")
        segs = transcribe(job, src, duration)
        check_cancelled(job)
        if not segs:
            raise RuntimeError("No speech found in the downloaded video.")

        set_progress(job, "picking", 0, "Picking the best 30 seconds...")
        start = best_start(segs)
        set_progress(job, "picking", 100, "Clip window selected.")
        check_cancelled(job)

        set_progress(job, "cutting", 0, "Cutting and cropping to vertical...")

        def update_cut(output_line):
            if output_line.startswith("out_time_ms="):
                try:
                    elapsed = int(output_line.partition("=")[2]) / 1_000_000
                except ValueError:
                    return
                percent = min(100.0, elapsed / CLIP_LEN * 100.0)
                set_progress(job, "cutting", percent, f"Cutting: {percent:.1f}%")

        run_process(
            job,
            [
                "ffmpeg", "-y", "-loglevel", "error",
                "-ss", str(start), "-i", str(src),
                "-t", str(CLIP_LEN),
                "-vf", "crop=ih*9/16:ih,scale=1080:1920",
                "-c:v", "libx264", "-preset", "fast",
                "-c:a", "aac", "-movflags", "+faststart",
                "-progress", "pipe:1", "-nostats",
                str(dst_path),
            ],
            on_output=update_cut,
        )
        check_cancelled(job)
        with job["lock"]:
            if job["cancel_event"].is_set():
                raise JobCancelled()
            job.update(
                state="done",
                stage="done",
                progress=100.0,
                file=dst,
                source_file=src.name,
                message=f"Done. The clip starts at {start:.1f} seconds.",
            )
    except JobCancelled:
        cleanup_files(job_id)
        with job["lock"]:
            job.update(state="cancelled", stage="cancelled", message="Job cancelled.")
    except Exception as exc:
        cleanup_files(job_id)
        app.logger.exception("Clip job %s failed", job_id)
        with job["lock"]:
            job.update(state="error", stage="error", message=str(exc) or "Job failed.")


@app.errorhandler(400)
def bad_request(_error):
    return jsonify(error="Invalid request. Send a JSON object with a video url."), 400


@app.errorhandler(404)
def not_found(_error):
    return jsonify(error="API route or resource not found."), 404


@app.errorhandler(405)
def method_not_allowed(_error):
    return jsonify(error="Method not allowed for this API route."), 405


@app.errorhandler(500)
def internal_server_error(_error):
    return jsonify(error="Internal server error."), 500


@app.route("/api/start", methods=["POST"])
def start():
    if not request.is_json:
        return jsonify(error="Content-Type must be application/json."), 415
    data = request.get_json(silent=True)
    url = data.get("url", "").strip() if isinstance(data, dict) and isinstance(data.get("url"), str) else ""
    parsed = urlparse(url)
    if not url or parsed.scheme not in {"http", "https"} or not parsed.netloc:
        return jsonify(error="url must be a valid http or https video link."), 400

    job_id = uuid.uuid4().hex[:12]
    job = {
        "id": job_id,
        "state": "running",
        "stage": "downloading",
        "progress": 0.0,
        "message": "Queued.",
        "file": None,
        "source_file": None,
        "cancel_event": threading.Event(),
        "process": None,
        "lock": threading.RLock(),
    }
    with jobs_lock:
        jobs[job_id] = job
    threading.Thread(target=work, args=(job_id, url), daemon=True).start()
    return jsonify(id=job_id, state="running", stage="downloading", progress=0.0), 202


@app.route("/api/status/<job_id>", methods=["GET"])
def status(job_id):
    with jobs_lock:
        job = jobs.get(job_id)
    if job is None:
        return jsonify(error="Unknown job id."), 404
    with job["lock"]:
        return jsonify({key: job[key] for key in ("id", "state", "stage", "progress", "message", "file", "source_file")})


@app.route("/api/cancel/<job_id>", methods=["POST"])
def cancel(job_id):
    with jobs_lock:
        job = jobs.get(job_id)
    if job is None:
        return jsonify(error="Unknown job id."), 404

    with job["lock"]:
        if job["state"] in {"done", "error", "cancelled"}:
            return jsonify(error=f"Job is already {job['state']}."), 409
        job["cancel_event"].set()
        job.update(state="cancelling", message="Cancellation requested.")
        process = job["process"]

    if process is not None and process.poll() is None:
        process.terminate()
    return jsonify(id=job_id, state="cancelling", message="Cancellation requested."), 202


@app.route("/api/clip/<name>", methods=["GET"])
def clip(name):
    if Path(name).name != name or not name.endswith(".mp4"):
        return jsonify(error="Invalid clip name."), 400
    path = OUT / name
    if not path.is_file():
        return jsonify(error="Clip not found."), 404
    return send_from_directory(OUT, name, mimetype="video/mp4")


@app.route("/api/source/<name>", methods=["GET"])
def source_video(name):
    if Path(name).name != name or not re.fullmatch(r"[a-f0-9]{12}_source\.mp4", name):
        return jsonify(error="Invalid source video name."), 400
    path = OUT / name
    if not path.is_file():
        return jsonify(error="Source video not found."), 404
    return send_from_directory(OUT, name, mimetype="video/mp4", as_attachment=True)


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False)
