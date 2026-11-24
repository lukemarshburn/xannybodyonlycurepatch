-- Wound caps: a thin overlay worn on top of every TOC+ stump, bloody while the stump is fresh and a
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
