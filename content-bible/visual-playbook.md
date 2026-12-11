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
- **Inter** for body (26 to 32 px), swatch names, labels (21 px, uppercase, tracked) and sources (19 px).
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
- **Outfit photos:** Shivani's own mirror and bathroom photos are welcome; they keep the feed real. Light cleanup only: even out the yellow cast, clean mirror spots, crop out the toilet, towel and clutter. The mirror, the bath mat and the phone can stay. Subject centered.
- **Faces:** crop the face out of mirror shots so the outfit leads. Keep it where a person makes the post feel human: photos others took of her, the intro, night-out shots.
- **Every post shows at least one real outfit or closet photo** (a look, a hanger shot or a detail), ideally hers.
- **Fabric close-ups:** when a slide names a fabric (velvet, mohair, satin), show it filling the frame. Free photos (Unsplash, Pexels, Wikimedia public domain) are fine; record the source and license on the Asset.
- **Tape lightly.** One strip per photo is usually enough.
- Until a photo is approved, the slide shows a "Photo needed" placeholder and Backstage opens a Need.

## Handwriting

- Shivani writes the note on paper, photographs it, and uploads it to the "Write: …" Need. The next render uses the scan in place of Caveat.
- Dark pen on plain white paper. Photograph just the note, roughly straight; Backstage removes the paper and lighting, recolors the ink pen blue, crops to the writing and drops partial lines at the photo's edge. Tested with Shivani's sample sheet (Dec 8). If it comes in sideways, use **Rotate** in the Needs queue.

## Variety rules (from the Dec 11 audit)

The feed should read like a magazine, not a template. These beat the scrapbook defaults above where they disagree.

- **Cover types.** Every post picks one and is tagged with it in Backstage (`cover_type`), so saves and shares can be compared by type later:
  1. `photo`: one photo fills 70%+ of the cover, headline over or under it.
  2. `type`: type only, big headline, almost no decoration.
  3. `flat-lay`: a hanger or flat-lay shot of real pieces.
  4. `fabric`: one fabric close-up fills the frame.
  5. `collage`: two to four outfit photos.
  Never the same cover type twice in a row on the grid. Aim for roughly every other cover being photo-led.
- **Notebook card:** once per post, not once per slide.
- **Swatches:** the same colors appear at most twice per post (cover counts). Show them big once rather than small three times.
- **Hex codes:** never on a slide. Color names only; hex codes go in the caption.
- **Ratios:** no percentage bars. Write the ratio on the outfit photo with arrows to the pieces ("60 skirt, 30 top, 10 boots"), size the swatches to the ratio, or say it as a stylist's note ("mostly navy, a little brown"). Rotate between them.
- **App slides:** don't repeat one layout. Until the app screens are ready, fill them with a photo of Shivani's pieces and "the app built this from my closet."
- **Grid check:** before approving, preview the post on the 9-tile grid next to its neighbours.

## What the renderer checks

Errors (nothing uploads until fixed): edges, overlaps, text too long or under 19 px, contrast under 4.5:1, tilt (which items, how much, how many), tape placement, more than one note, a note without an arrow, an arrow crossing something, fonts or images that failed to load, unverified or unknown colors/facts/tips, em dashes, "save this", unfilled placeholders, theater words.

Warnings: unbalanced corners, formula colors close in lightness.
