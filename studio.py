import argparse
from concurrent.futures import ThreadPoolExecutor
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import math
import os
from pathlib import Path
import re
import shutil
import socket
from time import sleep, time
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4
import webbrowser

import media


ROOT = media.ROOT
WEB = ROOT / "web"
LIBRARY = Path(os.environ.get("CLIP_STUDIO_MEDIA", ROOT / ".media")).resolve()
WORK = ThreadPoolExecutor(max_workers=1)
TYPES = {".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8",
         ".js": "text/javascript; charset=utf-8", ".png": "image/png", ".jpg": "image/jpeg",
         ".webp": "image/webp", ".mp4": "video/mp4", ".media": "video/mp4"}
ASSETS = {"/": "index.html", "/studio.css": "studio.css", "/studio.js": "studio.js",
          "/preview.webp": "preview.webp"}
FORMATS = {".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v", ".ts", ".flv"}
UPLOAD_LIMIT = 30 * 1024**3


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def save(path, data):
    pending = path.with_suffix(".tmp")
    pending.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    for attempt in range(20):
        try:
            pending.replace(path)
            return
        except PermissionError:
            if attempt == 19:
                raise
            sleep(.025)


def analyze(folder):
    path = folder / "project.json"
    project = read(path)

    def progress(percent, message):
        project.update(status="processing", progress=percent, message=message)
        save(path, project)

    try:
        progress(2, "Reading the recording")
        project.update(media.analyze(folder, project, progress))
        project.update(status="ready", progress=100, message="Clips ready")
    except Exception as exc:
        project.update(status="error", message=str(exc) or "Video analysis failed.")
    save(path, project)


def export(folder, project, edit, key):
    path = folder / f"{key}.json"
    try:
        media.render(folder, project, edit, key)
        save(path, {"status": "ready", "file": f"{key}.mp4"})
    except Exception as exc:
        save(path, {"status": "error", "message": str(exc) or "Render failed."})


def generate_captions(folder, project, start, end, key):
    path = folder / f"{key}.json"
    try:
        cues, warning = media.transcript(folder, project, lambda *_: None, start, end)
        if warning:
            raise RuntimeError(warning)
        save(path, {"status": "ready", "captions": media.captions_in_range(cues, start, end)})
    except Exception as exc:
        save(path, {"status": "error", "message": str(exc) or "Caption generation failed."})


def number(value, low, high):
    if (type(value) not in (int, float) or not math.isfinite(value) or not low <= value <= high):
        raise ValueError("A time or style value is out of range.")
    return value


def clip_times(edit, duration):
    if not isinstance(edit, dict):
        raise ValueError("The clip settings are missing.")
    start = number(edit.get("start"), 0, duration)
    end = number(edit.get("end"), start, duration)
    if end - start < min(.05, duration) - .0001:
        raise ValueError("Clip out must be after clip in.")
    if end - start > 600:
        raise ValueError("Choose a clip of 10 minutes or less.")
    return start, end


def caption_color(value):
    if not isinstance(value, str) or not re.fullmatch(r"#[0-9a-fA-F]{6}", value):
        raise ValueError("The caption color is invalid.")
    return value


def validate_edit(edit, duration):
    start, end = clip_times(edit, duration)
    if not isinstance(edit.get("style"), dict):
        raise ValueError("The caption style is missing.")
    crop = number(edit.get("crop"), 0, 100)
    style = edit["style"]
    if style.get("font") not in media.FONTS or style.get("position") not in ("top", "middle", "bottom", "custom"):
        raise ValueError("The caption style is invalid.")
    style = {"font": style["font"], "position": style["position"], "color": caption_color(style.get("color")),
             "outline_color": caption_color(style.get("outline_color", "#000000")),
             "x": number(style.get("x", 50), 0, 100), "y": number(style.get("y", 50), 0, 100),
             "size": number(style.get("size"), 32, 110), "outline": number(style.get("outline"), 0, 12)}
    captions = edit.get("captions")
    if not isinstance(captions, list) or len(captions) > 500:
        raise ValueError("Each clip can contain up to 500 captions.")
    clean = []
    for cue in captions:
        if not isinstance(cue, dict) or not isinstance(cue.get("text"), str):
            raise ValueError("A caption is invalid.")
        text = cue["text"]
        if len(text) > 500 or any(ord(char) < 32 and char not in "\r\n\t" for char in text):
            raise ValueError("Keep each caption under 500 characters and use plain text.")
        left = number(cue.get("start"), 0, duration)
        right = number(cue.get("end"), left, duration)
        if text.strip() and right <= left:
            raise ValueError("Each caption needs an end time after its start time.")
        if text.strip() and left < end and right > start:
            marks = cue.get("highlights", [])
            if not isinstance(marks, list) or len(marks) > 50:
                raise ValueError("Each caption can contain up to 50 word highlights.")
            highlights = []
            cursor = 0
            for mark in marks:
                if (not isinstance(mark, dict) or type(mark.get("start")) is not int
                        or type(mark.get("end")) is not int or not cursor <= mark["start"] < mark["end"] <= len(text)):
                    raise ValueError("The caption highlight range is invalid.")
                highlights.append({"start": mark["start"], "end": mark["end"], "color": caption_color(mark.get("color"))})
                cursor = mark["end"]
            clean.append({"start": max(left, start), "end": min(right, end), "text": text, "highlights": highlights})
    return {"start": start, "end": end, "crop": crop, "style": style, "captions": clean}


class Studio(BaseHTTPRequestHandler):
    def reply(self, data, status=HTTPStatus.OK):
        body = json.dumps(data, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def file(self, path, download=False):
        if not path.is_file():
            self.send_error(HTTPStatus.NOT_FOUND)
            return
        length = path.stat().st_size
        first, last = 0, length - 1
        header = self.headers.get("Range")
        status = HTTPStatus.OK
        if header:
            match = re.fullmatch(r"bytes=(\d{0,20})-(\d{0,20})", header)
            if match and (match[1] or match[2]):
                if match[1]:
                    first = int(match[1])
                    if match[2]:
                        last = min(last, int(match[2]))
                else:
                    first = max(0, length - int(match[2]))
            else:
                first = length
            if first > last:
                self.send_response(HTTPStatus.REQUESTED_RANGE_NOT_SATISFIABLE)
                self.send_header("Content-Range", f"bytes */{length}")
                self.end_headers()
                return
            status = HTTPStatus.PARTIAL_CONTENT
        self.send_response(status)
        self.send_header("Content-Type", TYPES[path.suffix])
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Length", str(last - first + 1))
        self.send_header("Accept-Ranges", "bytes")
        if status == HTTPStatus.PARTIAL_CONTENT:
            self.send_header("Content-Range", f"bytes {first}-{last}/{length}")
        if download:
            self.send_header("Content-Disposition", 'attachment; filename="studio-clip.mp4"')
        self.end_headers()
        if self.command == "HEAD":
            return
        with path.open("rb") as source:
            source.seek(first)
            remaining = last - first + 1
            try:
                while remaining:
                    data = source.read(min(remaining, 256 * 1024))
                    if not data:
                        break
                    self.wfile.write(data)
                    remaining -= len(data)
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                pass

    def local(self):
        port = self.server.server_port
        hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}
        host = self.headers.get("Host")
        origin = self.headers.get("Origin")
        if host not in hosts or (origin and origin != f"http://{host}"):
            self.send_error(HTTPStatus.FORBIDDEN)
            return False
        return True

    def do_GET(self):
        if not self.local():
            return
        path = urlsplit(self.path).path
        if path in ASSETS:
            return self.file(WEB / ASSETS[path])
        if path == "/api/projects":
            records = [read(file) for file in LIBRARY.glob("*/project.json")]
            keys = ("id", "name", "status")
            return self.reply([{k: item[k] for k in keys}
                               for item in sorted(records, key=lambda x: x["created"], reverse=True)])
        match = re.fullmatch(r"/api/projects/([a-f0-9]{32})(?:/([^/]+))?", path)
        if match:
            folder = LIBRARY / match[1]
            project_path = folder / "project.json"
            if project_path.is_file():
                item = match[2]
                project = read(project_path)
                if not item:
                    return self.reply(project)
                if item == "source" and project["status"] == "ready":
                    return self.file(folder / project["preview"])
                if re.fullmatch(r"clip-[1-6]\.jpg", item):
                    return self.file(folder / item)
                if re.fullmatch(r"render-[a-f0-9]{32}\.mp4", item):
                    return self.file(folder / item, download=True)
                if re.fullmatch(r"(?:render|captions)-[a-f0-9]{32}\.json", item) and (folder / item).is_file():
                    return self.reply(read(folder / item))
        self.send_error(HTTPStatus.NOT_FOUND)

    def do_HEAD(self):
        self.do_GET()

    def do_POST(self):
        if not self.local():
            return
        if self.headers.get("X-Clip-Studio") != "1":
            return self.reply({"error": "Use the editor to submit files."}, HTTPStatus.FORBIDDEN)
        try:
            request = urlsplit(self.path)
            size = int(self.headers.get("Content-Length", "0"))
            if request.path == "/api/projects":
                options = parse_qs(request.query)
                auto_captions = options.get("captions", ["on"])[0]
                if auto_captions not in {"on", "off"}:
                    raise ValueError("Caption generator must be on or off.")
                return self.upload(size, options.get("name", [""])[0], auto_captions == "on")
            match = re.fullmatch(r"/api/projects/([a-f0-9]{32})/(export|captions)", request.path)
            if not match or not (LIBRARY / match[1] / "project.json").is_file():
                return self.reply({"error": "Project not found."}, HTTPStatus.NOT_FOUND)
            if not 0 < size <= 2_000_000:
                raise ValueError("The clip settings are too large or missing.")
            folder = LIBRARY / match[1]
            project = read(folder / "project.json")
            if project["status"] != "ready":
                raise ValueError("The recording is still being processed.")
            payload = json.loads(self.rfile.read(size))
            if match[2] == "captions":
                start, end = clip_times(payload, project["duration"])
                key = f"captions-{uuid4().hex}"
                work = (generate_captions, folder, project, start, end, key)
            else:
                edit = validate_edit(payload, project["duration"])
                key = f"render-{uuid4().hex}"
                work = (export, folder, project, edit, key)
            save(folder / f"{key}.json", {"status": "processing"})
            WORK.submit(*work)
            return self.reply({"job": f"{key}.json"}, HTTPStatus.ACCEPTED)
        except (ValueError, OverflowError) as exc:
            self.reply({"error": str(exc)}, HTTPStatus.BAD_REQUEST)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, socket.timeout):
            pass
        except OSError as exc:
            self.reply({"error": str(exc)}, HTTPStatus.INTERNAL_SERVER_ERROR)

    def upload(self, size, name, auto_captions):
        filename = name.replace("\\", "/").rsplit("/", 1)[-1]
        if not filename or len(filename) > 240 or Path(filename).suffix.lower() not in FORMATS:
            raise ValueError("Choose an MP4, MOV, MKV, WebM, AVI, M4V, TS, or FLV recording.")
        if not 0 < size <= UPLOAD_LIMIT:
            raise ValueError("Choose a recording under 30 GB.")
        if shutil.disk_usage(LIBRARY).free < size + 100 * 1024**2:
            raise ValueError("Free up space before uploading this recording.")
        key = uuid4().hex
        folder = LIBRARY / key
        folder.mkdir()
        try:
            with (folder / "input.media").open("wb") as target:
                remaining = size
                self.connection.settimeout(120)
                while remaining:
                    data = self.rfile.read(min(1024 * 1024, remaining))
                    if not data:
                        raise ValueError("The upload ended before the file was received.")
                    target.write(data)
                    remaining -= len(data)
            project = {"id": key, "name": filename, "created": time(), "auto_captions": auto_captions,
                       "status": "queued", "progress": 0, "message": "Waiting to analyze"}
            save(folder / "project.json", project)
        except Exception:
            shutil.rmtree(folder)
            raise
        WORK.submit(analyze, folder)
        return self.reply(project, HTTPStatus.ACCEPTED)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", default=8765, type=int)
    parser.add_argument("--open", action="store_true", help="Open the studio in your browser")
    args = parser.parse_args()
    media.binary("ffmpeg")
    media.binary("ffprobe")
    LIBRARY.mkdir(exist_ok=True, parents=True)
    with ThreadingHTTPServer(("127.0.0.1", args.port), Studio) as server:
        for path in LIBRARY.glob("*/project.json"):
            if read(path)["status"] in {"queued", "processing"}:
                WORK.submit(analyze, path.parent)
            for job in [*path.parent.glob("render-*.json"), *path.parent.glob("captions-*.json")]:
                if read(job)["status"] == "processing":
                    save(job, {"status": "error", "message": "The studio restarted. Start the job again."})
        url = f"http://127.0.0.1:{server.server_port}"
        print(f"Clip Studio is ready at {url}", flush=True)
        if args.open:
            webbrowser.open(url)
        server.serve_forever()


if __name__ == "__main__":
    main()
