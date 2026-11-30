# Clipping tools

## Included

- [Clip Studio HTTP API](clip-studio-api.md) for automating a local studio from a shell or an agent.
- [Windows setup](../setup.ps1) for Python dependencies, FFmpeg and FFprobe, and the faster-whisper model.
- [Toolkit checkout helper](../clone_toolkit.py) for the upstream projects below.

## Upstream catalog

Each project has its own installation instructions and license terms. [Recorded revisions](upstream-revisions.txt) identify the checkouts present when this kit was published. The checkout helper shallow-clones the current upstream default branch for missing projects and writes the actual local revisions to `toolkit/revisions.txt`.

| Use | Upstream projects |
| --- | --- |
| Capture and source acquisition | [OBS Studio](https://github.com/obsproject/obs-studio), [yt-dlp](https://github.com/yt-dlp/yt-dlp), [TwitchDownloader](https://github.com/lay295/TwitchDownloader), [Streamlink](https://github.com/streamlink/streamlink) |
| Clip selection and scene detection | [ClipsAI](https://github.com/ClipsAI/clipsai), [FunClip](https://github.com/modelscope/FunClip), [PySceneDetect](https://github.com/Breakthrough/PySceneDetect), [auto-editor](https://github.com/WyattBlue/auto-editor) |
| Speech and captions | [faster-whisper](https://github.com/SYSTRAN/faster-whisper), [WhisperX](https://github.com/m-bain/whisperX), [Silero VAD](https://github.com/snakers4/silero-vad), [Subtitle Edit](https://github.com/SubtitleEdit/subtitleedit) |
| Computer vision | [MediaPipe](https://github.com/google-ai-edge/mediapipe), [OpenCV](https://github.com/opencv/opencv) |
| Editing and rendering | [FFmpeg](https://github.com/FFmpeg/FFmpeg), [LosslessCut](https://github.com/mifi/lossless-cut), [MoviePy](https://github.com/Zulko/moviepy), [OpenCut](https://github.com/OpenCut-app/OpenCut), [Remotion](https://github.com/remotion-dev/remotion) |
| Agent skills | [Remotion skills](https://github.com/remotion-dev/skills/tree/a3f4098a2afd0e13f6a6f8c8760e275f75457ea9/skills) |

The recorded Remotion checkout contains these skills: `remotion-best-practices`, `remotion-captions`, `remotion-create`, `remotion-docs`, `remotion-elements`, `remotion-interactivity`, `remotion-license`, `remotion-maps`, `remotion-markup`, `remotion-multimedia`, `remotion-render`, `remotion-saas`, `remotion-studio`, and `remotion-upgrade`. Use the upstream instructions for installation.
