# Trace a reference image (for models that can see)

You are measuring a shape, not copying a picture. Look at the attached image (a photo saved in the
project's dossier: the user's own, or one research saved with fetch) and answer with one JSON object:

```json
{"format": "construct-trace", "version": 1,
 "reference": {"id": "ref-front", "title": "who made the image, what it shows", "ref": "the URL, or user photo",
               "rights": "reference_only", "view": "front"},
 "image": {"width": 1200, "height": 1600},
 "outline": [[x, y], [x, y], ...],
 "features": {"name": [x, y]},
 "photo": {"file": "dossier/photos/front.jpg"}}
```

- `image`: the image's size in pixels as you see it; every point is in those pixels, x to the
  right, y down.
- `outline`: the silhouette edge of the one thing you were asked to trace, once around, 40 to
  120 points, denser where the edge curves (horns, cutaways, waists). Only the outer edge: no
  holes, no inner details, no shadow or background.
- `features`: the named points you were asked for (for example a guitar's `nut`, `bridge`,
  `neck-joint`), each where its centre is.
- `photo.file`: the saved photo you traced, as the project names it (the host gives it); a
  trace that names no saved photo is not evidence.
- `reference.rights`: `user_private` when the user gave you their own photo, otherwise
  `reference_only` — the image is kept in the dossier as evidence, never put in the construct or
  reproduced.
- Never transcribe logos, text, colours or artwork from the image.

The outline is then scaled to a documented dimension (`construct trace --fit nut:bridge=0.648`)
and becomes `inferred` geometry cited to this image.
