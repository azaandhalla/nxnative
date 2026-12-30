# Spec: PlayStation 5 button prompts for The Legend of Zelda: Ocarina of Time

Status: ready-for-agent

## Problem Statement

I play The Legend of Zelda: Ocarina of Time (Switch 2, profile `0400486024DEC000`, builds 1.1.1 and 1.1.3) through nxnative on the Mac with a PlayStation 5 controller. The game shows Nintendo button prompts (A, B, X, Y, L, R, ZL, ZR, +, −) in menus, tutorials, dialogue, the on-screen action prompts and the ocarina note display, so every prompt makes me translate it into a PS5 button. "Buttons by letter" (`DM_PAD_LETTERS=1`) already makes Cross confirm and Circle go back, but the prompts still name Switch buttons. I want the prompts to show PS5 glyphs that look like they belong to the game, as the Fire Emblem Engage mod does (`.scratch/ps5-button-glyphs-engage`).

## Solution

Two parts:

1. **Mapping (already exists):** "Buttons by letter" stays on: Cross → A, Circle → B, Square → X, Triangle → Y. No host change.
2. **Prompts (new):** a mod-builder tool in the repo reads the game's own files straight from its packed RomFS image, redraws every button prompt as a PS5 glyph in the game's own art style, and writes only the changed files to a RomFS overlay folder in the game's NSP folder (`<NSP folder>/mods/ps5_glyphs/romfs/`). The player builds the Mac app with `--romfs-overlay` pointing at it. While the mod is installed, the game always shows PS5 prompts.

What was found (work folder `0400486024DEC000-work`, from a grilling session on 2026-12-30):

- Nearly all prompts, in the UI and in text of every language, are private-use glyphs in one font, `Font2/Scalable/External…bfotf.zs`: single-colour vector outlines tinted by the game. A/B/X/Y are solid discs with the letter knocked out; L/R/ZL/ZR are solid rounded shapes with the letters knocked out.
- Code points (from `StaticMsg/GuideKeyIcon.msbt` and the layout labels): `E040`–`E043` A B X Y; `E044`–`E047` L R ZL ZR; `E04B`/`E04C` + −; `E056`/`E057` left / right stick press; `E049` D-pad; `E05E`/`E05F` sticks; `E050`–`E05D` stick directions; `E060`–`E065` D-pad directions; `E068` right-stick shake; `E06A` left-down-right; `E090` Zelda Notes app icon (not a button).
- Two prompt sets are textures in `UI/Layout2Archive/Common.Product.100.Nin_Ounce_NVN2.bntx.zs` (244 MB decompressed, plain zstd): the ocarina notes `OcarinaButtonA/B/X/Y/L/R_00` (ASTC 4×4 sRGB, 93×93, coloured) and the action-command HUD letter masks `KeyTexFontA/B/X/Y_00` (BC4, 64×64, used by `DoCommand_00`). Textures are block-linear with one mip.
- The font is zstd-compressed with dictionary 1 from `Pack/ZsDic.pack.zs`, then wrapped: an 8-byte header (magic, then the OTF's length big-endian XORed with `0xA6018502`) and the OTF XORed with a repeating 4-byte key (recoverable from the `OTTO` magic).
- `System/Resource/ResourceSizeTable.Product.111.Nin_Ounce_NVN2.rsizetable.zs` (`RESTBL` v1: sorted CRC32-of-path → size entries, plus named collision entries) lists every file's decompressed size with some slack. The font has only 288 bytes of slack; the textures, replaced at the same format and dimensions, keep their size.
- All `UI/` files are byte-identical in 1.1.1 and 1.1.3, so one overlay serves both builds.

## User Stories

1. As a PS5 controller player, I want Cross to confirm and Circle to go back in Ocarina of Time, so that menus behave as on a PlayStation.
2. As a PS5 controller player, I want Square and Triangle to stand for Switch X and Y, so that the layout follows the labels consistently.
3. As a player, I want the A prompt to show ✕, so that the prompt names the button I press.
4. As a player, I want the B prompt to show ○.
5. As a player, I want the X prompt to show □ and the Y prompt to show △.
6. As a player, I want L and R prompts to show L1 and R1.
7. As a player, I want ZL and ZR prompts to show L2 and R2.
8. As a player, I want the + prompt to show the Options symbol (≡) and the − prompt the Create symbol.
9. As a player, I want stick-press prompts to show L3 and R3.
10. As a player, I want stick-movement, stick-direction and D-pad prompts unchanged, since those controls are the same on both controllers.
11. As a player, I want HOME, capture and the Zelda Notes icon unchanged.
12. As a player, I want the new face glyphs to be the game's own solid disc with ✕ ○ □ △ knocked out, at the same disc size and with strokes as heavy as the original letters, so that they don't look pasted in.
13. As a player, I want L1, R1, L2 and R2 knocked out of the game's own shoulder and trigger shapes.
14. As a player, I want Options and Create on the game's disc too, so that the set stays consistent.
15. As a player, I want the glyphs single-coloured and tinted by the game like the originals, with no Sony colours.
16. As a player, I want the PS5 prompts everywhere the font is used: title menu, pause and item menus, tutorials, dialogue and help text with inline buttons, in every language.
17. As a player, I want the ocarina note display to show ✕ ○ □ △ L1 R1, each note keeping its original plate colour and look, so that songs name the buttons I press.
18. As a player, I want the on-screen action-command prompts to show ✕ ○ □ △, so that the prompt I see most often is right.
19. As a player, I want the glyphs sharp at the Mac's render resolutions.
20. As a player, I want to add the mod with one build flag (`--romfs-overlay`) and remove it by building without it.
21. As a player, I want the mod to leave everything else (text, other UI, models, audio) untouched.
22. As a player, I want the mod's README to tell me to keep "Buttons by letter" on, so that prompts and buttons agree.
23. As a player, I accept that PS5 prompts show whatever controller is connected.
24. As a player, I want the mod to work on 1.1.1 and 1.1.3, since their UI files are identical.
25. As a maintainer, I want the repo to hold only the tool and its tests, never game files or the generated mod.
26. As a maintainer, I want the tool to read the packed RomFS image directly, so that nothing needs extracting.
27. As a maintainer, I want the tool to check a SHA-256 of every file it reads against the values it was built for, and refuse with a clear error and write nothing on any mismatch.
28. As a maintainer, I want the tool to confirm each glyph and texture it replaces exists where expected, and fail closed otherwise.
29. As a maintainer, I want the tool to report every glyph and texture it replaced, and any size-table entries it raised.
30. As a maintainer, I want the output deterministic: same inputs, same bytes.
31. As a maintainer, I want the size table handled: if a changed file decompresses larger than its table entry, the overlay carries a size table with only that entry raised; otherwise the table is not written.
32. As a maintainer, I want the tool to stop with a clear message when the ASTC encoder is missing, naming how to install it.
33. As a maintainer, I want an optional preview (PNG of each changed glyph and texture beside the original), so that I can review the art before a game run.
34. As a maintainer, I want the ✕ ○ □ △ geometry shared with Engage's glyph code, so that both mods' symbols match in shape.
35. As a maintainer, I want tests that need no game data, so that CI can run them.
36. As a maintainer, I want the findings (files, code points, formats, size-table behaviour) in Ocarina of Time's game note.
37. As a maintainer, I want the game folder kept out of git and game data in the work folder, so that nothing large or copyrighted is committed by accident.

## Implementation Decisions

- **Mapping:** reuse `DM_PAD_LETTERS` unchanged. Label mapping as in Engage: A ✕, B ○, X □, Y △, L L1, R R1, ZL L2, ZR R2, + Options, − Create, stick press L3/R3.
- **Delivery:** a RomFS overlay through the existing `--romfs-overlay` flag. No host, launcher or NSP-script changes. Mac only; no iOS work or testing.
- **New module, the OoT mod builder** (an agent-run tool under `dm/`): command line `--romfs <RomFS folder or RomFS.img> --out <overlay folder> [--preview <folder>] [--astcenc <path>]`. Exit 0 with a report, or non-zero with nothing written. Its build-specific data (paths, SHA-256 of each input file, code-point table, texture names) lives in the tool as data.
- **Font edit:** decompress with dictionary 1, unwrap the bfotf (header + XOR), replace the CFF outlines of the changed code points with fontTools (advance widths and other glyphs kept), re-wrap with the same magic and key and the new length, recompress with the same dictionary. Each new glyph's knock-out geometry is placed inside the original glyph's plate, measured from its outline.
- **Texture edit:** parse the BNTX texture table, deswizzle (block-linear GOB order recovered in the work folder's scripts), decode the source texture to measure plate and colour, draw the PS5 version, encode (BC4 in the tool; ASTC 4×4 sRGB through an external `astcenc` executable), reswizzle and write back at the same offset and size. Every other byte of the BNTX is unchanged. Recompress with plain zstd.
- **Size table:** after building, compare each changed file's decompressed size with its entry; raise only the entries that are too small and write the table into the overlay only when an entry changed.
- **Shared glyph geometry:** the existing PS5 glyph module (Engage's renderer) gains a geometry layer: symbol shapes as paths in unit coordinates. Engage keeps rasterising them; OoT turns them into font outlines and texture art. Engage's output stays the same.
- **No dynamic switching** by connected controller.
- **Housekeeping:** add `games/` to `.gitignore`; keep extraction scripts and outputs in `0400486024DEC000-work`; remove the empty Linux venv there.

## Testing Decisions

- Good tests check behaviour from outside (files in, files out, exit code, report), not helpers.
- **Seam 1, the mod builder's `main()` end to end** on a synthetic RomFS built in the test: a zstd dictionary pack, a tiny wrapped font with a few button glyphs and one D-pad glyph, a small BNTX with two ocarina textures, one `KeyTexFont` mask and one unrelated texture, and a size table. Checks:
  - the listed glyphs and textures are replaced; the D-pad glyph, unrelated texture and all other bytes are unchanged;
  - the output mirrors RomFS paths (usable as `--romfs-overlay`);
  - the size table is written only when an entry needs raising, and only that entry changes;
  - a checksum mismatch or a missing glyph or texture exits non-zero and writes nothing;
  - two runs give identical output.
- **Seam 2, the PS5 glyph module's existing tests,** extended: the shared geometry yields the same shapes as pixels and as outlines, and Engage's rasterised output is unchanged.
- **ASTC encoder injected** through `--astcenc`: tests pass a small fake encoder, so CI needs no real one; a separate test covers a missing encoder (clear error, nothing written).
- **Prior art:** Engage's mod-builder and glyph tests (fixture built in the test, run through `main()`), and the other fixture-based tool tests in `dm/tools/tests/`.
- **On the real game (by hand, Mac, English):** with the overlay and "Buttons by letter" on, screenshots of the title menu, pause menu, a tutorial prompt, the action HUD, an ocarina song and dialogue with an inline button; confirm Cross confirms and Circle backs out. Record results in the game note.
- A tools-only change with no host or chain change needs no `regress.py` games run; say so in the PR.

## Out of Scope

- iOS / the iPhone IPA.
- Controller illustrations on the controls screens (`Controller_*`, `ControllerGuide_*`): redrawing a PS5 controller is a separate art job; noted as open in the game note.
- Prompts changing with the connected controller.
- HOME, capture, D-pad, sticks and stick-direction glyphs.
- Host, launcher or NSP-script changes, or auto-enabling "Buttons by letter".
- Game builds whose files differ from the checked 1.1.1 / 1.1.3 files.
- Testing languages other than English.
- PS5-specific features (touchpad, adaptive triggers, light bar).

## Further Notes

- The ASTC encoder is ARM's `astcenc` (`brew install astc-encoder`); the Mac tool venv already has fontTools, zstandard, Pillow, numpy and texture2ddecoder.
- The rewritten `Common.bntx` is about 65 MB compressed in the overlay; that's accepted.
- Open risks: whether the game also checks font or texture integrity beyond the size table; whether the layout's `.buil` files size the icon panes from glyph metrics (advance widths are kept to avoid this); ocarina plate colours may come from pane colours in `.buil` files rather than the textures.
- Decisions came from a grilling session with the user on 2026-12-30.
