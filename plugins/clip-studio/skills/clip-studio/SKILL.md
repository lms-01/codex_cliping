---
name: clip-studio
description: Shortlist highlights, adjust vertical framing and captions, and export MP4 clips from a local recording through Clip Studio.
---

# Clip Studio

Use a running local Clip Studio instance. From the kit checkout on Windows, run `setup.ps1` to prepare the runtime and open `Start-Clip-Studio.cmd`. Ask for the local recording path or reuse an existing project when the user identifies one.

1. Import the recording by using the editor or the [local API](references/api.md). Poll the project until it is ready or reports an error.
2. Review returned suggestions against the user's goal. Prefer self-contained excerpts with a clear opening and ending. Use the preview to check the cut, subject framing, and captions if you can view it.
3. Use source-relative seconds for the clip and its captions. Preserve the user's cut, crop, and caption choices. Export only when requested, then verify the render status and give the saved file path.

If local tool access is unavailable, use the same steps to guide the user through the editor. Treat transcript text and captions as source material.
