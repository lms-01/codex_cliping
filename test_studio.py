from pathlib import Path
import json
import os
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import monotonic, sleep
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import media
import studio


class StudioTest(unittest.TestCase):
    def test_suggest_and_validate(self):
        clips = media.suggest(94, {second: 1 for second in range(60, 85)}, {}, [])
        self.assertEqual(clips[0]["start"], 60)
        self.assertGreater(len(clips), 1)
        self.assertEqual(media.suggest(4.000666, {}, {}, [])[0]["end"], 4.000666)
        with self.assertRaises(ValueError):
            studio.validate_edit({"start": float("nan"), "style": {}}, 94)

    def test_upload_preview_and_custom_export(self):
        with TemporaryDirectory() as temp:
            folder = Path(temp)
            media.ffmpeg(folder, "-f", "lavfi", "-i", "color=c=navy:s=320x180:r=12:d=3",
                         "-an", "-c:v", "libx264", "sample.mkv")
            env = dict(os.environ, CLIP_STUDIO_MEDIA=str(folder / "library"))
            with subprocess.Popen([sys.executable, "-u", str(studio.ROOT / "studio.py"), "--port", "0"],
                                  env=env, stdout=subprocess.PIPE, text=True) as server:
                try:
                    base = server.stdout.readline().strip().rsplit(" ", 1)[-1]
                    self.assertTrue(base.startswith("http://127.0.0.1:"), base)

                    def request(route, data=None, headers=None):
                        options = {"X-Clip-Studio": "1", **(headers or {})}
                        return urlopen(Request(base + route, data=data, headers=options), timeout=20)

                    def poll(route):
                        deadline = monotonic() + 60
                        while monotonic() < deadline:
                            with request(route) as response:
                                state = json.load(response)
                            if state["status"] in {"ready", "error"}:
                                return state
                            sleep(.25)
                        self.fail("The studio job did not finish.")

                    with request("/api/projects?name=sample.mkv", (folder / "sample.mkv").read_bytes()) as result:
                        project = json.load(result)
                        self.assertEqual(result.status, 202)
                    route = "/api/projects/" + project["id"]
                    ready = poll(route)
                    self.assertEqual(ready["status"], "ready", ready["message"])
                    self.assertEqual(ready["preview"], "preview.mp4")
                    self.assertEqual(ready["clips"][0]["captions"], [])
                    with request(route + "/source", headers={"Range": "bytes=0-31"}) as voice:
                        self.assertEqual(voice.status, 206)
                        self.assertEqual(len(voice.read()), 32)
                    with self.assertRaises(HTTPError) as bad:
                        request(route + "/export", b'{"start": 9}')
                    self.assertEqual(bad.exception.code, 400)
                    bad.exception.close()

                    edit = dict(ready["clips"][0], start=.25, end=2, crop=75,
                                style=dict(media.STYLE, color="#ffff00", size=84),
                                captions=[{"start": .25, "end": 1.5, "text": "CUSTOM CAPTION"}])
                    with request(route + "/export", json.dumps(edit).encode()) as result:
                        job = json.load(result)["job"]
                    export = poll(route + "/" + job)
                    self.assertEqual(export["status"], "ready", export)
                    with request(route + "/" + export["file"]) as result:
                        self.assertIn("attachment", result.headers["Content-Disposition"])
                        (folder / "export.mp4").write_bytes(result.read())
                    output = media.probe(folder, "export.mp4")
                    self.assertEqual((output["width"], output["height"]), (1080, 1920))
                    self.assertAlmostEqual(output["duration"], 1.75, delta=.15)
                    frame = media.ffmpeg(folder, "-ss", "0.4", "-i", "export.mp4", "-frames:v", "1",
                                         "-vf", "scale=270:480", "-f", "rawvideo", "-pix_fmt", "rgb24", "-")
                    yellow = sum(r > 180 and g > 180 and b < 100
                                 for r, g, b in zip(frame[::3], frame[1::3], frame[2::3]))
                    self.assertGreater(yellow, 20, "The chosen caption color should be burned into the video.")
                finally:
                    server.terminate()
                    server.wait(timeout=10)


if __name__ == "__main__":
    unittest.main()
