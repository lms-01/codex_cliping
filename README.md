# Clip Studio Kit Hub

Clip Studio turns local videos and finished stream recordings into editable vertical clips. The kit includes the Windows editor, a local HTTP API, a reusable clipping skill, a clip-editor agent, and plugin packaging.

## Open the studio

Double-click **Start-Clip-Studio.cmd**. Leave its window open while editing. If you're setting up a fresh copy with Python 3.11 or later, run the following in PowerShell before opening the launcher.

~~~powershell
powershell -ExecutionPolicy Bypass -File .\setup.ps1
~~~

You can also start the studio directly and open http://127.0.0.1:8765.

~~~powershell
.\.venv\Scripts\python.exe studio.py
~~~

## Make a clip

1. Import a video or drag a recording onto the source monitor. Supported extensions are MP4, MOV, MKV, WebM, AVI, M4V, TS, and FLV. The upload limit is 30 GiB and 12 hours. Actual codec support depends on FFmpeg.
2. Pick a suggested moment. The studio ranks up to six excerpts using speech, audio activity, and scene changes. The suggestions use windows of up to 30 seconds.
3. Set the clip's in and out points and use **Frame** to move the vertical crop horizontally. Use the source scrubber or Play to check the timing.
4. Use **Caption generator** to turn automatic transcription on or off. Turning it off hides generated cues and keeps your manual and imported captions. Turn it back on to show generated cues or transcribe a clip imported with the generator off.
5. Edit captions, add a cue, or import an SRT. Select a word in a cue, choose a highlight color, and click **Color selection**. Drag the caption in **Vertical preview** or choose **Custom (drag)** to set the horizontal and vertical position. Caption style controls include font, size, text color, border width, and border color.
6. Select **Export MP4** and then **Download MP4**. The exported 1080 × 1920 video has the chosen crop and caption style burned in. Each render can be up to ten minutes.

Open **Expand** in **Vertical preview** for a larger 9:16 player. Adjust **Preview size**, play or scrub the selected clip, or drag its captions in the larger view. Select **Back to editor** or press Esc to close it.

SRT timestamps are relative to the selected clip's start. The caption editor displays source-recording seconds. The browser saves caption edits, placements, and style locally.

**Pricedown Black** uses the Windows-installed desktop font. Obtain it through Typodermic’s [desktop font download](https://typodermicfonts.com/desktop/) and follow its installation instructions.

Processing uses the CPU and long recordings can take time. The model download occurs during setup. Projects and rendered files are stored in the hidden-by-convention **.media** folder. The project picker reopens saved recordings.

## How clipping works

The editor sends a local file to the Python server. FFprobe reads the media metadata. Faster-whisper transcribes speech on the CPU, and FFmpeg detects audio activity and scene changes. The studio scores candidate windows, prepares a browser preview, and shows the strongest moments. When you export, FFmpeg applies the selected time range and framing and burns captions into a vertical MP4.

## Connect an agent

- **Codex desktop.** Open this clone as a project. In the Plugins Directory, choose the **Clip Studio Kit** repository marketplace and install **Clip Studio**. Restart the app if the marketplace was just added. You can also copy the [skill folder](plugins/clip-studio/skills/clip-studio/) to `.agents/skills/clip-studio/` in the agent's working repository, then invoke `$clip-studio`. [Codex plugin packaging](https://developers.openai.com/plugins/build/plugins)
- **Claude Code.** From the repository root run `claude --plugin-dir ./plugins/clip-studio`. Run `/clip-studio:clip-studio` or ask Claude to use the `clip-studio:clip-editor` agent. [Claude Code plugins](https://code.claude.com/docs/en/plugins)
- **Other agents.** Import the [skill folder](plugins/clip-studio/skills/clip-studio/) using your agent's skill loader, or give it the [clip-editor prompt](plugins/clip-studio/agents/clip-editor.md). Give an agent with a shell or custom HTTP actions the [API guide](tools/clip-studio-api.md) to automate import, selection, and export. The agent needs access to the running studio on the same machine or in the same network namespace. With a chat-only agent, use the prompt for guidance and operate the editor yourself. [Agent Skills format](https://agentskills.io/specification)

Try asking your agent: “Find three self-contained highlights from my local recording. Return timestamp ranges and reasons, then wait for me to choose one to export.”

## Repository layout

| Location | Purpose |
| --- | --- |
| `studio.py`, `media.py`, `web/` | Local server, clipping pipeline, and browser editor |
| [tools/](tools/) | HTTP API guide and upstream toolkit catalog |
| [plugins/clip-studio/skills/](plugins/clip-studio/skills/) | Portable clipping skill and API reference |
| [plugins/clip-studio/agents/](plugins/clip-studio/agents/) | Clip-editor prompt and Claude Code agent |
| [plugins/clip-studio/](plugins/clip-studio/) | Codex and Claude Code plugin manifests |
| [CONTRIBUTING.md](CONTRIBUTING.md) | Where updates belong and how to test, push, and review them |

The [upstream catalog](tools/README.md) lists 20 optional projects, including Remotion's upstream skills. Run `python clone_toolkit.py` to populate local checkouts under `toolkit/` and record their actual revisions. Clip Studio itself runs with FFmpeg and faster-whisper.

Run the local API and media tests with `.\.venv\Scripts\python.exe -m unittest -v test_studio`.

The [editor preview still](web/preview.webp) was created using built-in ImageGen. Prompt: “Create one 16:9 photoreal cinematic still for the preview monitor of a video editing app. Night coastal city seen from an elevated view, twisting highway with vivid electric violet, cold blue and muted magenta light trails, twilight waterfront towers and mountain silhouettes, cinematic exposure, one clear center focal point and peripheral detail. The scene is an original city, no recognizable landmarks. High contrast, deep navy shadows, realistic photographic architecture, a restrained 35mm cinematic grade. Edge to edge, no text, no logos, no marks, no editing UI.”
