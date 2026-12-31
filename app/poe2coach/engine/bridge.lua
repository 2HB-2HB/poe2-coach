-- POE2 Coach <-> Path of Building 2 (official source) read-only bridge.
--
-- Runs inside PoB2's own "src" folder with PoB2's own LuaJIT (lua51.dll on Windows).
-- Input arrives on stdin as length-framed data and is never executed as code.
-- Output is a single line: "POE2_COACH_RESULT_V2 <json>".
--
-- Operations
--   eval   : load N build XMLs one after another and report the main skill and key stats
--            for each (used for gem swaps, passive changes, level checks...).
--   item   : put one item into one slot of one build and report before/after stats.
--
-- Framing:  <op>\n  then for eval: <count>\n (<size>\n<bytes>)*count
--                        for item: <slot>\n<xmlsize>\n<itemsize>\n<xml><item>

local MARKER = "POE2_COACH_RESULT_V2 "
local json

local function emit(tbl)
	if json then
		io.stdout:write(MARKER .. json.encode(tbl) .. "\n")
	else
		io.stdout:write(MARKER .. '{"error":"STARTUP"}\n')
	end
	io.stdout:flush()
end

local function readBlob()
	local size = tonumber(io.read("*l"))
	if not size or size <= 0 or size > 8388608 then return nil end
	local data = io.read(size)
	if not data or #data ~= size then return nil end
	return data
end

-- Read the whole request before PoB starts (its error screen may wait on stdin).
local op = io.read("*l")
local request = {}
if op == "eval" then
	local count = tonumber(io.read("*l"))
	if count and count >= 1 and count <= 64 then
		for i = 1, count do
			request[i] = readBlob()
		end
	end
elseif op == "item" then
	request.slot = io.read("*l")
	local xmlSize = tonumber(io.read("*l"))
	local itemSize = tonumber(io.read("*l"))
	if xmlSize and itemSize and xmlSize > 0 and xmlSize <= 8388608 and itemSize > 0 and itemSize <= 60000 then
		request.xml = io.read(xmlSize)
		request.item = io.read(itemSize)
	end
end

local originalRead = io.read
arg = {}
local startupOK, startupErr = pcall(function()
	json = require("dkjson")
	io.read = function() return nil end
	dofile("HeadlessWrapper.lua")
end)
io.read = originalRead
if not startupOK or not loadBuildFromXML or not build then
	emit({ error = "STARTUP", detail = startupErr and tostring(startupErr):sub(1, 300) or nil })
	return
end

local function finite(n)
	return type(n) == "number" and n == n and n ~= math.huge and n ~= -math.huge
end

-- Stats we report. Anything missing or not a finite number is simply left out.
local STAT_KEYS = {
	"CombinedDPS", "TotalDPS", "TotalDot", "FullDPS", "AverageHit", "Speed", "CritChance", "HitChance",
	"TotalEHP", "Life", "LifeUnreserved", "EnergyShield", "Mana", "ManaUnreserved", "Spirit", "SpiritUnreserved",
	"Armour", "Evasion", "Ward", "BlockChance", "SpellBlockChance", "EffectiveMovementSpeedMod",
	"FireResist", "ColdResist", "LightningResist", "ChaosResist",
	"FireResistOverCap", "ColdResistOverCap", "LightningResistOverCap", "ChaosResistOverCap",
	"FireResistTotal", "ColdResistTotal", "LightningResistTotal",
	"MissingFireResist", "MissingColdResist", "MissingLightningResist",
	"PhysicalMaximumHitTaken", "FireMaximumHitTaken", "ColdMaximumHitTaken", "LightningMaximumHitTaken",
	"ChaosMaximumHitTaken", "LifeRegenRecovery", "ManaRegenRecovery", "ManaCost", "ManaPerSecondCost",
	"Str", "Dex", "Int", "ReqStr", "ReqDex", "ReqInt",
}

local function pickStats(output)
	local out = {}
	if type(output) ~= "table" then return out end
	for _, key in ipairs(STAT_KEYS) do
		if finite(output[key]) then out[key] = output[key] end
	end
	return out
end

local function mainSkill(env)
	local skill = env and env.player and env.player.mainSkill
	local effect = skill and skill.activeEffect and skill.activeEffect.grantedEffect
	if not effect then return nil, nil end
	return effect.id or effect.name, effect.name
end

local function loadXml(xml, title)
	loadBuildFromXML(xml, title)
	if __mainObject__.promptMsg then return nil, "BUILD" end
	if not build or not build.calcsTab or not build.calcsTab.mainEnv or not build.spec then return nil, "BUILD" end
	return build
end

-- ---------------------------------------------------------------- eval
local evalModTables = { "explicitModLines", "implicitModLines", "enchantModLines", "runeModLines", "buffModLines" }

-- {slot = count} of equipped item lines this PoB2 could not turn into a mod (left out of every number; a
-- translated line is not the same as an applied one, review ad6c151). Counts only, never the text.
local function ignoredLines(env)
	local out, any = {}, false
	for slot, item in pairs(env.player and env.player.itemList or {}) do
		local n = 0
		for _, kind in ipairs(evalModTables) do
			for _, v in ipairs(item[kind] or {}) do
				if not v.disabled and v.extra and v.extra ~= "" and item:CheckModLineVariant(v) then n = n + 1 end
			end
		end
		if n > 0 then out[slot] = n; any = true end
	end
	return any and out or nil
end

local function doEval()
	if #request == 0 then return { error = "BUILD" } end
	local results = {}
	for i, xml in ipairs(request) do
		local ok, res = pcall(function()
			local b, err = loadXml(xml, "POE2 Coach eval " .. i)
			if not b then return { error = err } end
			local env = b.calcsTab.mainEnv
			local skillId, skillName = mainSkill(env)
			return {
				skill = skillName, skill_id = skillId, weapon_set = env.weaponSet,
				tree_version = b.spec.treeVersion,
				level = b.characterLevel,
				stats = pickStats(b.calcsTab.mainOutput),
				ignored = ignoredLines(env),
			}
		end)
		results[i] = ok and res or { error = "BUILD", detail = tostring(res):sub(1, 300) }
	end
	return { results = results, engine_version = __mainObject__.versionNumber }
end

-- ---------------------------------------------------------------- item
local modTables = { "explicitModLines", "implicitModLines", "enchantModLines", "runeModLines", "buffModLines" }

local function unsupported(item)
	if not item or not item.base then return true end
	for _, kind in ipairs(modTables) do
		for _, v in ipairs(item[kind] or {}) do
			if not v.disabled and v.extra and v.extra ~= "" and item:CheckModLineVariant(v) then
				return true, v.line
			end
		end
	end
	return false
end

-- every line of an item PoB2 parsed but could not use (unsupported() stops at the first; review 0559fc0)
local function unsupportedLines(item)
	local out = {}
	if not item or not item.base then return out end
	for _, kind in ipairs(modTables) do
		for _, v in ipairs(item[kind] or {}) do
			if not v.disabled and v.extra and v.extra ~= "" and item:CheckModLineVariant(v) then out[#out + 1] = v.line end
		end
	end
	return out
end

local function compact(line)
	return (line:gsub("%b{}", ""):gsub(" ?%((implicit)%)$", ""):gsub(" ?%((enchant)%)$", "")
		:gsub(" ?%((rune)%)$", ""):gsub(" ?%((fractured)%)$", ""):gsub(" ?%((crafted)%)$", "")
		:gsub(" ?%((desecrated)%)$", ""):gsub("%s+", " "):match("^%s*(.-)%s*$"))
end

-- PoB's clipboard parser can silently skip a line it does not understand.
-- Every non-metadata line of the copy must show up in the parsed item.
local function itemComplete(item)
	local known = {}
	for _, group in ipairs(modTables) do
		for _, mod in ipairs(item[group] or {}) do
			for line in (mod.line or ""):gmatch("[^\n]+") do known[compact(line)] = true end
		end
	end
	local properties = {
		["Physical Damage"] = true, ["Elemental Damage"] = true, ["Chaos Damage"] = true,
		["Fire Damage"] = true, ["Cold Damage"] = true, ["Lightning Damage"] = true,
		["Critical Hit Chance"] = true, ["Critical Strike Chance"] = true, ["Attacks per Second"] = true,
		["Weapon Range"] = true, ["Reload Time"] = true, ["Armour"] = true, ["Evasion Rating"] = true,
		["Energy Shield"] = true, ["Runic Ward"] = true, ["Spirit"] = true,
		["Block Chance"] = true, ["Quality"] = true, ["Sockets"] = true, ["Item Level"] = true,
		["LevelReq"] = true, ["ItemLevel"] = true, ["Implicits"] = true, ["Crafted"] = true,
		["Prefix"] = true, ["Suffix"] = true, ["Catalyst"] = true, ["CatalystQuality"] = true,
		["Level"] = true, ["Str"] = true, ["Dex"] = true, ["Int"] = true, ["Charm Slots"] = true,
		["Limited to"] = true, ["Radius"] = true,
	}
	local headerRemaining
	for _, line in ipairs(item.rawLines or {}) do
		local rawLine = line:match("^%s*(.-)%s*$")
		if rawLine:match("^Rarity: ") then
			headerRemaining = (item.rarity == "RARE" or item.rarity == "UNIQUE") and 2 or 1
		elseif rawLine == "--------" or rawLine == "" or rawLine:match("^Item Class: ") then
			-- separators and the class header
		elseif headerRemaining and headerRemaining > 0 then
			headerRemaining = headerRemaining - 1
		elseif rawLine == "Requirements:" or rawLine == "Corrupted" or rawLine == "Twice Corrupted"
			or rawLine == "Mirrored" or rawLine == "Sanctified" or rawLine == "Unmodifiable"
			or rawLine:match("^%{ .+%}$") or rawLine:match("^%(.+%)$")
			or rawLine:match("^Requires [%d]") or rawLine:match("^Requires Level [%d]") then
			-- display metadata
		elseif not properties[rawLine:match("^([%w ]+):")] and not known[compact(rawLine)] then
			return false, rawLine
		end
	end
	return headerRemaining ~= nil and headerRemaining == 0
end

-- PoB2 understands one "Requires Level 20, 30 Dex" line, not separate "Dex: 30" lines.
local function nativeRequirements(raw)
	local result, section, lines, at = {}, false, {}, nil
	local labels = { Level = true, Str = true, Dex = true, Int = true }
	for line in (raw .. "\n"):gmatch("([^\n]*)\n") do
		local rawLine = line:match("^%s*(.-)%s*$")
		if rawLine == "Requirements:" then
			section = true
			lines[#lines + 1] = line
			at = #lines
		elseif rawLine == "--------" then
			section = false
			lines[#lines + 1] = line
		elseif section then
			local label, amount = rawLine:match("^(%a+):%s*(%d+)")
			if labels[label] and amount then
				result[label] = math.max(result[label] or 0, tonumber(amount))
			else
				lines[#lines + 1] = line
			end
		else
			local lvl = rawLine:match("^Requires:? Level (%d+)")
			if lvl then
				result.Level = math.max(result.Level or 0, tonumber(lvl))
				for number, attribute in rawLine:gmatch("(%d+) ?%(?%a*%)? (%a%a%a)") do
					if labels[attribute] then result[attribute] = math.max(result[attribute] or 0, tonumber(number)) end
				end
			end
			lines[#lines + 1] = line
		end
	end
	if at and result.Level then
		local out = "Requires Level " .. result.Level
		for _, a in ipairs({ "Str", "Dex", "Int" }) do
			if result[a] then out = out .. ", " .. result[a] .. " " .. a end
		end
		lines[at] = out
	end
	return table.concat(lines, "\n"), result
end

local function doItem()
	if not (request.slot and request.xml and request.item) then return { error = "BUILD" } end
	local b, err = loadXml(request.xml, "POE2 Coach item")
	if not b then return { error = err } end
	local oldTree = b.spec.treeVersion ~= "1_0" and tostring(b.spec.treeVersion) or nil
	local mainEnv = b.calcsTab.mainEnv
	local origId, skillName = mainSkill(mainEnv)
	if not origId then return { error = "SKILL" } end

	local raw, reported = nativeRequirements(request.item)
	local item = new("Item"):Item(raw)
	if not item or not item.base or item.name == "?" then return { error = "ITEM" } end
	local bad, line = unsupported(item)
	if bad then return { error = "MOD", detail = line } end
	local complete, missing = itemComplete(item)
	if not complete then return { error = "MOD", detail = missing } end

	local slot = request.slot
	if slot == "Weapon 1" or slot == "Weapon 2" then
		slot = weaponSetSlotName(slot, mainEnv.weaponSet)
	end
	local itemsTab = b.itemsTab
	local control = itemsTab.slots[slot]
	if not control or control.inactive or (control.weaponSet and control.weaponSet ~= mainEnv.weaponSet)
		or not itemsTab:IsItemValidForSlot(item, slot) then
		return { error = "SLOT", detail = slot }
	end
	local baselineWarnings, slotWarnings = {}, {}
	for slotName, equipped in pairs(mainEnv.player.itemList or {}) do
		for _, ignored in ipairs(unsupportedLines(equipped)) do
			-- the item being replaced: its own side of the compare is off (review 9bed4c8); other slots: in both
			-- sides, but a fixed cast time etc. can still flip the result (review 0559fc0) -> reference verdict
			if slotName == slot then slotWarnings[#slotWarnings + 1] = ignored
			else baselineWarnings[#baselineWarnings + 1] = ignored end
		end
	end

	local calcFunc, baseline = b.calcsTab:GetMiscCalculator()
	local override = { repSlotName = slot, repItem = item, mainSocketGroup = b.mainSocketGroup, weaponSet = mainEnv.weaponSet }
	local checkEnv = b.calcsTab.calcs.initEnv(b, "CALCULATOR", override)
	if not checkEnv or not checkEnv.player then return { error = "SKILL_CHANGED" } end
	b.calcsTab.calcs.perform(checkEnv, true)
	local newId = mainSkill(checkEnv)
	if newId ~= origId or checkEnv.weaponSet ~= mainEnv.weaponSet then return { error = "SKILL_CHANGED" } end
	local after = calcFunc(override, false)
	if not baseline or not after then return { error = "ZERO" } end

	-- Requirements: the candidate's own attributes cannot make it wearable.
	local requirement
	local req = item.requirements or {}
	local level = math.max(req.level or 0, reported.Level or 0)
	if level > (b.characterLevel or 0) then
		requirement = { requirement = "Level", required = level, available = b.characterLevel or 0 }
	end
	for _, keys in ipairs({ { "str", "Str" }, { "dex", "Dex" }, { "int", "Int" } }) do
		local amount = math.max(req[keys[1] .. "Mod"] or req[keys[1]] or 0, reported[keys[2]] or 0)
		local available = math.min(baseline[keys[2]] or 0, after[keys[2]] or 0)
		if not requirement and amount > available then
			requirement = { requirement = keys[2], required = amount, available = available }
		end
	end

	local current = itemsTab.items[control.selItemId]
	return {
		skill = skillName, skill_id = origId, slot = slot, weapon_set = mainEnv.weaponSet,
		engine_version = __mainObject__.versionNumber,
		before = pickStats(baseline), after = pickStats(after),
		current_item = current and current.raw or nil,
		requirement = requirement,
		baseline_warnings = baselineWarnings,
		slot_warnings = slotWarnings,
		old_tree = oldTree,
	}
end

local ok, response
if op == "eval" then
	ok, response = pcall(doEval)
elseif op == "item" then
	ok, response = pcall(doItem)
else
	ok, response = true, { error = "OP" }
end
if ok then
	emit(response)
else
	emit({ error = "BUILD", detail = tostring(response):sub(1, 300) })
end
