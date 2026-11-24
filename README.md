# The Only Cure+ – Xanny Body fit

Compatibility patch mod: `TheOnlyCurePlusXannyBody/` (Project Zomboid Build 42.22).

Enable after **The Only Cure+** and **Xanny Body**. Don't enable it together with *The Only Cure+ – TombBody fit*. Xanny Body is already incompatible with TombBody anyway.

## What it changes

| Problem | Fix |
|---|---|
| Stumps were shaped for the vanilla body, so they floated or clipped at Xanny's shoulders, hips and limbs | All 36 stump meshes are cut from Xanny Body's own female and male body meshes. Each one covers exactly what the amputation masks hide, is clipped where TOC's stump ends, and is capped. |
| Stump skin didn't match: TOC reads the skin name looking for `FemaleBodyNN`/`MaleBodyNN`, didn't recognise Xanny's names and fell back to male tone 1 | The stump items list every Xanny body texture (1,937: faces × tones × underwear/nude, male faces, zombie decay stages, vanilla names). Lua picks the one the body is wearing (`getSkinTexture()`). |
| Prosthesis sockets and sleeves were fitted to the vanilla limb | All 360 prosthesis meshes are refitted to Xanny's limbs with a smoothed surface-offset transfer. Hands, hooks and blades move rigidly with their socket. |

All patched models are skinned with Xanny Body's own bind pose. Xanny's female body is bound to a different skeleton pose than the vanilla female (arm joints sit about 1.4 cm apart). With the vanilla matrices, posed stumps and prostheses drifted off Xanny's arm by up to 15 mm.

**No clipping with clothes (1.0.3).** On a Xanny character, the body and the clothing painted on it are masked with Xanny's own mask folders. Xanny's LeftArm/RightArm masks also covered part of the chest, so an arm amputation erased that patch of shirt and the stump redrew it as bare skin. The patch overrides Xanny's eight limb masks (`textures/XannyBody50/BaseMasks`, `textures/XBMale02/BaseMasks17`). Each one is rebuilt from the body's own faces, with every pixel belonging to exactly one face, and the chest/shoulder part moves to the Chest mask, which jackets and jumpers still hide. Stumps now redraw only the limb, so tops painted on the body stay intact. Wound caps switch to an empty model under prostheses and under sleeves or trousers that cover the limb.

**Wound caps (1.0.2).** Each stump also wears a thin hidden overlay item (`TOCXanny.StumpCap_<limb>`, in its own `tocxanny:Cap*` body location) on the stump end. Fresh stumps get a bloody wound and healed ones a pink scar, tinted to Xanny's six skin tones (zombies get their own). Lua wrapped around TOC+'s `ItemsController` keeps the cap matched to the stump, including healing, removal, prostheses (alt model) and zombie stumps. It also checks players once per game minute, so existing saves get caps.

## Rebuilding

Needs Python 3 with numpy and Pillow, and the game installed (vanilla body meshes and masks are read from it; override with `PZ_GAME`). The source mods must sit next to this README as `TheOnlyCurePlus/` and `XannyBody/`.

```
python tools/build_stumps.py       # limb masks (via make_masks.py) + stump meshes + wound caps
python tools/make_cap_textures.py  # wound cap textures -> 42/media/textures/TOCXanny/Caps
python tools/build_prosthesis.py   # prosthesis    -> 42/media/models_X/Prosthesis
python tools/build_patch.py        # XMLs, Lua, fileGuidTable, mod.info
python tools/sheet.py out.png [filter] [tint]   # preview stumps on the Xanny body
python tools/export_blender_preview.py           # OBJs of body (game masks applied) + stump + cap -> blender_preview/
blender --background --python tools/blender_scene.py -- blender_preview   # builds blender_preview/stump_preview.blend
```

Rerun all three after either source mod updates, especially if Xanny Body adds faces or skin tones, so the skin list stays complete.
