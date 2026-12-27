# Third-party notice — opus-motion-library

The 3.5.0 motion recipes `doc-mark`, `key-card`, `paper-strip` and the B-roll light sweep in
`scripts/build_official_preview.py` are **re-implementations of techniques** (timing, staging, easing and
layout ideas) studied from **opus-motion-library**:

- Repository: https://github.com/GovinduSasanka/opus-motion-library (v1.2.0, commit of 2026-11-19)
- License: MIT, Copyright (c) 2026 Govindu Sasanka
- Motions studied: `document-marker-highlight` (→ `doc-mark`), `key-takeaway-highlight` (→ `key-card`),
  `paper-strip-title` (→ `paper-strip`), `light-sweep` / `star-glint` (→ B-roll sheen).
- No source file, font, image, audio or Remotion/React/three.js dependency is copied into this skill;
  the recipes are written from scratch in this project's own HTML + CSS + GSAP frame-deterministic template
  (`build_official_preview.py`), and rendered by the existing Edge-CDP frame pipeline.

opus-motion-library itself notes that some files adapt techniques from the following MIT projects; those
authors are acknowledged here as well:

- lemo-opuscar — https://github.com/lemomo-ai/lemo-opuscar — MIT, Copyright (c) 2026 LemoLab
  (`document-marker-highlight`, `paper-strip-title` derive from its `kino-montage` / `paper-lantern` styles)

## MIT License (opus-motion-library)

```
MIT License

Copyright (c) 2026 Govindu Sasanka

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

## MIT License (lemo-opuscar)

```
MIT License

Copyright (c) 2026 LemoLab

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```
