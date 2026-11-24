"""Generate the non-mesh parts of the patch mod: stump clothing XMLs, skin index Lua, fileGuidTable, mod.info.

Stumps are drawn with the character's own skin texture. Every texture Xanny Body can put on a body
(player skins, underwear/nude variants, male faces, zombie decay stages, vanilla-named fallbacks) is
listed as a textureChoice, and the Lua picks the index matching getSkinTexture().
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import TOC, XANNY, OUT, OUT_MEDIA

MOD_ID = "TheOnlyCurePlusXannyBody"
VERSION = "1.0.8"
AMP_XML = os.path.join(TOC, "clothing", "clothingItems")


def skin_textures():
    root = os.path.join(XANNY, "textures", "Body")
    names = []
    for d, _dirs, files in os.walk(root):
        for f in files:
            if f.lower().endswith(".png"):
                rel = os.path.relpath(os.path.join(d, f), root).replace("\\", "/")[:-4]
                names.append(rel)
    # vanilla-named textures first (stable low indices), then the rest sorted
    flat = sorted(n for n in names if "/" not in n)
    deep = sorted(n for n in names if "/" in n)
    return flat + deep


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def build_xmls(skins):
    guids = []
    for f in sorted(os.listdir(AMP_XML)):
        if not f.startswith("Amputation_"): continue
        t = open(os.path.join(AMP_XML, f), encoding="utf-8").read()
        guids.append((f, re.search(r"<m_GUID>([^<]+)</m_GUID>", t).group(1)))
        head = t[:t.index("<textureChoices>")]
        choices = "".join(f"    <textureChoices>Body/{s}</textureChoices>\n" for s in skins)
        write(os.path.join(OUT_MEDIA, "clothing", "clothingItems", f), head.rstrip() + "\n" + choices + "</clothingItem>\n")
    return guids


CAP_STATES = ["fresh", "healed"]
CAP_TINTS = ["t1", "t2", "t3", "t4", "t5", "t6", "zombie"]


def cap_location(limb):
    side = limb[-1]
    group = "Arm" if limb.split("_")[0] in ("Hand", "ForeArm", "UpperArm") else "Leg"
    return f"tocxanny:Cap{group}_{side}"


def build_caps():
    """wound-cap items: one hidden clothing item per TOC stump item, same models layout, own textures"""
    import uuid
    guids, items = [], []
    choices = "".join(f"    <textureChoices>TOCXanny\\Caps\\cap_{s}_{t}</textureChoices>\n" for s in CAP_STATES for t in CAP_TINTS)
    for f in sorted(os.listdir(AMP_XML)):
        if not f.startswith("Amputation_"): continue
        limb = f[len("Amputation_"):-4]
        t = open(os.path.join(AMP_XML, f), encoding="utf-8").read()
        # main models = the cap; alternative models = an empty mesh. TOC+ switches stumps to their alternative
        # model under a prosthesis, and this patch also switches the cap under covering clothes, so the wound
        # never pokes through a sleeve, trouser leg or prosthesis socket.
        main = re.findall(r"<(m_(?:Male|Female)Model)>Amputation.([^<]+)</", t)
        models = [(tag, "Cap_" + m) for tag, m in main] + [(tag.replace("m_", "m_Alt"), "CapHidden_" + m) for tag, m in main]
        guid = str(uuid.uuid5(uuid.NAMESPACE_URL, "tocxanny/stumpcap/" + limb))
        xml_name = f"TOCXanny_StumpCap_{limb}.xml"
        body = "".join(f"    <{tag}>TOCXanny\\{model}</{tag}>\n" for tag, model in models)
        write(os.path.join(OUT_MEDIA, "clothing", "clothingItems", xml_name),
              '<?xml version="1.0" encoding="utf-8"?>\n<clothingItem>\n' + body +
              f"    <m_GUID>{guid}</m_GUID>\n    <m_Static>false</m_Static>\n"
              "    <m_AllowRandomHue>false</m_AllowRandomHue>\n    <m_AllowRandomTint>false</m_AllowRandomTint>\n"
              "    <m_MasksFolder>none</m_MasksFolder>\n" + choices + "</clothingItem>\n")
        guids.append((xml_name, guid))
        items.append(f"""    item StumpCap_{limb}
    {{
        ItemType = base:clothing,
        DisplayCategory = Amputation,
        hidden = true,
        ClothingItem = TOCXanny_StumpCap_{limb},
        BodyLocation = {cap_location(limb)},
        Weight = 0,
        Cosmetic = true,
        Insulation = 0.0,
        WindResistance = 0.0,
        WaterResistance = 0.0,
        CanHaveHoles = false,
    }}
""")
    write(os.path.join(OUT_MEDIA, "scripts", "TOCXanny_caps.txt"),
          "module TOCXanny\n{\n    imports\n    {\n        Base\n    }\n    /* Wound caps worn over The Only Cure+ stumps (Xanny Body patch). */\n"
          + "".join(items) + "}\n")
    locs = sorted({cap_location(f[len("Amputation_"):-4]) for f in os.listdir(AMP_XML) if f.startswith("Amputation_")})
    write(os.path.join(OUT_MEDIA, "registries.lua"),
          "_TOCXannyRegistries = {}\n_TOCXannyRegistries.bodylocations = {\n"
          + "".join(f'    ["{l}"] = ItemBodyLocation.register("{l}"),\n' for l in locs) + "}\n")
    write(os.path.join(OUT_MEDIA, "lua", "shared", "TOCXanny", "BodyLocations.lua"), r'''-- Body locations for the wound caps. They only hold a cosmetic overlay mesh, so their position in the
-- group does not matter; what matters is that they exist (other mods may rebuild the "Human" group) and
-- that an arm prosthesis switches the arm cap to its alternative model, exactly like TOC+ does for the stump.
local CAP_LOCATIONS = { ''' + ", ".join(f'"{l}"' for l in locs) + r''' }

local function id(name)
    local ok, res = pcall(function() return ItemBodyLocation.get(ResourceLocation.of(name)) end)
    return ok and res or nil
end

local function ensure(when)
    local ok, err = pcall(function()
        local group = BodyLocations.getGroup("Human")
        for _, name in ipairs(CAP_LOCATIONS) do
            local loc = id(name)
            if loc then
                group:getOrCreateLocation(loc)
                local l = group:getLocation(loc)
                if l then l:setMultiItem(false) end
            end
        end
        -- the cap switches to its empty alternative model under a prosthesis and under real (mesh) clothing
        -- covering the limb - the same garment lists TOC+ uses to tuck prostheses under sleeves / trousers
        local BL = ItemBodyLocation
        local ARM_COVER = { BL.JERSEY, BL.JACKET_SUIT, BL.JACKET, BL.JACKET_DOWN, BL.SWEATER, BL.SWEATER_HAT, BL.JACKET_BULKY,
                            BL.JACKET_HAT, BL.JACKET_HAT_BULKY, BL.BOILERSUIT, BL.FULL_SUIT_HEAD, BL.FULL_SUIT, BL.BATH_ROBE, BL.FULL_ROBE }
        local LEG_COVER = { BL.PANTS, BL.PANTS_EXTRA, BL.BOILERSUIT, BL.FULL_SUIT, BL.FULL_SUIT_HEAD, BL.BATH_ROBE, BL.FULL_ROBE }
        local function hideUnder(covering, cap)
            if covering and cap and group:getLocation(covering) and group:getLocation(cap) then
                group:setAltModel(covering, cap)
            end
        end
        for _, side in ipairs({ "L", "R" }) do
            local armCap, legCap = id("tocxanny:CapArm_" .. side), id("tocxanny:CapLeg_" .. side)
            hideUnder(id("toc:ArmProst_" .. side), armCap)
            hideUnder(id("toc:LegProst_" .. side), legCap)
            for _, covering in ipairs(ARM_COVER) do hideUnder(covering, armCap) end
            for _, covering in ipairs(LEG_COVER) do hideUnder(covering, legCap) end
        end
    end)
    if not ok then print("[TOCXanny] body locations (" .. when .. "): " .. tostring(err)) end
end

ensure("load")
if Events then
    if Events.OnGameBoot then Events.OnGameBoot.Add(function() ensure("OnGameBoot") end) end
    if Events.OnInitWorld then Events.OnInitWorld.Add(function() ensure("OnInitWorld") end) end
end
''')
    write(os.path.join(OUT_MEDIA, "lua", "shared", "TOCXanny", "Caps.lua"), r'''-- Wound caps: a thin overlay worn on top of every TOC+ stump, bloody while the stump is fresh and a
-- scar once TOC+ marks it healed (cicatrized). The stump itself keeps the body's skin texture.
-- textureChoices index = (healed and 7 or 0) + tint, tint 0..5 = Xanny skin tones, 6 = zombie.
local Caps = {}
Caps.STUMP = "TOC.Amputation_"
Caps.CAP = "TOCXanny.StumpCap_"

local VANILLA_TONE = { [1] = 0, [2] = 1, [3] = 2, [4] = 4, [5] = 5 }

---@param chr IsoGameCharacter
function Caps.Tint(chr)
    local name
    pcall(function() name = chr:getHumanVisual():getSkinTexture() end)
    name = string.lower(tostring(name or ""))
    if name:find("decay", 1, true) or name:find("zed", 1, true) then return 6 end
    local tone = name:match("tone0(%d)")
    if tone then
        local n = tonumber(tone)
        if n and n >= 1 and n <= 6 then return n - 1 end
    end
    local vanilla = name:match("body0(%d)")
    if vanilla then return VANILLA_TONE[tonumber(vanilla)] or 2 end
    pcall(function() if instanceof(chr, "IsoZombie") then name = "zombie" end end)
    if name == "zombie" then return 6 end
    return 2
end

function Caps.TextureIndex(chr, healed)
    return (healed and 7 or 0) + Caps.Tint(chr)
end

local function isHealed(pl, limb)
    local ok, DC = pcall(require, "TOC/Controllers/DataController")
    if not ok or type(DC) ~= "table" or not DC.GetReady then return false end
    local dc
    pcall(function() dc = DC.GetReady(pl:getUsername()) end)
    if not dc then return false end
    local healed = false
    pcall(function() healed = dc:getIsCicatrized(limb) end)
    return healed == true
end

local function send(pl, loc, item)
    if isServer() then pcall(function() sendClothing(pl, loc, item) end) end
end

local function removeCap(pl, item)
    local loc = item:getBodyLocation()
    pcall(function() pl:removeWornItem(item) end)
    send(pl, loc, nil)
    pl:getInventory():Remove(item)
    if isServer() then pcall(function() sendRemoveItemFromContainer(pl:getInventory(), item) end) end
end

---Make the worn caps match the worn stumps.
---@param pl IsoPlayer
---@param overrides table|nil limb -> healed, for a state TOC+ is setting right now
function Caps.Sync(pl, overrides)
    if not pl or (isClient() and not pl:isLocalPlayer()) then return end
    if isClient() then return end -- in multiplayer the server owns the inventory; it runs this itself
    local stumps, caps = {}, {}
    local worn = pl:getWornItems()
    for i = 1, worn:size() do
        local it = worn:get(i - 1)
        local item = it and it:getItem()
        if item then
            local ft = item:getFullType()
            if ft:sub(1, #Caps.STUMP) == Caps.STUMP then stumps[ft:sub(#Caps.STUMP + 1)] = item end
            if ft:sub(1, #Caps.CAP) == Caps.CAP then caps[ft:sub(#Caps.CAP + 1)] = item end
        end
    end
    local changed = false
    -- stale caps first (their stump was removed or replaced), so a new cap can take the location
    for limb, cap in pairs(caps) do
        if not stumps[limb] then removeCap(pl, cap); caps[limb] = nil; changed = true end
    end
    local inv = pl:getInventory()
    for limb, _ in pairs(stumps) do
        local healed = overrides and overrides[limb]
        if healed == nil then healed = isHealed(pl, limb) end
        local idx = Caps.TextureIndex(pl, healed)
        local cap = caps[limb]
        if not cap then
            cap = inv:FindAndReturn(Caps.CAP .. limb) or inv:AddItem(Caps.CAP .. limb)
            if cap then
                pcall(function() cap:getVisual():setTextureChoice(idx) end)
                if isServer() then pcall(function() sendAddItemToContainer(inv, cap) end) end
                pl:setWornItem(cap:getBodyLocation(), cap)
                send(pl, cap:getBodyLocation(), cap)
                changed = true
            end
        else
            local cur
            pcall(function() cur = cap:getVisual():getTextureChoice() end)
            if cur ~= idx then
                pcall(function() cap:getVisual():setTextureChoice(idx) end)
                send(pl, cap:getBodyLocation(), cap)
                changed = true
            end
        end
    end
    -- loose cap items left in the inventory (e.g. after a load) are removed
    pcall(function()
        local items = inv:getItems()
        for i = items:size() - 1, 0, -1 do
            local it = items:get(i)
            local ft = it and it:getFullType()
            if ft and ft:sub(1, #Caps.CAP) == Caps.CAP and not pl:isEquippedClothing(it) then
                inv:Remove(it); changed = true
            end
        end
    end)
    if changed then pl:resetModelNextFrame() end
end

---Zombies: add the cap next to the stump visual TOC+ gives them.
function Caps.AddZombieCap(zombie, amputationFullType)
    if type(amputationFullType) ~= "string" or amputationFullType:sub(1, #Caps.STUMP) ~= Caps.STUMP then return end
    local limb = amputationFullType:sub(#Caps.STUMP + 1)
    pcall(function()
        local visuals = zombie:getItemVisuals()
        local v = ItemVisual:new()
        v:setItemType(Caps.CAP .. limb)
        v:setTextureChoice(Caps.TextureIndex(zombie, false))
        visuals:add(v)
        zombie:resetModelNextFrame()
    end)
end

local ok, ZombieStumps = pcall(require, "TOC/Handlers/ZombieStumps")
if ok and type(ZombieStumps) == "table" and ZombieStumps.Spawn and not ZombieStumps.__tocxannyCaps then
    local spawn = ZombieStumps.Spawn
    ZombieStumps.Spawn = function(zombie, amputationFullType, ...)
        local r = spawn(zombie, amputationFullType, ...)
        Caps.AddZombieCap(zombie, amputationFullType)
        return r
    end
    ZombieStumps.__tocxannyCaps = true
end

-- existing saves and anything missed: check the local / online players now and then
local function syncAll()
    if isClient() then return end
    pcall(function()
        if isServer() then
            local list = getOnlinePlayers()
            for i = 0, list:size() - 1 do Caps.Sync(list:get(i)) end
        else
            for i = 0, getNumActivePlayers() - 1 do
                local pl = getSpecificPlayer(i)
                if pl then Caps.Sync(pl) end
            end
        end
    end)
end
Caps.SyncAll = syncAll
if Events then
    if Events.OnGameStart then Events.OnGameStart.Add(syncAll) end
    if Events.OnCreatePlayer then Events.OnCreatePlayer.Add(function(_, pl) Caps.Sync(pl) end) end
    if Events.EveryOneMinute then Events.EveryOneMinute.Add(syncAll) end
end

return Caps
''')
    return guids


def build_guid_table(guids):
    rows = "".join(f"    <files>\n        <path>media/clothing/clothingItems/{f}</path>\n        <guid>{g}</guid>\n    </files>\n"
                   for f, g in guids)
    write(os.path.join(OUT_MEDIA, "fileGuidTable.xml"),
          '<?xml version="1.0" encoding="utf-8"?>\n<fileGuidTable>\n' + rows + "</fileGuidTable>\n")


def build_lua(skins):
    entries = ",\n".join(f'    ["{s.lower()}"] = {i}' for i, s in enumerate(skins))
    write(os.path.join(OUT_MEDIA, "lua", "shared", "TOCXanny", "SkinIndex.lua"), f"""-- Generated by tools/build_patch.py. Do not edit by hand.
-- Maps a body skin texture name (lower case, as getSkinTexture() returns it, without "Body/")
-- to its 0-based index in the stump items' textureChoices.
return {{
{entries}
}}
""")
    write(os.path.join(OUT_MEDIA, "lua", "shared", "TOCXanny", "Skin.lua"), r'''-- The Only Cure+ x Xanny Body: pick the stump texture that matches the body's own skin.
-- The patched stump meshes are cut from Xanny Body's body and keep its UVs, so drawing them
-- with the same skin texture the body uses makes the stump match exactly.
local SkinIndex = require("TOCXanny/SkinIndex")
local Skin = {}

local function normalize(name)
    if not name then return nil end
    name = string.lower(tostring(name)):gsub("\\", "/"):gsub("%.png$", "")
    name = name:gsub("^media/textures/", ""):gsub("^body/", "")
    return name
end

---@param visual HumanVisual
---@param female boolean
---@return number|nil
function Skin.IndexForVisual(visual, female)
    local name
    pcall(function() name = visual:getSkinTexture() end)
    local idx = SkinIndex[normalize(name) or ""]
    if idx then return idx end
    -- unknown name (another mod's skin, or nil): fall back to the vanilla-named body of the same tone
    local digit = name and tostring(name):match("(%d)[^%d]*$")
    local n = digit and tonumber(digit) or 1
    if n < 1 or n > 5 then n = 1 end
    local fallback = (female and "femalebody0" or "malebody0") .. n
    return SkinIndex[fallback] or 0
end

---@param chr IsoGameCharacter
function Skin.IndexForCharacter(chr)
    local female = false
    pcall(function() female = chr:isFemale() end)
    local visual
    pcall(function() visual = chr:getHumanVisual() end)
    if not visual then return 0 end
    return Skin.IndexForVisual(visual, female)
end

-- zombies (shared, so MP clients that never load media/lua/server get it too)
local ok, ZombieStumps = pcall(require, "TOC/Handlers/ZombieStumps")
if ok and type(ZombieStumps) == "table" then
    ZombieStumps.GetTextureIndex = function(zombie) return Skin.IndexForCharacter(zombie) end
end

return Skin
''')
    write(os.path.join(OUT_MEDIA, "lua", "server", "TOCXanny", "ItemsControllerPatch.lua"), r'''-- The Only Cure+ x Xanny Body: stump textures for players and zombies follow the body skin.
-- Healed and bleeding stumps both use the skin texture: the bloody variants TOC+ ships are painted
-- for the vanilla body and would not line up with Xanny Body's skin.
local Skin = require("TOCXanny/Skin")
local ok, ItemsController = pcall(require, "TOC/Controllers/ItemsController")
if not ok or type(ItemsController) ~= "table" then
    print("[TOCXanny] The Only Cure+ ItemsController not found; stump skins not patched")
    return
end

if ItemsController.Player then
    ItemsController.Player.GetAmputationTexturesIndex = function(playerObj, _isCicatrized, _limbName)
        return Skin.IndexForCharacter(playerObj)
    end
end
if ItemsController.Zombie then
    ItemsController.Zombie.GetAmputationTexturesIndex = function(zombie) return Skin.IndexForCharacter(zombie) end
end
print("[TOCXanny] stump skins follow Xanny Body skin textures")

-- wound caps follow every stump change TOC+ makes
local Caps = require("TOCXanny/Caps")
local P = ItemsController.Player
if P and not P.__tocxannyCaps then
    P.__tocxannyCaps = true
    local spawn, override, remove = P.SpawnAmputationItem, P.OverrideAmputationItemVisuals, P.RemoveClothingItem
    if spawn then
        P.SpawnAmputationItem = function(playerObj, limbName, ...)
            local r = spawn(playerObj, limbName, ...)
            pcall(Caps.Sync, playerObj, { [limbName] = false })
            return r
        end
    end
    if override then
        P.OverrideAmputationItemVisuals = function(playerObj, limbName, isCicatrized, ...)
            local r = override(playerObj, limbName, isCicatrized, ...)
            pcall(Caps.Sync, playerObj, { [limbName] = isCicatrized == true })
            return r
        end
    end
    if remove then
        P.RemoveClothingItem = function(playerObj, clothingItem, ...)
            local isStump = false
            pcall(function() isStump = clothingItem:getFullType():sub(1, #Caps.STUMP) == Caps.STUMP end)
            local r = remove(playerObj, clothingItem, ...)
            if isStump then pcall(Caps.Sync, playerObj) end
            return r
        end
    end
end
-- TOC+ keeps its own reference to the zombie spawner; point it at the wrapped one (adds the cap)
local okZ, ZombieStumps = pcall(require, "TOC/Handlers/ZombieStumps")
if okZ and ItemsController.Zombie and type(ZombieStumps) == "table" then
    ItemsController.Zombie.SpawnAmputationItem = ZombieStumps.Spawn
end
print("[TOCXanny] wound caps follow TOC+ stumps")
''')
    # make sure the shared patch is applied even if nothing requires it first
    write(os.path.join(OUT_MEDIA, "lua", "shared", "TOCXanny_Init.lua"),
          'require("TOCXanny/Skin")\nrequire("TOCXanny/BodyLocations")\nrequire("TOCXanny/Caps")\n')


DESCRIPTION = ("Compatibility patch for The Only Cure+ and Xanny Body: stumps are cut from Xanny Body's own female and male "
               "bodies so shoulders, hips and limbs line up, and they use the character's Xanny skin texture "
               "(any face, tone, underwear/nude option and zombie decay stage). Load after The Only Cure+ and Xanny Body.")


def build_modinfo():
    info = f"""name=The Only Cure+ - Xanny Body fit
id={MOD_ID}
icon=icon.png
poster=poster.png
author=Luke
modversion={VERSION}
versionMin=42.22
require=\\TheOnlyCurePlus,\\XannyBody
loadModAfter=\\TheOnlyCurePlus,\\XannyBody
incompatible=\\TheOnlyCurePlusTombBody
description={DESCRIPTION}
"""
    write(os.path.join(OUT, "42", "mod.info"), info)
    write(os.path.join(OUT, "common", "README.txt"),
          "Build 42 needs this folder in every mod. This file keeps it from being dropped as an empty folder.\n")


def main():
    skins = skin_textures()
    guids = build_xmls(skins)
    guids += build_caps()
    build_guid_table(guids)
    build_lua(skins)
    build_modinfo()
    print(f"{len(skins)} skin textures, {len(guids)} clothing items (stumps + wound caps)")


if __name__ == "__main__":
    main()
