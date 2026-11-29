# Knowledge attribution — geo-sleuth comparison build

This comparison corpus paraphrases selected cross-country clue descriptions from **Oldcircle/geo-sleuth**, principally:

- `skills/geo-sleuth/references/clues/global.md` — https://github.com/Oldcircle/geo-sleuth/blob/main/skills/geo-sleuth/references/clues/global.md
- `skills/geo-sleuth/scripts/clues.py` — https://github.com/Oldcircle/geo-sleuth/blob/main/skills/geo-sleuth/scripts/clues.py (lookup output contract and global/region-pack separation)

Upstream repository: https://github.com/Oldcircle/geo-sleuth

The repository declares MIT licensing. The upstream README separately states that certain lookup tables derived from Wikipedia are CC BY-SA 4.0. This comparison build does **not** copy those lookup tables. The clue descriptions are translated/paraphrased rather than copied verbatim, with source paths retained per record. Verify current upstream licence files and any dataset-specific notices before redistributing derivative data.

## Important scope note

This build imports a curated subset of the upstream global clue framework, not the complete geo-sleuth knowledge base or its scripts. No country region packs, plate-prefix tables, calling-code tables, administrative-division tables, or model assets are bundled. Missing data is not evidence that a clue does not exist.
