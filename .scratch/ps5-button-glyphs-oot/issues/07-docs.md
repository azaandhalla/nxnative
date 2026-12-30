# 07 Docs: game note, mod README, reference

Status: ready-for-agent
Type: task
Spec: ../spec.md
Blocked by: 06

Record the findings in the OoT game note (`dm/games/0400486024DEC000/README.md`): font, code points, textures and formats, bfotf wrap, size table, swizzle; controller illustrations open. A general mechanism (bfotf wrapping, `RESTBL` slack, BNTX GOB order) goes in the right `docs/reference` entry if it holds beyond OoT, then `python3 dm/tools/docs_symptoms.py`. Write the mod's README in `<NSP folder>/mods/ps5_glyphs/` (build flag, keep "Buttons by letter" on, how to rebuild/remove). Follow AGENTS.md "Where a new finding goes".

## Acceptance
- `dm/tools/tests/test_docs.py` passes (host-run).
