# Clip Studio local HTTP API

The studio listens on `http://127.0.0.1:8765` by default. POST requests require `X-Clip-Studio: 1`. Upload the recording as raw bytes with a URL-encoded filename in the `name` query parameter. Export requests contain a JSON object.

| Request | Response |
| --- | --- |
| `GET /api/projects` | Saved projects with their IDs, names, and statuses |
| `POST /api/projects?name=recording.mp4` | HTTP 202 and a queued project with its ID. Use `captions=off` to skip transcription on upload |
| `GET /api/projects/{id}` | Project status, progress, and message. Ready projects include duration, suggestions in `clips`, and preview information |
| `GET /api/projects/{id}/source` | Preview video for a ready project, with byte-range support |
| `POST /api/projects/{id}/captions` | HTTP 202 and a caption job filename in `job`. Supply source-relative `start` and `end`. When ready, the job returns `captions`. |
| `POST /api/projects/{id}/export` | HTTP 202 and the render status filename in `job` |
| `GET /api/projects/{id}/{job}` | Render status. A ready render returns its MP4 filename in `file` |
| `GET /api/projects/{id}/{file}` | The rendered MP4 download |

Poll the project or render at a reasonable interval until `ready` or `error`, and set a time limit appropriate to the recording size. Surface an error's message. Keep project and render IDs if you need to resume polling.

An export body contains `start`, `end`, `crop`, `style`, and `captions`. Start, end, and caption timestamps are seconds from the start of the source. A render can be up to 600 seconds. Crop ranges from 0 (left) to 100 (right). Caption cues contain `start`, `end`, and `text`. Supply a caption style when exporting a suggestion. A valid example for a source at least 18 seconds long follows.

```json
{
  "start": 12,
  "end": 18,
  "crop": 50,
  "style": {
    "font": "Arial Black",
    "size": 56,
    "color": "#ffffff",
    "outline": 4,
    "position": "bottom"
  },
  "captions": [{"start": 12.4, "end": 15.2, "text": "Caption text"}]
}
```

Use `position: "custom"` with `x` and `y` from 0 to 100 for a free placement. The coordinates anchor the center of the caption. Set `outline_color` to a hex RGB color. Each cue can include ordered, non-overlapping `highlights` with `start`, `end`, and `color`. Highlight offsets are zero-based Unicode character offsets into `text`, with an exclusive end.

## PowerShell example

Run the commands below from a PowerShell session that can reach the studio. Use your own local recording path.

```powershell
$base = 'http://127.0.0.1:8765'
$recording = Get-Item -LiteralPath '.\recording.mp4'
$name = [uri]::EscapeDataString($recording.Name)
$headers = @{ 'X-Clip-Studio' = '1' }
$project = Invoke-RestMethod "$base/api/projects?name=$name" -Method Post `
    -Headers $headers -ContentType 'application/octet-stream' -InFile $recording.FullName
$route = "$base/api/projects/$($project.id)"
$state = Invoke-RestMethod $route
```

Repeat `$state = Invoke-RestMethod $route` until the project is ready. Review `$state.clips` and select a suggestion. This example submits the first suggestion with its existing trim, crop, and captions plus the default caption style.

```powershell
$clip = $state.clips[0]
$edit = @{
    start = $clip.start
    end = $clip.end
    crop = $clip.crop
    captions = @($clip.captions)
    style = @{ font = 'Arial Black'; size = 56; color = '#ffffff'; outline = 4; position = 'bottom' }
}
$render = Invoke-RestMethod "$route/export" -Method Post -Headers $headers `
    -ContentType 'application/json; charset=utf-8' -Body ($edit | ConvertTo-Json -Depth 8)
$result = Invoke-RestMethod "$route/$($render.job)"
```

Repeat `$result = Invoke-RestMethod "$route/$($render.job)"` until the render is ready. Choose a new output path to save it.

```powershell
Invoke-WebRequest "$route/$($result.file)" -OutFile '.\clip.mp4'
```
