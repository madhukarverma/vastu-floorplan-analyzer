# Demo video

| File | What it is |
|---|---|
| `script.md` | The script: scenes, what's on screen, and the voice-over lines |
| `make_video.py` | Renders the video from the script (drives the real app, adds voice, captions, cursor) |
| `vastu-checker-demo.mp4` | The finished video (1920 × 1080, 30 fps) |
| `vastu-checker-demo.srt` | Subtitles, if you prefer captions you can turn on and off |
| `voiceover.wav` | The voice-over track on its own |

## Change the video

1. Edit the voice-over lines (the `>` lines) in `script.md`.
2. Re-render. Scene timings follow the new narration automatically:

```bash
video\.venv\Scripts\python video\make_video.py
```

While it records, a full-screen Vastu Checker window appears for about 5–8 minutes. Don't
click on it.

Useful options:

| Option | Effect |
|---|---|
| `--voice am_fenrir` | Another voice: `am_michael` (default), `am_fenrir`, `bm_george`, ... |
| `--speed 1.05` | Faster or slower narration (default 1.0) |
| `--no-captions` | No burned-in captions (the `.srt` file is still written) |
| `--scenes 4-5 --snapshots 1 --no-encode` | Quick check: saves PNG frames of scenes 4–5 to `build/snapshots/` |

## One-time setup on a new computer

The tools live in `video/.venv` and the voice model in `video/models`. Git ignores both.

```bash
uv venv --python 3.13 video/.venv
```
```bash
uv pip install --python video/.venv/Scripts/python.exe kokoro-onnx soundfile imageio-ffmpeg pillow numpy -e .
```
```bash
gh release download model-files-v1.1 -R thewh1teagle/kokoro-onnx -p kokoro-v1.0.onnx -p voices-v1.0.bin -D video/models
```

Voice: [Kokoro-82M](https://huggingface.co/hexgrad/Kokoro-82M) (Apache-2.0), run offline with
[kokoro-onnx](https://github.com/thewh1teagle/kokoro-onnx) (MIT).
