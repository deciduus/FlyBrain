# Shareable highlights from actual experiments

The highlight tools record local neural state and physical fly frames, then compose a short video. They do not generate a fly animation or synthetic neural activity. A clip is a demonstration of one run, not a benchmark result.

## Reproduce a capture

Start the body on port 8765 and neural service on port 8767 using the README instructions. Avoid changing controls while the protocol runs:

```powershell
.\.runtime\flygym\Scripts\python.exe scripts\capture_highlight.py
```

The protocol resets both services, selects the left retinal input, connects the body, and starts recording. It requests right input around eight wall seconds and a heading-dependent beacon around sixteen. It pauses near the end of the 25-second capture, then leaves both services reset and paused. It never submits motor commands: the fixed neural decoder supplies those.

The resulting `outputs/live-demo/<attempt>` folder contains:

- `states.jsonl`: complete neural and body snapshots plus a frame filename and separate request-completion timestamps.
- `frames/`: actual JPEGs saved when the body frame identifier changes.
- `manifest.json`: capture rate, errors, sample count, and timing limits.
- `protocol.json`: requested inputs, acknowledgements, capture checks, failures, and cleanup results.

The neural service also saves its finer 20 ms journal under `outputs/brain-runs`; the protocol's recording acknowledgement identifies that run. Each journal observation records its four applied 5 ms sensory intervals and luminance hashes. The video recorder polls more slowly and therefore does not capture every neural observation.

The capture gate requires multiple frames and samples, no recorder errors, all three acknowledged and observed stimuli, and connected body time that advances. A failed attempt stays available for diagnosis and must not be presented as a successful highlight.

## Compose the video

Use the exact successful attempt path printed by the capture command:

```powershell
.\.runtime\flygym\Scripts\python.exe scripts\render_live_demo.py outputs\live-demo\<attempt>
```

The compositor writes an H.264 MP4 at 1280×720, a contact sheet, and a render manifest. It holds the most recent completed observation until the next recorded one, preserving wall-time gaps. The wall and neural clocks remain visible. The body path uses equal physical scale on both axes; its framing uses the recorded route and its line reveals only positions observed so far.

Inspect the clip and contact sheet before sharing. Keep the fixed-model and engineered-gait labels with the visual. The retinal preview is an inferred projection of the applied inputs, not validated fly optics. Left/right cues are open-loop inputs; only the beacon in this protocol incorporates returned body heading. The clip does not establish navigation, natural gait control, learning, or memory.

Artifacts stay local. Publishing is a separate user action.
