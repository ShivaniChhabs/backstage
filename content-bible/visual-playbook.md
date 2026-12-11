# Visual playbook

The house style is the scrapbook style: paper background, taped photos, swatch cards, sticky notes, notebook paper and one handwritten note. The palette is muted so **the post's color combination is the loudest thing on the slide**.

Reference files: `Backstage-kickoff/design-references/` (Brand-Kit and the Scrap-* slides). Where they break a rule below, the rule wins.

## Format

- 1080 × 1350 px (4:5 portrait). Keep everything 80 px from the edges; nothing within 40 px.
- Footer on every slide: a short line on the left ("Swipe for the fabrics"), `@whatshouldiwear.app` on the right.

## Tokens

| Token | Hex | Use |
|---|---|---|
| Paper | `#F3EEE4` | Background |
| Ink | `#1C1A17` | Type |
| Muted | `#6B6358` | Labels, sources, footers |
| Pen blue | `#2B3A55` | Handwriting and arrows |
| Tape | `#E2D6BA` | Photo corners only |
| Sticky | `#EFE4C2` | Skip and tip notes |
| Notebook rule | `#C9D6E3` | Fun-fact paper lines |
| Margin | `#E3A6A0` | Notebook margin line |

## Type

- **Instrument Serif** for headlines (72 to 128 px) and names on cards.
- **Inter** for body (26 to 32 px), swatch names, hex codes, labels (21 px, uppercase, tracked) and sources (19 px).
- **Caveat** stands in for Shivani's handwriting until scans exist. Nothing under 19 px: it won't read on a phone.

## Layout rules

1. **Text boxes are straight**, or styled as a sticky note or notebook paper.
2. **Only photos and stickies tilt**, 1 to 2 degrees, **at most two** tilted items per slide.
3. **Tape only on photo corners**, never over text, swatches or labels.
4. **One handwritten note per slide at most**, with an arrow to what it describes. Photo captions are typeset, not handwritten, so they don't count as a second note.
4a. **Arrows** start beside their note and point at a real element. They are never hidden under another item and never run into the "-S" line.
4b. **Notes sit on as few lines as fit.** Never squeeze a note into a narrow stack beside other items. Notes stay clear of the footer.
5. **Balance:** no empty corner opposite a crowded one.
6. **Muted everything else.** Brand colors stay in the background; the formula's colors carry the slide.
7. **Swatch hex values always come from the Colors table**, never typed into a slide. Pantone matches say "close match".
8. **Contrast:** text at least 4.5:1 against its background. Formula colors less than 12 L* apart get flagged because they blur together at phone size (Olive/Cognac, Navy/Burgundy and Butter/Soft white are flagged today).

## Photos

- Our own nature, fabric and outfit photos, or archive images that are public domain or licensed (license recorded on the Asset).
- **Never repost runway or brand photos.** Link them in the caption.
- **No commissioned drawings.** Show colors with color-pull swatches. Swatches pulled from several runway looks are labeled "throughout the show" so they don't read as one outfit.
- **Color names match the photo.** Don't call a color "camel" if there's no camel in the picture; swap the photo instead.
- **Crop to the detail that proves the point** (zoom in on the water, not the whole beach).
- **Outfit photos:** subject centered, lighting evened out (no yellow bathroom cast), distracting background items toned down, no mirror edges.
- **Tape lightly.** One strip per photo is usually enough.
- Until a photo is approved, the slide shows a "Photo needed" placeholder and Backstage opens a Need.

## Handwriting

- Shivani writes the note on paper, photographs it, and uploads it to the "Write: …" Need. The next render uses the scan in place of Caveat.
- Dark pen on plain white paper. Photograph just the note, roughly straight; Backstage removes the paper and lighting, recolors the ink pen blue, crops to the writing and drops partial lines at the photo's edge. Tested with Shivani's sample sheet (Dec 8). If it comes in sideways, use **Rotate** in the Needs queue.

## What the renderer checks

Errors (nothing uploads until fixed): edges, overlaps, text too long or under 19 px, contrast under 4.5:1, tilt (which items, how much, how many), tape placement, more than one note, a note without an arrow, an arrow crossing something, fonts or images that failed to load, unverified or unknown colors/facts/tips, em dashes, "save this", unfilled placeholders, theater words.

Warnings: unbalanced corners, formula colors close in lightness.
