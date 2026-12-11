# Facts and tips

**The hard rule:** a post may only use Colors, Facts and Tips that are verified in Backstage. Anything missing or unchecked becomes a Need. Nothing is ever invented to fill a gap.

## The 8 fun-fact rules

A Fact is used only if it passes all eight. They're stored on each Fact as `rule_check`.

| # | Key | Rule | Passes | Fails |
|---|---|---|---|---|
| 1 | `checkable` | Checkable with **2 independent sources or 1 primary source** | The 1858 regulation (primary) | "Fashion historians say…" with no source |
| 2 | `specific` | Has a **specific name, year or place** | "Deauville, during the First World War" | "In the early 20th century, designers…" |
| 3 | `surprising` | Is **surprising**: the reader didn't know it and wants to tell someone | Stripes were a uniform spec | "Black is a classic color" |
| 4 | `wearable` | Connects to **what you'd wear** | The Breton becomes "Breton, straight jeans, ballet flat" | A fact about a dye factory's accounts |
| 5 | `legend_labeled` | **Legends are labeled** as legends, every time they appear | "The popular story says… Historians call that a legend." | Stating the Napoleon story as fact |
| 6 | `first_ever_sourced` | **No "first ever", "invented", "origin of"** without a source saying exactly that | | "Chanel invented the Breton" |
| 7 | `no_gossip` | **No gossip** about real people's bodies or private lives | | Anyone's weight, relationships, health |
| 8 | `one_sentence` | Fits in **one sentence** | | A paragraph that needs a "but" |

**Prefer facts that change how you dress.** A myth check beats trivia like a stripe count. Shivani made that swap on the Tuesday Breton post.

How to verify a fact: find the sources, add each as `{label, url}` on the Fact, tick each rule in `rule_check`, then tick `verified`. A fact can be rewritten on a slide for flow, but the meaning can't change, and a legend still has to say it's a legend.

## The three tip types

Every Tip has a **reason**: why it works, in one sentence. A tip without a reason is an opinion.

| Type | What it is | Source | Example |
|---|---|---|---|
| **Color principle** | How colors behave together | Optional (Wada, color theory) | "Put the 60% color on the biggest piece. *Reason:* the eye reads the largest area first, so the ratio only works if the sizes follow it." |
| **Fabric fact** | How a fabric looks, wears or behaves | Optional | "Matte olive reads deeper than shiny olive. *Reason:* matte fabrics absorb light instead of reflecting it." |
| **Stylist convention** | A rule stylists use that isn't physics | **Required** (named stylist, book or publication) | "Match leather tones within an outfit. *Reason:* mismatched browns read as an accident." *(needs a source before use)* |

## Colors

- Hex from a measurement, Wada's book, a brand, our own photo, or a Pantone close match (always labelled "close match").
- A color without a hex can't be verified. Chocolate is waiting on this now.

## What Backstage enforces

- Posts refuse unverified facts and tips, and formulas with unverified colors (server and renderer).
- A Stylist convention tip can't be saved without a source.
- A color can't be verified without a hex. `rule_check` only takes the 8 keys above.
- `history-facts` slides refuse a paragraph without a fact, and a legend that doesn't say "legend".
- The fact-check stamp only appears when the fun fact has 2+ sources.

**Today:** the 6 seeded facts are marked verified from the brief, but their links aren't in yet and `rule_check` is empty (open Needs). Fill these in before posting them.
