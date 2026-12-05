# ★ Before and after prompt: Giel's farewell banner

Challenge: rewrite a lazy prompt with role, context, constraints and output format, run both, compare.
All runs: Claude Code on a Mac with Illustrator installed, fresh session each time. Full prompt texts are in [prompts.md](prompts.md).

## The three prompts

- **Before:** "my best friend giel is doing a speech and i want to make a funny digital banner make one in illustrator"
- **Rewrite v1:** added a role (Pentagram senior designer who does pub comedy), the occasion (international farewell party, AppState, tennis), a "slightly roasty, sloppy" tone, and the output format (.zip with .ai, images, fonts, senior-level layers).
- **Rewrite v2 (final):** v1 plus the Burlington story (we won, don't remember it, but remember cursing at them in Dutch), MacBook Air screen, English speech but we're both Dutch, "sloppy" defined as deliberately rushed and amateur, nothing off limits, free fonts and images only.

## Side by side

| | **Before** | **Rewrite v1** | **Rewrite v2 (final)** |
|---|---|---|---|
| **Concept** | None. Generic "one night only" poster. | "GIEL IS OUT.": he calls every ball out, now he's called out of the country. | "DAG GIEL!": looks thrown together in 9 minutes in an Uber, every "mistake" chosen on purpose. |
| **Jokes** | Fit anyone ("Now with 100% more Giel"). | About tennis, but the "calls every ball out" habit was **invented by Claude**. | Built on **his real story**: Netflix-style subtitle bar turning the Dutch swearing at Burlington into "Well played, gentlemen. Lovely weather for it.", scoreboard "Memory of the match 0% / Memory of the swearing 100%", "Giel: 90% of the cussing, 10% of the points". |
| **Dutch angle** | None. | None. | Everywhere: "Dag" = bye, Dutch orange vs AppState black and gold, stretched Dutch flag. |
| **Style** | Polished poster. | Deliberately sloppy (Papyrus, Comic Sans, WordArt, Lorem ipsum). | Deliberately sloppy with a reason ("FAREWEL" with a spellcheck squiggle, "Comic Sans was unavailable"), on a tennis-court layout where the court lines act as the grid. |
| **Size** | 1920x1080, guessed. | 1920x1080 + 4K PNGs. | 2560x1664, the MacBook Air's exact full-screen size, so no black bars. |
| **File quality** | 3 layers. | Numbered layers, hidden grid, swatches, 6 text styles, notes card. | Numbered layers, every object named, hidden grid ("WE JUST CHOSE VIOLENCE"), 8 global swatches, 5 text styles, live text, linked images. |
| **Package** | .ai + PNG + script. | 18 MB .zip with Exports, Links, Fonts, README. | 23 MB .zip with .ai, PNG preview, Fonts (all free, with licences), Links (Wikimedia Commons), credits file, build script. CC BY-SA credit placed in the footer. |
| **Follow-ups** | Asked for jokes, occasion and size. | None. | None. |

## Verdict

Each version is clearly more usable than the one before. The final one is ready to present full screen on the MacBook, and the jokes are things only Giel and I would get, which is the whole point of a farewell banner.

## What I learned

- **Claude's closing questions show what the prompt was missing.** The "before" run asked for exactly the context I added later.
- **Context is joke fuel.** One fact ("we played tennis") gave generic tennis jokes, and Claude even invented a habit to fill the gap. A real story (cursing in Dutch at Burlington) became the main joke.
- **Define vague words.** "Sloppy" became much better once I said what it meant: made in a hurry, amateur on purpose.
- **Exact constraints remove guessing.** "Shown on my MacBook Air" got the exact screen size, no black bars.
- **Next time:** if a detail *must* be used, say so, and say whether Claude may make things up.
