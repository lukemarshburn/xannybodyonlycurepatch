-- The Only Cure+ x Xanny Body: pick the stump texture that matches the body's own skin.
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
