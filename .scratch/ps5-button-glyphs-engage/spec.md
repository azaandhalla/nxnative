# Spec: PlayStation 5 button prompts for Fire Emblem Engage

Status: ready-for-agent

## Problem Statement

I play Fire Emblem Engage (profile `0100A6301214E000`, update 2.0.0) through nxnative with a PlayStation 5 controller. The game shows Nintendo button prompts (A, B, X, Y, L, R, ZL, ZR, +, −), so every prompt makes me work out which PS5 button it means. By default the host maps face buttons by position, so Cross (bottom) acts as Switch B (back) and Circle acts as A (confirm). That is the reverse of the PlayStation convention, where Cross confirms and Circle goes back. I turned on "Buttons by letter" hoping it would make the prompts look right; it changed the mapping but not the prompts, so the game still looked wrong.

## Solution

Two parts:

1. **Mapping (already exists):** the launcher setting "Buttons by letter" (`DM_PAD_LETTERS=1`) maps by label: Cross → A (confirm), Circle → B (back), Square → X, Triangle → Y. It stays on. No new host code and no automatic enabling, since that would be a game-specific rule the project avoids.
2. **Prompts (new):** a mod-builder tool in the repo reads Engage's own Unity asset bundles from the game's extracted RomFS. It redraws every button-prompt sprite as a PlayStation 5 glyph in Engage's own visual style, and writes the changed bundles to a RomFS overlay folder in the game's NSP folder (`games/Fire Emblem Engage [NSZ]/mods/ps5_glyphs/romfs/`). The player builds with `--romfs-overlay` pointing at that folder. While the mod is installed, the game always shows PS5 prompts, whatever controller is connected.

## User Stories

1. As a PS5 controller player, I want Cross to confirm in Engage, so that menus behave as on a PlayStation.
2. As a PS5 controller player, I want Circle to go back or cancel, so that I don't back out of menus by accident.
3. As a PS5 controller player, I want Square and Triangle to stand for Switch X and Y, so that the button layout follows the labels consistently.
4. As a player, I want the game's A prompt to show ✕, so that the prompt names the button I press.
5. As a player, I want the B prompt to show ○.
6. As a player, I want the X prompt to show □ and the Y prompt to show △, matching the host's letter mapping (Square → X, Triangle → Y), so that every face prompt names the button that triggers it.
7. As a player, I want L and R prompts to show L1 and R1.
8. As a player, I want ZL and ZR prompts to show L2 and R2.
9. As a player, I want the + prompt to show Options and the − prompt to show Create.
10. As a player, I want left and right stick-click prompts to show L3 and R3.
11. As a player, I want stick-movement prompts to stay recognisable as left and right sticks.
12. As a player, I want D-pad prompts unchanged, since the D-pad is the same on both controllers.
13. As a player, I want the new glyphs to match Engage's prompt style (plate shape, colours, outline, weight, size, padding), so that they don't look pasted in.
14. As a player, I want the glyphs to look the same everywhere the game shows a prompt: menus, battle maps, the Somniel, tutorials and dialogue or help text with inline button icons.
15. As a player, I want the glyphs to stay sharp at the resolutions the game renders on Mac and iPhone, so that they aren't blurry next to the originals.
16. As a player, I want the mod to work on the Mac app and the iPhone IPA, so that I get the same prompts on both.
17. As a player, I want to add the mod with one build flag (`--romfs-overlay`) alongside my existing exefs patch (`EngageRaiseDifficulty`), so that my mods combine.
18. As a player, I want the mod to leave everything else in the game untouched (text, other UI, models, audio), so that nothing else changes or breaks.
19. As a player, I want to remove the mod by building without the flag, so that going back is easy.
20. As a player, I want the mod's README to tell me to keep "Buttons by letter" on, so that prompts and buttons agree.
21. As a player, I want the PS5 prompts to show even when a different controller is connected, which is accepted (no dynamic switching).
22. As a maintainer, I want the repo to hold only the tool, never Engage's assets or the generated mod, so that no game files are committed.
23. As a maintainer, I want the tool to run from the shared tool venv with the game's extracted RomFS as input and an output folder as argument, so that it fits the existing workflow.
24. As a maintainer, I want the tool to stop with a clear error when it finds no prompt sprites (for example on a different game build), rather than writing an empty or partial mod.
25. As a maintainer, I want the tool to report which bundles and sprites it replaced, so that I can check its reach.
26. As a maintainer, I want the tool to be repeatable: same inputs, same output, so that rebuilding the mod is safe.
27. As a maintainer, I want the tool to work only on the builds it was checked on (the 2.0.0 RomFS), and refuse or warn on others, so that it never silently produces a wrong mod.
28. As a maintainer, I want any loading constraint the game puts on changed bundles (an Addressables catalog CRC, a hash or size check) handled or ruled out, so that the game loads the mod's bundles rather than failing or falling back.
29. As a maintainer, I want the findings (which bundles hold the prompts, the sprite names, the catalog behaviour) recorded in Engage's game note, so that the next person doesn't have to dig again.
30. As a maintainer, I want automated tests of the tool that need no game data, so that CI can run them.

## Implementation Decisions

- **Mapping:** reuse `DM_PAD_LETTERS` unchanged. Glyph-to-Switch-button table (label mapping): A → ✕ Cross, B → ○ Circle, X → □ Square, Y → △ Triangle, L → L1, R → R1, ZL → L2, ZR → R2, + → Options, − → Create, L-stick click → L3, R-stick click → R3. D-pad unchanged. Note that this puts □ where Nintendo's X sits (top) and △ where Y sits (left): prompts follow the button pressed, not its position.
- **Delivery:** a RomFS overlay (LayeredFS-style) through the existing `--romfs-overlay` flag / `DM_ROMFS_OVERLAY`. No host, launcher or NSP-script changes.
- **Where things live:** the tool and its tests are in the repo, under `dm/` (agent-run tools), keyed to Engage's profile and its build. Input is the extracted RomFS in the game's work folder (`<NSP folder>/0100A6301214E000-work`); output is the overlay folder in the NSP folder. No game-derived files in the repo.
- **Bundle handling:** read and write Unity 2020.3.18f1 asset bundles in Python (UnityPy or similar, installed in the shared tool venv). Replace only the textures or sprites that hold button prompts; keep every other object, the bundle's file name and its compression. When a prompt shares an atlas texture with other art, redraw only the prompt rectangles and keep the rest of the atlas pixel for pixel.
- **Finding the prompts:** locate them by sprite or texture name and atlas rectangle in the 2.0.0 RomFS (UI atlases and any TextMeshPro sprite assets used for inline icons). Record the found set in the tool as data tied to that build. The tool fails closed if any expected sprite is missing.
- **Art:** original glyphs drawn by the tool (no Sony artwork): the standard ✕ ○ □ △ shapes and L1/R1/L2/R2/L3/R3/Options/Create labels. Style is copied from Engage's own prompt sprites: plate shape, fill and outline colours, stroke weight, font weight for text labels, size, padding, pivot. Each glyph keeps the original sprite's pixel size and position.
- **Loading checks:** before the tool is called done, confirm whether Engage's Addressables catalog checks bundle CRC or size. If it does, the tool must also write a matching catalog (or the change is reconsidered); a cut in the game's code is a last resort and would need its own justification in the game note.
- **Fixed prompts:** no switching by connected controller (that would need hooking the game's IL2CPP code).

## Testing Decisions

- **One seam:** the tool's command line, run end to end: RomFS folder in, overlay folder out. Tests check behaviour seen from outside, not internal helpers.
- **Fixture:** a tiny Unity bundle generated inside the test (no game data), holding a few sprites named like Engage's prompts, one D-pad sprite and an unrelated texture in a shared atlas.
- **Checks:**
  - each prompt sprite is replaced, and keeps its size, pivot and atlas rectangle;
  - atlas pixels outside prompt rectangles, the D-pad sprite and unrelated objects are unchanged;
  - the output mirrors RomFS paths and bundle file names (usable as `--romfs-overlay`);
  - a RomFS missing an expected prompt sprite makes the tool exit non-zero and write nothing;
  - two runs give identical output.
- **Prior art:** fixture-based tool tests in `dm/tools/tests/` (`test_exefs_patch.py`, `test_exl_mod.py`).
- **On the real game (by hand, not automated):** a Mac run with the overlay and "Buttons by letter" on, with screenshots of the title menu, a battle map, a tutorial or help screen with inline icons, and the Somniel. Confirm that Cross confirms and Circle backs out. Record the results in Engage's game note.
- Per the project's dev loop, a tools-only change with no host or chain change needs no `regress.py` games run; say so in the PR.

## Out of Scope

- Changing which prompts show based on the connected controller.
- PS5 prompts for any other game, or a general glyph system for all games (the shared Nintendo extension font made by `make_ext_font.py` is not changed).
- The iOS on-screen touch overlay's labels and the Mac/iOS host prompts (Home-quit, controller applet).
- New host, launcher or NSP-script code, or auto-enabling "Buttons by letter".
- DLC content, unless its bundles reuse the same prompt sprites (then it's covered at no extra cost).
- Game builds other than 2.0.0.
- PS5-specific features (touchpad, adaptive triggers, light bar).

## Further Notes

- Engage: Unity 2020.3.18f1 IL2CPP, SDK 12.3.7, NVN; modules `main`, `subsdk0`, `sdk`. The NSP folder already has `mods/exefs_patches/EngageRaiseDifficulty`, applied with `--exefs-patches`.
- Without "Buttons by letter" the new prompts would be wrong (✕ would need Circle). The mod's README says this.
- Open risks: the Addressables CRC check; inline icons inside text possibly coming from a font atlas instead of sprites; prompts possibly being localised per language (one set of bundles per region).
- Decisions came from a grilling session with the user on 2026-12-30.
