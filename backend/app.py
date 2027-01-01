import json
import math
import mimetypes
import re
import shutil
import subprocess
import threading
import time
import uuid
from pathlib import Path
from urllib.parse import urlparse

from faster_whisper import WhisperModel
from flask import Flask, jsonify, request, send_from_directory
from flask_cors import CORS
from werkzeug.exceptions import RequestEntityTooLarge

DEFAULT_CLIP_SECONDS = 30
MAX_CLIP_SECONDS = 180
ASPECTS = {
    "vertical": (1080, 1920),
    "square": (1080, 1080),
    "portrait": (1080, 1350),
    "landscape": (1920, 1080),
}
FRAMING_MODES = {"fit", "follow"}
MODEL_NAME = "base"
MODEL_DEVICE = "cpu"
MODEL_COMPUTE_TYPE = "int8"
BASE_DIR = Path(__file__).resolve().parent
OUT = BASE_DIR / "clips"
OUT.mkdir(exist_ok=True)
MAX_UPLOAD_SIZE = 2 * 1024 * 1024 * 1024
ALLOWED_UPLOAD_EXTENSIONS = {".mp4", ".mov", ".mkv", ".webm", ".avi"}

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = MAX_UPLOAD_SIZE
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


def cleanup_expired_files():
    while True:
        cutoff = time.time() - 60 * 60
        try:
            for path in OUT.iterdir():
                try:
                    if (path.is_file() or path.is_symlink()) and path.stat().st_mtime < cutoff:
                        path.unlink(missing_ok=True)
                except OSError:
                    app.logger.exception("Failed to remove expired media file %s", path)
        except OSError:
            app.logger.exception("Could not scan media directory for expired files")
        time.sleep(60)


threading.Thread(target=cleanup_expired_files, daemon=True).start()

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


def best_start(segs, clip_seconds):
    best, pick = -1.0, 0.0
    for seg in segs:
        start = seg["start"]
        inside = [s for s in segs if s["start"] >= start and s["end"] <= start + clip_seconds]
        if not inside:
            continue
        total = sum(score(s["text"]) for s in inside) + 2.0 * score(inside[0]["text"])
        spoken = sum(s["end"] - s["start"] for s in inside)
        total *= 0.5 + spoken / clip_seconds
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


def get_job_options(data):
    raw_seconds = data.get("clip_seconds", DEFAULT_CLIP_SECONDS) if data is not None else DEFAULT_CLIP_SECONDS
    try:
        seconds = float(raw_seconds)
    except (TypeError, ValueError):
        raise ValueError("clip_seconds must be a number from 1 to 180.") from None
    if not math.isfinite(seconds) or not 1 <= seconds <= MAX_CLIP_SECONDS:
        raise ValueError("clip_seconds must be a number from 1 to 180.")

    aspect = data.get("aspect", "vertical") if data is not None else "vertical"
    if not isinstance(aspect, str) or aspect not in ASPECTS:
        raise ValueError("aspect must be vertical, square, portrait, or landscape.")

    framing = data.get("framing", "fit") if data is not None else "fit"
    if not isinstance(framing, str) or framing not in FRAMING_MODES:
        raise ValueError("framing must be fit or follow.")
    return seconds, aspect, framing


def detect_face_positions(src, start, duration, source_width, source_height):
    import cv2
    import numpy as np

    face_detector = None
    cascade = None
    try:
        import mediapipe as mp

        face_detector = mp.solutions.face_detection.FaceDetection(
            model_selection=0,
            min_detection_confidence=0.5,
        )
    except (ImportError, AttributeError):
        cascade = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
        if cascade.empty():
            raise RuntimeError("No supported face detector could be loaded.")

    sample_count = max(1, math.ceil(duration * 4))
    command = [
        "ffmpeg", "-v", "error", "-ss", str(start), "-i", str(src),
        "-t", str(duration), "-vf", "fps=4,scale=640:-1", "-frames:v", str(sample_count),
        "-f", "image2pipe", "-vcodec", "mjpeg", "pipe:1",
    ]
    result = subprocess.run(command, capture_output=True, check=True)
    encoded_frames = result.stdout.split(b"\xff\xd9")
    positions = []
    face_found = False
    last_position = source_width / 2
    for frame_data in encoded_frames:
        if not frame_data.strip():
            continue
        frame = cv2.imdecode(np.frombuffer(frame_data + b"\xff\xd9", dtype=np.uint8), cv2.IMREAD_COLOR)
        if frame is None:
            positions.append(last_position)
            continue
        if face_detector is not None:
            detections = face_detector.process(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)).detections or []
            face_centers = [
                (
                    (detection.location_data.relative_bounding_box.xmin + detection.location_data.relative_bounding_box.width / 2) * frame.shape[1],
                    detection.location_data.relative_bounding_box.width * detection.location_data.relative_bounding_box.height,
                )
                for detection in detections
            ]
        else:
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            faces = cascade.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=5, minSize=(24, 24))
            face_centers = [(x + width / 2, width * height) for x, _y, width, height in faces]
        if face_centers:
            face_found = True
            face_center, _area = max(face_centers, key=lambda face: face[1])
            last_position = face_center * source_width / frame.shape[1]
        positions.append(last_position)

    if face_detector is not None:
        face_detector.close()

    if not face_found:
        return None

    smoothed = []
    radius = 4
    for index in range(len(positions)):
        window = positions[max(0, index - radius):min(len(positions), index + radius + 1)]
        smoothed.append(sum(window) / len(window))
    return smoothed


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
    duration_text = metadata.get("format", {}).get("duration")
    if not duration_text:
        stream_durations = [float(stream["duration"]) for stream in metadata.get("streams", []) if stream.get("duration")]
        duration_text = max(stream_durations) if stream_durations else None
    duration = float(duration_text)
    if duration <= 0:
        raise RuntimeError("The video has no usable duration.")
    return duration


def probe_video_size(path):
    result = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height", "-of", "json", str(path)],
        capture_output=True,
        text=True,
        check=True,
    )
    streams = json.loads(result.stdout).get("streams", [])
    if not streams:
        raise RuntimeError("The video has no usable video stream.")
    return int(streams[0]["width"]), int(streams[0]["height"])


def probe_media(path):
    result = subprocess.run(
        [
            "ffprobe", "-v", "error", "-show_streams", "-of", "json", str(path),
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    streams = json.loads(result.stdout).get("streams", [])
    video = next((stream for stream in streams if stream.get("codec_type") == "video"), None)
    if video is None:
        raise RuntimeError("The video has no usable video stream.")
    audio_present = any(stream.get("codec_type") == "audio" for stream in streams)
    pixel_format = video.get("pix_fmt", "")
    transfer = (video.get("color_transfer") or "").lower()
    primaries = (video.get("color_primaries") or "").lower()
    has_hdr_side_data = any(
        "mastering display" in str(item.get("side_data_type", "")).lower()
        or "content light" in str(item.get("side_data_type", "")).lower()
        for item in (video.get("side_data_list") or [])
    )
    is_hdr = transfer in {"smpte2084", "arib-std-b67"} or (primaries == "bt2020" and has_hdr_side_data)
    needs_sdr_conversion = is_hdr or "10" in pixel_format or video.get("codec_name") == "av1"
    return video, audio_present, is_hdr, needs_sdr_conversion


def _normalized(values, low_percentile=20, high_percentile=95):
    import numpy as np

    if not values:
        return []
    low, high = np.percentile(values, [low_percentile, high_percentile])
    if high - low < 1e-8:
        return [0.0] * len(values)
    return np.clip((np.asarray(values) - low) / (high - low), 0, 1).tolist()


def analyze_audio(job, src, duration, audio_path):
    import numpy as np

    run_process(
        job,
        [
            "ffmpeg", "-y", "-v", "error", "-i", str(src), "-vn",
            "-ac", "1", "-ar", "16000", "-acodec", "pcm_f32le",
            "-f", "f32le", str(audio_path),
        ],
    )
    samples = np.fromfile(audio_path, dtype="<f4")
    if samples.size == 0:
        raise RuntimeError("The source audio stream contains no samples.")
    second_count = max(1, math.ceil(duration))
    loudness = []
    samples_per_second = 16000
    for second in range(second_count):
        chunk = samples[second * samples_per_second:(second + 1) * samples_per_second]
        rms = float(np.sqrt(np.mean(chunk * chunk))) if chunk.size else 0.0
        loudness.append(20 * math.log10(max(rms, 1e-7)))

    peaks = _normalized(loudness, 20, 95)
    jumps = _normalized([abs(loudness[i] - loudness[i - 1]) for i in range(1, len(loudness))] or [0.0])
    jump_by_second = [0.0, *jumps] if len(loudness) > 1 else [0.0]
    scores = [peaks[i] + 0.8 * jump_by_second[i] for i in range(len(peaks))]
    for index in range(1, len(scores)):
        scores[index - 1] = max(scores[index - 1], peaks[index] * 0.5)
    return scores


def analyze_picture(job, src, duration, frames_path):
    import numpy as np

    run_process(
        job,
        [
            "ffmpeg", "-y", "-v", "error", "-i", str(src),
            "-vf", "fps=1,scale=160:90:flags=area,format=gray",
            "-f", "rawvideo", str(frames_path),
        ],
    )
    frame_size = 160 * 90
    raw = np.fromfile(frames_path, dtype=np.uint8)
    frames = raw[:len(raw) // frame_size * frame_size].reshape((-1, 90, 160))
    second_count = max(1, math.ceil(duration))
    motion = [0.0] * second_count
    noise = [0.0] * second_count
    if len(frames) > 1:
        for index in range(1, min(len(frames), second_count + 1)):
            previous = frames[index - 1].astype(np.float32)
            current = frames[index].astype(np.float32)
            motion[index - 1] = float(np.mean(np.abs(current - previous))) / 255.0
            # High-frequency changes without broad motion/cuts are more likely to be visual noise.
            local_average = (
                current[1:-1, :-2] + current[1:-1, 2:]
                + current[:-2, 1:-1] + current[2:, 1:-1]
            ) / 4.0
            noise[index - 1] = float(np.mean(np.abs(current[1:-1, 1:-1] - local_average))) / 255.0

    cut_output = []
    cut_pattern = re.compile(r"pts_time:([0-9]+(?:\.[0-9]+)?)")

    def collect_cuts(line):
        match = cut_pattern.search(line)
        if match:
            cut_output.append(float(match.group(1)))

    run_process(
        job,
        [
            "ffmpeg", "-v", "info", "-i", str(src),
            "-vf", "select=gt(scene\\,0.1),showinfo", "-vsync", "vfr",
            "-an", "-f", "null", "-",
        ],
        on_output=collect_cuts,
    )

    motion_scores = _normalized(motion, 20, 95)
    noise_scores = _normalized(noise, 50, 95)
    cut_scores = [0.0] * second_count
    for cut_time in cut_output:
        second = min(second_count - 1, max(0, int(cut_time)))
        cut_scores[second] = 1.0
    return [
        max(0.0, 0.7 * motion_scores[index] + cut_scores[index] - 0.25 * noise_scores[index] * (1 - cut_scores[index]))
        for index in range(second_count)
    ]


def select_viral_moment(job, src, duration, clip_seconds, segments, job_id, has_audio):
    audio_path = OUT / f"{job_id}_audio.f32"
    frames_path = OUT / f"{job_id}_frames.gray"
    audio_available = has_audio
    try:
        try:
            audio_scores = analyze_audio(job, src, duration, audio_path) if has_audio else []
        except (RuntimeError, subprocess.SubprocessError, OSError) as exc:
            app.logger.warning("Audio analysis unavailable for job %s: %s", job_id, exc)
            audio_scores = []
            audio_available = False
        picture_scores = analyze_picture(job, src, duration, frames_path)
    finally:
        audio_path.unlink(missing_ok=True)
        frames_path.unlink(missing_ok=True)

    # Keep a five-percent safety margin at both ends whenever the requested clip permits it.
    min_start = duration * 0.05
    max_start = duration - clip_seconds - duration * 0.05
    if max_start < min_start:
        midpoint = max(0.0, (duration - clip_seconds) / 2)
        min_start = max_start = midpoint
    candidates = {min_start, max_start}
    cursor = math.ceil(min_start)
    while cursor <= max_start:
        candidates.add(float(cursor))
        cursor += 1
    candidates.update(
        min(max_start, max(min_start, segment["start"]))
        for segment in segments
        if min_start <= segment["start"] <= max_start
    )

    best_score = -1.0
    best_pick = (min_start + max_start) / 2
    for start in sorted(candidates):
        check_cancelled(job)
        end = start + clip_seconds
        inside = [segment for segment in segments if segment["start"] >= start and segment["end"] <= end]
        speech_score = 0.0
        if inside:
            speech_score = sum(score(segment["text"]) for segment in inside) + 2.0 * score(inside[0]["text"])
            spoken = sum(segment["end"] - segment["start"] for segment in inside)
            speech_score *= 0.5 + spoken / clip_seconds

        first_second = max(0, int(start))
        last_second = min(math.ceil(duration), math.ceil(end))
        audio_score = sum(audio_scores[first_second:last_second])
        picture_score = sum(picture_scores[first_second:last_second])
        total = speech_score + 1.2 * audio_score + picture_score
        if total > best_score:
            best_score, best_pick = total, start

    if best_score <= 0:
        best_pick = (min_start + max_start) / 2
    if segments:
        method = "Speech, sound and picture"
    elif audio_available:
        method = "No speech found, picked the moment by sound and picture"
    else:
        method = "No speech found, picked the moment by picture"
    return best_pick, method


def validate_clip_encoding(path):
    result = subprocess.run(
        [
            "ffprobe", "-v", "error", "-select_streams", "v:0",
            "-show_entries", "stream=codec_name,pix_fmt", "-of", "json", str(path),
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    streams = json.loads(result.stdout).get("streams", [])
    if not streams or streams[0].get("codec_name") != "h264" or streams[0].get("pix_fmt") != "yuv420p":
        codec = streams[0].get("codec_name", "unknown") if streams else "missing"
        pixel_format = streams[0].get("pix_fmt", "unknown") if streams else "missing"
        raise RuntimeError(
            f"Clip compatibility check failed: expected H.264 video with yuv420p pixels, "
            f"but ffprobe found codec={codec}, pixel format={pixel_format}."
        )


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


def download_work(job_id, url=None, uploaded_path=None):
    with jobs_lock:
        job = jobs[job_id]

    try:
        if uploaded_path is not None:
            dst = OUT / f"{job_id}_full{uploaded_path.suffix.lower()}"
            check_cancelled(job)
            uploaded_path.rename(dst)
            uploaded_path = None
        else:
            dst = OUT / f"{job_id}_full.mp4"
            set_progress(job, "downloading", 0, "Downloading the full video...")

            def update_download(output_line):
                if not output_line.startswith("download:"):
                    return
                parts = output_line.removeprefix("download:").strip().split("|", 2)
                try:
                    progress = float(parts[0].strip().rstrip("%"))
                except (IndexError, ValueError):
                    return
                with job["lock"]:
                    job.update(
                        speed=parts[1].strip() if len(parts) > 1 and parts[1].strip() else None,
                        time_left=parts[2].strip() if len(parts) > 2 and parts[2].strip() else None,
                    )
                set_progress(job, "downloading", progress, f"Downloading: {progress:.1f}%")

            run_process(
                job,
                [
                    "yt-dlp",
                    "--js-runtimes", "node",
                    "-f", "bv*[height<=1080]+ba/b[height<=1080]",
                    "--merge-output-format", "mp4",
                    "--newline",
                    "--progress-template", "download:%(progress._percent_str)s|%(progress._speed_str)s|%(progress._eta_str)s",
                    "-o", str(dst),
                    url,
                ],
                on_output=update_download,
            )

        check_cancelled(job)
        if not dst.is_file():
            raise RuntimeError("The downloaded video could not be found.")
        with job["lock"]:
            job.update(
                state="done",
                stage="done",
                progress=100.0,
                file=dst.name,
                file_size=dst.stat().st_size,
                speed=None,
                time_left=None,
                message="Full video ready.",
            )
    except JobCancelled:
        cleanup_files(job_id)
        with job["lock"]:
            job.update(state="cancelled", stage="cancelled", message="Job cancelled.")
    except Exception as exc:
        cleanup_files(job_id)
        app.logger.exception("Download job %s failed", job_id)
        with job["lock"]:
            job.update(state="error", stage="error", message=str(exc) or "Download job failed.")
    finally:
        if uploaded_path is not None:
            try:
                uploaded_path.unlink(missing_ok=True)
            except OSError:
                app.logger.exception("Failed to remove uploaded video %s", uploaded_path)


def work(job_id, url=None, uploaded_path=None):
    with jobs_lock:
        job = jobs[job_id]

    src = uploaded_path or OUT / f"{job_id}_source.mp4"
    dst = f"{job_id}.mp4"
    dst_path = OUT / dst
    requested_seconds = job["clip_seconds"]
    aspect = job["aspect"]
    framing = job["framing"]
    canvas_width, canvas_height = ASPECTS[aspect]
    try:
        if uploaded_path is not None:
            set_progress(job, "transcribing", 0, "Transcribing audio...")
        else:
            extract_video_with_ytdlp(job, url, src)
        check_cancelled(job)

        duration = probe_duration(src)
        clip_seconds = min(requested_seconds, duration)
        _source_video, has_audio, is_hdr, needs_sdr_conversion = probe_media(src)
        set_progress(job, "transcribing", 0, "Transcribing audio...")
        if has_audio:
            try:
                segs = transcribe(job, src, duration)
            except JobCancelled:
                raise
            except Exception as exc:
                app.logger.warning("Speech transcription unavailable for job %s: %s", job_id, exc)
                segs = []
        else:
            segs = []
        check_cancelled(job)

        set_progress(job, "picking", 0, f"Finding the best {clip_seconds:g} seconds by speech, sound and picture...")
        start, selection_method = select_viral_moment(
            job, src, duration, clip_seconds, segs, job_id, has_audio
        )
        with job["lock"]:
            job["selection_method"] = selection_method
        set_progress(job, "picking", 100, selection_method)
        check_cancelled(job)

        set_progress(job, "cutting", 0, f"Rendering {aspect} {clip_seconds:g}s clip ({framing})...")

        def update_cut(output_line):
            if output_line.startswith("out_time_ms="):
                try:
                    elapsed = int(output_line.partition("=")[2]) / 1_000_000
                except ValueError:
                    return
                percent = min(100.0, elapsed / clip_seconds * 100.0)
                set_progress(job, "cutting", percent, f"Cutting: {percent:.1f}%")

        fade_duration = min(0.3, clip_seconds / 2)
        fade_out_start = max(0.0, clip_seconds - fade_duration)
        source_width, source_height = probe_video_size(src)
        source_aspect = source_width / source_height
        canvas_aspect = canvas_width / canvas_height
        source_matches_shape = abs(source_aspect - canvas_aspect) < 0.000001
        positions = detect_face_positions(src, start, clip_seconds, source_width, source_height) if framing == "follow" and not source_matches_shape else None
        if source_matches_shape:
            video_filter = (
                f"scale={canvas_width}:{canvas_height},fade=t=in:st=0:d={fade_duration:.3f},"
                f"fade=t=out:st={fade_out_start:.3f}:d={fade_duration:.3f}"
            )
            filter_args = ["-vf", video_filter]
        elif positions:
            ratio = canvas_width / canvas_height
            crop_width = min(source_width, int(source_height * ratio))
            crop_height = min(source_height, int(source_width / ratio))
            crop_width = max(2, crop_width - crop_width % 2)
            crop_height = max(2, crop_height - crop_height % 2)
            crop_events = []
            for index, center in enumerate(positions):
                crop_x = max(0, min(source_width - crop_width, int(center - crop_width / 2)))
                crop_events.append((index / 4, crop_x))
            crop_expr = str(crop_events[-1][1])
            for index in reversed(range(len(crop_events) - 1)):
                event_time, crop_x = crop_events[index]
                next_time, next_x = crop_events[index + 1]
                interpolated_x = f"{crop_x}+({next_x}-{crop_x})*(t-{event_time:.3f})/{next_time - event_time:.3f}"
                crop_expr = f"if(lt(t\\,{next_time:.3f})\\,{interpolated_x}\\,{crop_expr})"
            video_filter = (
                f"crop={crop_width}:{crop_height}:x='{crop_expr}':y=(ih-{crop_height})/2,"
                f"scale={canvas_width}:{canvas_height},fade=t=in:st=0:d={fade_duration:.3f},"
                f"fade=t=out:st={fade_out_start:.3f}:d={fade_duration:.3f}"
            )
            filter_args = ["-vf", video_filter]
        else:
            video_filter = (
                f"split=2[background][foreground];"
                f"[background]scale={canvas_width}:{canvas_height}:force_original_aspect_ratio=increase,"
                f"crop={canvas_width}:{canvas_height},boxblur=20:10[blurred];"
                f"[foreground]scale={canvas_width}:{canvas_height}:force_original_aspect_ratio=decrease[fit];"
                f"[blurred][fit]overlay=(W-w)/2:(H-h)/2,"
                f"fade=t=in:st=0:d={fade_duration:.3f},fade=t=out:st={fade_out_start:.3f}:d={fade_duration:.3f}[outv]"
            )
            filter_args = ["-filter_complex", video_filter, "-map", "[outv]", "-map", "0:a?"]
        sdr_filter = None
        if needs_sdr_conversion:
            sdr_filter = (
                "zscale=transfer=linear:npl=100,format=gbrpf32le,"
                "tonemap=tonemap=hable:desat=0,zscale=transfer=bt709:primaries=bt709:matrix=bt709"
                if is_hdr else "zscale=transfer=bt709:primaries=bt709:matrix=bt709"
            )
        if sdr_filter:
            if "-vf" in filter_args:
                filter_args[filter_args.index("-vf") + 1] = f"{sdr_filter},{filter_args[filter_args.index('-vf') + 1]}"
            else:
                complex_index = filter_args.index("-filter_complex")
                filter_args[complex_index + 1] = f"[0:v]{sdr_filter}[sdr];[sdr]{filter_args[complex_index + 1]}"
        if "-vf" in filter_args:
            filter_args[filter_args.index("-vf") + 1] += ",format=yuv420p"
        else:
            filter_complex_index = filter_args.index("-filter_complex")
            filter_args[filter_complex_index + 1] += ";[outv]format=yuv420p[encodedv]"
            filter_args[filter_args.index("-map") + 1] = "[encodedv]"
        audio_filter = f"afade=t=in:st=0:d={fade_duration:.3f},afade=t=out:st={fade_out_start:.3f}:d={fade_duration:.3f}"
        stream_map = ["-map", "0:v:0"] if "-vf" in filter_args else []
        if "-vf" in filter_args:
            stream_map.extend(["-map", "0:a:0?"])

        run_process(
            job,
            [
                "ffmpeg", "-y", "-loglevel", "error",
                "-ss", str(start), "-i", str(src),
                "-t", str(clip_seconds),
                *stream_map,
                *filter_args,
                *( ["-af", audio_filter] if has_audio else [] ),
                "-c:v", "libx264", "-profile:v", "high", "-level:v", "4.1",
                "-crf", "20", "-pix_fmt", "yuv420p", "-preset", "fast",
                "-vsync", "cfr", "-r", "30",
                "-c:a", "aac", "-b:a", "128k", "-ac", "2", "-ar", "44100",
                "-movflags", "+faststart",
                "-progress", "pipe:1", "-nostats",
                str(dst_path),
            ],
            on_output=update_cut,
        )
        check_cancelled(job)
        validate_clip_encoding(dst_path)
        with job["lock"]:
            if job["cancel_event"].is_set():
                raise JobCancelled()
            job.update(
                state="done",
                stage="done",
                progress=100.0,
                file=dst,
                source_file=src.name if uploaded_path is None else None,
                message=f"Done. {selection_method}. The clip starts at {start:.1f} seconds.",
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
    finally:
        if uploaded_path is not None:
            try:
                uploaded_path.unlink(missing_ok=True)
            except OSError:
                app.logger.exception("Failed to remove uploaded video %s", uploaded_path)


@app.errorhandler(400)
def bad_request(_error):
    return jsonify(error="Invalid request. Send a JSON object with a video url."), 400


@app.errorhandler(RequestEntityTooLarge)
def upload_too_large(_error):
    return jsonify(error="Video upload is too large. Maximum upload size is 2 GB."), 413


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
    if not isinstance(data, dict):
        data = {}
    url = data.get("url", "").strip() if isinstance(data, dict) and isinstance(data.get("url"), str) else ""
    parsed = urlparse(url)
    if not url or parsed.scheme not in {"http", "https"} or not parsed.netloc:
        return jsonify(error="url must be a valid http or https video link."), 400
    try:
        clip_seconds, aspect, framing = get_job_options(data)
    except ValueError as exc:
        return jsonify(error=str(exc)), 400

    job_id = uuid.uuid4().hex[:12]
    job = {
        "id": job_id,
        "kind": "clip",
        "state": "running",
        "stage": "downloading",
        "progress": 0.0,
        "message": "Queued.",
        "file": None,
        "source_file": None,
        "clip_seconds": clip_seconds,
        "aspect": aspect,
        "framing": framing,
        "cancel_event": threading.Event(),
        "process": None,
        "lock": threading.RLock(),
    }
    with jobs_lock:
        jobs[job_id] = job
    threading.Thread(target=work, args=(job_id, url), daemon=True).start()
    return jsonify(id=job_id, state="running", stage="downloading", progress=0.0), 202


@app.route("/api/upload", methods=["POST"])
def upload():
    video = request.files.get("file")
    if video is None or not video.filename:
        return jsonify(error="Choose a video file to upload."), 400

    extension = Path(video.filename).suffix.lower()
    if extension not in ALLOWED_UPLOAD_EXTENSIONS:
        allowed = ", ".join(sorted(ext.lstrip(".") for ext in ALLOWED_UPLOAD_EXTENSIONS))
        return jsonify(error=f"Unsupported video type. Choose one of: {allowed}."), 415

    try:
        clip_seconds, aspect, framing = get_job_options(request.form)
    except ValueError as exc:
        return jsonify(error=str(exc)), 400

    job_id = uuid.uuid4().hex[:12]
    upload_path = OUT / f"{job_id}_{uuid.uuid4().hex}_upload{extension}"
    try:
        video.save(upload_path)
    except OSError:
        upload_path.unlink(missing_ok=True)
        app.logger.exception("Could not save uploaded video for job %s", job_id)
        return jsonify(error="The video could not be saved. Please try again."), 500

    job = {
        "id": job_id,
        "kind": "clip",
        "state": "running",
        "stage": "transcribing",
        "progress": 0.0,
        "message": "Queued for transcription.",
        "file": None,
        "source_file": None,
        "clip_seconds": clip_seconds,
        "aspect": aspect,
        "framing": framing,
        "cancel_event": threading.Event(),
        "process": None,
        "lock": threading.RLock(),
    }
    with jobs_lock:
        jobs[job_id] = job
    threading.Thread(target=work, args=(job_id, None, upload_path), daemon=True).start()
    return jsonify(id=job_id, state="running", stage="transcribing", progress=0.0), 202


@app.route("/api/download", methods=["POST"])
def download_video():
    job_id = uuid.uuid4().hex[:12]
    uploaded_path = None
    url = None

    if request.files:
        video = request.files.get("file")
        if video is None or not video.filename:
            return jsonify(error="Choose a video file to upload."), 400
        extension = Path(video.filename).suffix.lower()
        if extension not in ALLOWED_UPLOAD_EXTENSIONS:
            allowed = ", ".join(sorted(ext.lstrip(".") for ext in ALLOWED_UPLOAD_EXTENSIONS))
            return jsonify(error=f"Unsupported video type. Choose one of: {allowed}."), 415
        uploaded_path = OUT / f"{job_id}_{uuid.uuid4().hex}_download{extension}"
        try:
            video.save(uploaded_path)
        except OSError:
            uploaded_path.unlink(missing_ok=True)
            app.logger.exception("Could not save uploaded video for download job %s", job_id)
            return jsonify(error="The video could not be saved. Please try again."), 500
        stage = "uploading"
        message = "Upload complete. Preparing your full video..."
    else:
        if not request.is_json:
            return jsonify(error="Content-Type must be application/json or multipart/form-data."), 415
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            data = {}
        url = data.get("url", "").strip() if isinstance(data.get("url"), str) else ""
        parsed = urlparse(url)
        if not url or parsed.scheme not in {"http", "https"} or not parsed.netloc:
            return jsonify(error="url must be a valid http or https video link."), 400
        stage = "downloading"
        message = "Queued."

    job = {
        "id": job_id,
        "kind": "download",
        "state": "running",
        "stage": stage,
        "progress": 0.0,
        "message": message,
        "file": None,
        "file_size": None,
        "speed": None,
        "time_left": None,
        "cancel_event": threading.Event(),
        "process": None,
        "lock": threading.RLock(),
    }
    with jobs_lock:
        jobs[job_id] = job
    threading.Thread(target=download_work, args=(job_id, url, uploaded_path), daemon=True).start()
    return jsonify(id=job_id, kind="download", state="running", stage=stage, progress=0.0), 202


@app.route("/api/status/<job_id>", methods=["GET"])
def status(job_id):
    with jobs_lock:
        job = jobs.get(job_id)
    if job is None:
        return jsonify(error="Unknown job id."), 404
    with job["lock"]:
        keys = ("id", "kind", "state", "stage", "progress", "message", "file", "source_file", "file_size", "speed", "time_left", "selection_method")
        return jsonify({key: job.get(key) for key in keys})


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


@app.route("/api/video/<name>", methods=["GET"])
def full_video(name):
    if Path(name).name != name or not re.fullmatch(r"[a-f0-9]{12}_full\.(mp4|mov|mkv|webm|avi)", name):
        return jsonify(error="Invalid full video name."), 400
    path = OUT / name
    if not path.is_file():
        return jsonify(error="Video not found."), 404
    if time.time() - path.stat().st_mtime >= 60 * 60:
        path.unlink(missing_ok=True)
        return jsonify(error="Video has expired."), 404
    mimetype = mimetypes.guess_type(name)[0] or "application/octet-stream"
    return send_from_directory(OUT, name, mimetype=mimetype, as_attachment=True, download_name=name)


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False)
