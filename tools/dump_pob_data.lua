-- Dump selected PoB2 data tables (plain Lua data files) to JSON for POE2 Coach.
-- usage: luajit dump_pob_data.lua <pob_src_dir> <out.json>
local src, out = arg[1], arg[2]
package.path = src .. "/../runtime/lua/?.lua;" .. package.path
local json = require("dkjson")
local function load(name) return dofile(src .. "/Data/" .. name) end

local mods = {}
for _, tbl in ipairs({ "ModItem", "ModItemExclusive", "ModCorrupted", "ModRunes", "ModJewel", "ModCharm", "ModFlask" }) do
	local ok, data = pcall(load, tbl .. ".lua")
	if ok then
		for id, m in pairs(data) do
			local lines = {}
			for i, l in ipairs(m) do lines[i] = l end
			local weights = {}
			for i, k in ipairs(m.weightKey or {}) do weights[#weights + 1] = { k, (m.weightVal or {})[i] or 0 } end
			local hashes = {}
			for h, _ in pairs(m.tradeHashes or {}) do hashes[#hashes + 1] = tostring(h) end
			table.sort(hashes)
			mods[#mods + 1] = { id = id, table = tbl, type = m.type, affix = m.affix, lines = lines, level = m.level,
				group = m.group, weights = weights, tags = m.modTags or {}, hashes = hashes }
		end
	end
end
table.sort(mods, function(a, b) return a.id < b.id end)

local bases = {}
local itemBases = {}
for file in io.popen('ls "' .. src .. '/Data/Bases"'):lines() do
	local f = dofile(src .. "/Data/Bases/" .. file)
	if type(f) == "function" then f(itemBases) end
end
for id, b in pairs(itemBases) do
	local tags = {}
	for t, v in pairs(b.tags or {}) do if v then tags[#tags + 1] = t end end
	table.sort(tags)
	bases[#bases + 1] = { id = id, name = b.name, type = b.type, subType = b.subType, tags = tags,
		implicit = b.implicit, level = (b.req or {}).level or 1 }
end
table.sort(bases, function(a, b) return a.id < b.id end)

local essences = {}
for id, e in pairs(load("Essence.lua")) do
	local m = {}
	for slot, mod in pairs(e.mods or {}) do m[#m + 1] = { slot, mod } end
	table.sort(m, function(a, b) return a[1] < b[1] end)
	essences[#essences + 1] = { id = id, name = e.name, type = e.type, level = e.tierLevel, mods = m }
end
table.sort(essences, function(a, b) return a.id < b.id end)

local gems = {}
for id, g in pairs(load("Gems.lua")) do
	local tags = {}
	for t, v in pairs(g.tags or {}) do if v then tags[#tags + 1] = t end end
	table.sort(tags)
	gems[#gems + 1] = { id = id, name = g.name, gameId = g.gameId, variantId = g.variantId, grantedEffectId = g.grantedEffectId, tags = tags,
		support = (g.tags or {}).support and true or false, type = g.gemType, str = g.reqStr, dex = g.reqDex,
		int = g.reqInt, tier = g.Tier, maxLevel = g.naturalMaxLevel }
end
table.sort(gems, function(a, b) return a.id < b.id end)

local f = assert(io.open(out, "w"))
f:write(json.encode({ mods = mods, bases = bases, essences = essences, gems = gems }))
f:close()
print(#mods, #bases, #essences, #gems)
