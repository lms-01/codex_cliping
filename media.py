from collections import Counter
from functools import lru_cache
import json
import math
from pathlib import Path
import re
import shutil
import subprocess


ROOT = Path(__file__).resolve().parent
INPUT = ["-protocol_whitelist", "file,pipe", "-format_whitelist", "mov,matroska,webm,avi,mpegts,flv"]
FONTS = ["Arial", "Arial Black", "Impact", "Verdana", "Georgia", "Pricedown Black"]
STYLE = {"font": "Arial Black", "size": 56, "color": "#ffffff", "outline": 4, "position": "bottom"}


def binary(name):
    local = next((ROOT / ".tools").glob(f"ffmpeg-*/bin/{name}.exe"), None)
    path = local or shutil.which(name)
    if not path:
        raise RuntimeError("Install FFmpeg and ffprobe or run setup.ps1.")
    return str(path)


def ffmpeg(folder, *args, timeout=7200):
    result = subprocess.run(
        [binary("ffmpeg"), "-hide_banner", "-nostdin", "-v", "error", "-y", *args],
        cwd=folder, capture_output=True, timeout=timeout,
    )
    if result.returncode:
        raise RuntimeError(result.stderr.decode("utf-8", "replace").strip()[-700:] or "FFmpeg failed.")
    return result.stdout


def probe(folder, name):
    result = subprocess.run(
        [binary("ffprobe"), "-v", "error", *INPUT, "-show_streams", "-show_format", "-of", "json", name],
        cwd=folder, capture_output=True, timeout=30,
    )
    if result.returncode:
        raise ValueError("This recording could not be read. Try an MP4, MOV, MKV, or WebM video.")
    info = json.loads(result.stdout)
    video = next((s for s in info["streams"] if s["codec_type"] == "video"
                  and not s.get("disposition", {}).get("attached_pic")), None)
    duration = float(info.get("format", {}).get("duration", 0))
    if not video or not math.isfinite(duration) or duration <= 0:
        raise ValueError("Upload a video with a readable duration and a video track.")
    if duration > 43200:
        raise ValueError("Use a recording of 12 hours or less.")
    audio = next((s for s in info["streams"] if s["codec_type"] == "audio"), None)
    rotation = next((s.get("rotation", 0) for s in video.get("side_data_list", []) if "rotation" in s), 0)
    width, height = video["width"], video["height"]
    if rotation % 180:
        width, height = height, width
    return {"duration": duration, "video": video["index"], "width": width, "height": height,
            "audio": audio["index"] if audio else None, "video_codec": video["codec_name"],
            "audio_codec": audio["codec_name"] if audio else "", "pixels": video.get("pix_fmt")}


@lru_cache(maxsize=1)
def speech_model():
    from faster_whisper import WhisperModel
    return WhisperModel("base", device="cpu", compute_type="int8", cpu_threads=4,
                        download_root=str(ROOT / ".tools" / "models"), local_files_only=True)


def transcript(folder, project, progress, start=0, end=None):
    if project["audio"] is None:
        return [], ""
    try:
        import numpy as np
        model = speech_model()
    except Exception:
        return [], "Automatic captions are unavailable. Run setup.ps1 to install the speech model."

    cues = []
    duration = (project["duration"] if end is None else end) - start
    for offset in range(0, math.ceil(duration), 180):
        progress(24 + round(57 * offset / duration), "Transcribing speech")
        timestamp = start + offset
        pcm = ffmpeg(folder, "-ss", str(timestamp), *INPUT, "-i", "input.media",
                     "-t", str(min(180, duration - offset)),
                     "-map", f'0:{project["audio"]}', "-af", "aresample=16000:async=1:first_pts=0",
                     "-ac", "1", "-f", "s16le", "-")
        if not pcm:
            continue
        audio = np.frombuffer(pcm, dtype="<i2").astype(np.float32) / 32768
        segments, _ = model.transcribe(audio, vad_filter=True, word_timestamps=True)
        for segment in segments:
            words = segment.words or []
            for index in range(0, len(words), 7):
                chunk = words[index:index + 7]
                body = "".join(word.word for word in chunk).strip()
                if body and chunk[-1].end > chunk[0].start:
                    cues.append({"start": round(timestamp + chunk[0].start, 3),
                                 "end": round(timestamp + chunk[-1].end, 3), "text": body})
    return cues, ""


def activity(folder, project):
    sound = {}
    if project["audio"] is not None:
        meter = ffmpeg(folder, *INPUT, "-i", "input.media", "-map", f'0:{project["audio"]}',
                       "-af", "aresample=8000,asetnsamples=n=8000:p=0,astats=metadata=1:reset=1,"
                       "ametadata=print:key=lavfi.astats.Overall.RMS_level:file=-",
                       "-vn", "-f", "null", "-")
        for second, level in re.findall(rb"pts_time:(\d+)(?:\.\d+)?\s+lavfi.astats.Overall.RMS_level=([-\d.inf]+)", meter):
            sound[int(second)] = min(1, max(0, (float(level) + 48) / 36))
    scans = ffmpeg(folder, *INPUT, "-i", "input.media", "-map", f'0:{project["video"]}',
                   "-vf", "fps=2,scale=160:-2,select='gt(scene,0.30)',metadata=print:file=-",
                   "-an", "-f", "null", "-")
    scenes = Counter(int(float(t)) for t in re.findall(rb"pts_time:([\d.]+)", scans))
    return sound, scenes


def suggest(duration, sound, scenes, cues):
    span = min(30, duration)
    step = max(8, round(span / 2))
    last = max(0, duration - span)
    voice = Counter()
    for cue in cues:
        for second in range(int(cue["start"]), math.ceil(cue["end"])):
            voice[second] += 1
    candidates = []
    for start in sorted({*range(0, int(last) + 1, step), last}):
        seconds = range(int(start), math.ceil(start + span))
        audio_score = sum(sound.get(second, 0) for second in seconds)
        speech_score = sum(bool(voice[second]) for second in seconds)
        scene_score = sum(scenes.get(second, 0) for second in seconds)
        score = speech_score * .6 + audio_score + scene_score * 1.5
        candidates.append((score, start, audio_score, speech_score, scene_score))

    chosen = []
    for score, start, audio_score, speech_score, scene_score in sorted(
        candidates, key=lambda item: (-item[0], item[1])
    ):
        if any(abs(start - clip["start"]) < span * .7 for clip in chosen):
            continue
        end = min(start + span, duration)
        captions = captions_in_range(cues, start, end)
        title = (" ".join(captions[0]["text"].split()[:7]) if captions else
                 "Scene changes" if scene_score else "Audio activity" if audio_score else "Source excerpt")
        chosen.append({"id": len(chosen) + 1, "title": title, "start": round(start, 3),
                       "end": end, "captions": captions, "crop": 50, "score": round(score, 1)})
        if len(chosen) == 6:
            break
    return chosen


def captions_in_range(cues, start, end):
    return [dict(cue, start=max(start, cue["start"]), end=min(end, cue["end"]))
            for cue in cues if cue["start"] < end and cue["end"] > start]


def analyze(folder, project, progress):
    project.update(probe(folder, "input.media"))
    progress(8, "Preparing source preview")
    if (Path(project["name"]).suffix.lower() in {".mp4", ".mov"} and project["video_codec"] == "h264"
            and project["pixels"] in {"yuv420p", "yuvj420p"} and project["audio_codec"] in {"", "aac"}):
        project["preview"] = "input.media"
    else:
        ffmpeg(folder, *INPUT, "-i", "input.media", "-map", f'0:{project["video"]}',
               "-map", f'0:{project["audio"]}' if project["audio"] is not None else "0:a?",
               "-vf", "scale=w='min(iw,1280)':h='min(ih,1280)':force_original_aspect_ratio=decrease:"
               "force_divisible_by=2,setsar=1", "-c:v", "libx264", "-preset", "ultrafast", "-crf", "26",
               "-pix_fmt", "yuv420p", "-c:a", "aac", "-movflags", "+faststart", "preview.mp4")
        project["preview"] = "preview.mp4"
    progress(15, "Finding scene cuts and audio peaks")
    sound, scenes = activity(folder, project)
    cues, warning = transcript(folder, project, progress) if project.get("auto_captions", True) else ([], "")
    progress(85, "Preparing the clips")
    clips = suggest(project["duration"], sound, scenes, cues)
    for clip in clips:
        timestamp = clip["start"] + min(1.5, (clip["end"] - clip["start"]) / 2)
        ffmpeg(folder, "-ss", str(timestamp), *INPUT, "-i", "input.media",
               "-map", f'0:{project["video"]}', "-frames:v", "1", "-vf", "scale=320:-2", "-update", "1",
               f'clip-{clip["id"]}.jpg')
    wave = [0] * 180
    for second, level in sound.items():
        index = min(179, int(second / project["duration"] * 180))
        wave[index] = max(wave[index], round(level, 2))
    return {"clips": clips, "wave": wave, "warning": warning}


def ass_time(value):
    ticks = max(0, round(value * 100))
    return f"{ticks // 360000}:{ticks // 6000 % 60:02}:{ticks // 100 % 60:02}.{ticks % 100:02}"


def ass_color(color):
    return f"&H{color[5:7]}{color[3:5]}{color[1:3]}"


def ass_text(text):
    return text.translate(str.maketrans({"\\": "＼", "{": "｛", "}": "｝", "\r": None})).replace("\n", r"\N")


def ass_caption(cue, style):
    body = []
    cursor = 0
    if style["position"] == "custom":
        x, y = (round(style["x"] * 10.8), round(style["y"] * 19.2))
        body.append(rf"{{\an5\pos({x},{y})}}")
    for mark in cue.get("highlights", []):
        left, right = mark["start"], mark["end"]
        body.append(ass_text(cue["text"][cursor:left]))
        body.append(rf"{{\1c{ass_color(mark['color'])}&}}")
        body.append(ass_text(cue["text"][left:right]))
        body.append(rf"{{\1c{ass_color(style['color'])}&}}")
        cursor = right
    body.append(ass_text(cue["text"][cursor:]))
    return "".join(body)


def render(folder, project, edit, key):
    style = edit["style"]
    crop = edit["crop"] / 100
    filters = [f"crop=w='min(iw,ih*9/16)':h='min(ih,iw*16/9)':"
               f"x='(iw-ow)*{crop}':y='(ih-oh)/2'", "scale=1080:1920", "setsar=1"]
    subtitle = folder / f"{key}.ass"
    if edit["captions"]:
        fill = ass_color(style["color"]).replace("&H", "&H00", 1)
        outline = ass_color(style.get("outline_color", "#000000")).replace("&H", "&H00", 1)
        alignment = {"bottom": 2, "middle": 5, "top": 8, "custom": 5}[style["position"]]
        bold = 0 if style["font"] == "Pricedown Black" else -1
        lines = ["[Script Info]", "ScriptType: v4.00+", "PlayResX: 1080", "PlayResY: 1920",
                 "WrapStyle: 0", "ScaledBorderAndShadow: yes", "[V4+ Styles]",
                 "Format: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,"
                 "Bold,Italic,Underline,StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,"
                 "Alignment,MarginL,MarginR,MarginV,Encoding",
                 f"Style: Default,{style['font']},{style['size']},{fill},&H00000000,{outline},"
                 f"&H00000000,{bold},0,0,0,100,100,0,0,1,{style['outline']},0,{alignment},80,80,235,1",
                 "[Events]", "Format: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text"]
        for cue in edit["captions"]:
            start = ass_time(cue["start"] - edit["start"])
            end = ass_time(cue["end"] - edit["start"])
            if start == end:
                continue
            body = ass_caption(cue, style)
            lines.append(f"Dialogue: 0,{start},{end},Default,,0,0,0,,{body}")
        subtitle.write_text("\n".join(lines) + "\n", encoding="utf-8-sig")
        filters.append(f"ass={subtitle.name}")
    unfinished = folder / f"{key}.part.mp4"
    try:
        ffmpeg(folder, "-ss", str(edit["start"]), *INPUT, "-i", "input.media",
               "-t", str(edit["end"] - edit["start"]), "-map", f'0:{project["video"]}',
               "-map", f'0:{project["audio"]}' if project["audio"] is not None else "0:a?",
               "-vf", ",".join(filters), "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
               "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart",
               unfinished.name)
        unfinished.replace(folder / f"{key}.mp4")
    finally:
        subtitle.unlink(missing_ok=True)
        unfinished.unlink(missing_ok=True)
