# Third-party notice — HyperFrames (Apache-2.0)

This skill embeds small hand-drawn stroke shapes and their draw mechanics ported from HyperFrames:

- Source: https://github.com/heygen-com/hyperframes
  `registry/components/marker-highlight/marker-highlight.html`
- Copyright: HeyGen, Inc. — licensed under the Apache License, Version 2.0
  (http://www.apache.org/licenses/LICENSE-2.0)
- Used in: `scripts/build_official_preview.py` (JS `MARKER_STYLES` + `buildEmph` marker branch)
- Modifications: only the four marker stroke definitions (highlight / circle / underline / scribble:
  `viewBox`, path `d`, stroke width, opacity and the per-style marker box) and the dash-offset draw
  mechanic were re-used.  In this skill they are rendered by the deterministic per-time function
  `updateEmph(t)` (SVG `getTotalLength()` + `strokeDashoffset`) instead of a GSAP timeline, and the
  "settle pop" scale bounce on the emphasized word is not ported.  Colours are mapped to this
  skill's emphasis palette.

No other HyperFrames files are bundled.  `hf-hw` (hw-callout-circle / hw-underline / hw-arrow) is
available under the same Apache-2.0 licence from the same repository if needed later.
