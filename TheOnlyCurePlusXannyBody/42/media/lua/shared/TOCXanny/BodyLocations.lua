-- Body locations for the wound caps. They only hold a cosmetic overlay mesh, so their position in the
-- group does not matter; what matters is that they exist (other mods may rebuild the "Human" group) and
-- that an arm prosthesis switches the arm cap to its alternative model, exactly like TOC+ does for the stump.
local CAP_LOCATIONS = { "tocxanny:CapArm_L", "tocxanny:CapArm_R", "tocxanny:CapLeg_L", "tocxanny:CapLeg_R" }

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
