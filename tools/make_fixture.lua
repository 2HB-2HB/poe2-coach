-- Test-only: turn the tiny synthetic build into a level 62 Ranger with gear and passives.
-- usage (inside a PoB2 src folder): luajit make_fixture.lua in.xml out.xml
local inPath, outPath = arg[1], arg[2]
local f = io.open(inPath, "rb"); local xml = f:read("*a"); f:close()
arg = {}
dofile("HeadlessWrapper.lua")
loadBuildFromXML(xml, "fixture")
build.characterLevel = 62
build.characterLevelAutoMode = false
local items = {
[[Rarity: Rare
Storm Fletch
Recurve Bow
--------
Item Level: 65
--------
Adds 12 to 22 Physical Damage
62% increased Physical Damage
Adds 4 to 61 Lightning Damage
14% increased Attack Speed
+2 to Level of all Projectile Skills
+28 to Dexterity]],
[[Rarity: Rare
Grim Quiver
Broadhead Quiver
--------
Item Level: 60
--------
Adds 1 to 3 Physical Damage to Attacks (implicit)
--------
Adds 3 to 6 Physical Damage to Attacks
+1 to Level of all Projectile Skills
22% increased Projectile Speed
+20 to Dexterity]],
[[Rarity: Rare
Dusk Stride
Rawhide Boots
--------
Item Level: 60
--------
20% increased Movement Speed
+60 to maximum Life
+25% to Fire Resistance
+18% to Cold Resistance]],
[[Rarity: Rare
Hollow Shell
Quilted Vest
--------
Item Level: 60
--------
+80 to maximum Life
+120 to Evasion Rating
+30% to Lightning Resistance
+12% to Cold Resistance]],
[[Rarity: Rare
Iron Crown
Shabby Hood
--------
Item Level: 60
--------
+50 to maximum Life
+60 to Evasion Rating
+20% to Fire Resistance]],
[[Rarity: Rare
Grip Clasp
Suede Bracers
--------
Item Level: 60
--------
+40 to maximum Life
+30 to Accuracy Rating
+22% to Lightning Resistance]],
[[Rarity: Rare
Blood Loop
Iron Ring
--------
Item Level: 60
--------
Adds 1 to 4 Physical Damage to Attacks (implicit)
--------
+35 to maximum Life
+24% to Cold Resistance
+30 to Accuracy Rating]],
[[Rarity: Rare
Sky Coil
Iron Ring
--------
Item Level: 60
--------
Adds 1 to 4 Physical Damage to Attacks (implicit)
--------
+20% to Fire Resistance
+20% to Lightning Resistance
+12 to Dexterity]],
[[Rarity: Rare
Rune Charm
Crimson Amulet
--------
Item Level: 60
--------
+12 to Strength (implicit)
--------
+45 to maximum Life
+18% to Cold Resistance]],
[[Rarity: Rare
Tight Cord
Long Belt
--------
Item Level: 60
--------
+40 to maximum Life
+20% to Fire Resistance]],
}
for _, raw in ipairs(items) do
	local item = new("Item"):Item(raw)
	assert(item.base, "base not found: " .. raw:sub(1, 60))
	build.itemsTab:AddItem(item, true)
	local slotFor = { Bow = "Weapon 1", Quiver = "Weapon 2", Boots = "Boots", ["Body Armour"] = "Body Armour",
		Helmet = "Helmet", Gloves = "Gloves", Amulet = "Amulet", Belt = "Belt" }
	local slot = slotFor[item.base.type]
	if item.base.type == "Ring" then
		slot = build.itemsTab.slots["Ring 1"].selItemId ~= 0 and ringUsed and "Ring 2" or "Ring 1"
		ringUsed = true
	end
	build.itemsTab.slots[slot]:SetSelItemId(item.id)
end
build.itemsTab:PopulateSlots()
-- allocate paths to a few nodes near the Ranger start
local spec = build.spec
local wanted = { "projectiles23", "elemental32", "movement_speed9" }
for _, id in ipairs(wanted) do
	for _, node in pairs(spec.nodes) do
		if node.dn and node.id and spec.tree.nodes[node.id] and spec.tree.nodes[node.id].skillId == id then end
	end
end
local count = 0
local targets = {}
for nodeId, node in pairs(spec.nodes) do
	if node.isNotable and node.path and #node.path > 0 and #node.path <= 7 and not node.ascendancyName then
		targets[#targets + 1] = node
	end
end
table.sort(targets, function(a, b) return #a.path < #b.path or (#a.path == #b.path and a.id < b.id) end)
for i = 1, math.min(3, #targets) do
	if targets[i].path and not targets[i].alloc then spec:AllocNode(targets[i]); count = count + 1 end
	spec:BuildAllDependsAndPaths()
end
build.buildFlag = true
runCallback("OnFrame")
local out = build:SaveDB("fixture")
local o = io.open(outPath, "wb"); o:write(out); o:close()
local n = 0; for _ in pairs(spec.allocNodes) do n = n + 1 end
print("allocated nodes", n, "notables", count, "DPS", build.calcsTab.mainOutput.CombinedDPS, "Life", build.calcsTab.mainOutput.Life)
