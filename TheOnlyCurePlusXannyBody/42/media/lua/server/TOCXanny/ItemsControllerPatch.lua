-- The Only Cure+ x Xanny Body: stump textures for players and zombies follow the body skin.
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
