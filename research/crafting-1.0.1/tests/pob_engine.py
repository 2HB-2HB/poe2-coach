"""Run the real Path of Building 2 code (headless, LuaJIT through the `lupa` package) and ask it questions.

PoB2 decides here: which mods can spawn on a base, how many prefixes/suffixes fit, and whether a pasted item is read.
It knows nothing about crafting steps or odds (see step_sim.py for the steps)."""
import json
import os
from pathlib import Path

HELP = r'''
local json = require "dkjson"
local GEN = "^genesis_tree"
local function tagsOf(base, extra)
  local t = {}
  for k, v in pairs(base.tags) do if v and not k:match(GEN) then t[k] = true end end
  for _, k in ipairs(extra or {}) do t[k] = true end
  return t
end
local function weight(mod, tags)
  for i, k in ipairs(mod.weightKey or {}) do if tags[k] then return mod.weightVal[i] end end
  return 0
end
local function row(id, m)
  local l = {} for i, x in ipairs(m) do l[i] = x end
  return { id = id, type = m.type, group = m.group, level = m.level, affix = m.affix, lines = l, tags = m.modTags }
end
local function affixTable(base) return itemLib.getAffixPool(base) or {} end
function q_bases()
  local out = {}
  for id, b in pairs(data.itemBases) do
    out[#out+1] = { id = id, name = b.name, type = b.type, subType = b.subType, level = b.req.level or 1, hidden = b.hidden and true or false,
      sockets = b.socketLimit, implicit = b.implicit, tags = b.tags }
  end
  return json.encode(out)
end
function q_pool(name, extra)
  local b = data.getItemBase(name); if not b then return "null" end
  local tags = tagsOf(b, json.decode(extra or "[]"))
  local o = { normal = {}, raw = {}, desecrated = {}, blood = {}, type = b.type, subType = b.subType, level = b.req.level or 1, tags = b.tags }
  local item = new("Item"):Item("Rarity: RARE\nTest\n" .. name .. "\nItem Level: 82")
  for id, m in pairs(affixTable(b)) do if m.type == "Prefix" or m.type == "Suffix" then
    if weight(m, tags) > 0 then o.normal[#o.normal+1] = row(id, m) end
    if item:GetModSpawnWeight(m) > 0 then o.raw[#o.raw+1] = id end end end
  for id, m in pairs(data.itemMods.Desecrated) do if (m.type == "Prefix" or m.type == "Suffix") and weight(m, tags) > 0 then o.desecrated[#o.desecrated+1] = row(id, m) end end
  for id, m in pairs(data.itemMods.Bloodmarked) do if weight(m, tags) > 0 then o.blood[#o.blood+1] = row(id, m) end end
  return json.encode(o)
end
function q_mod(id)
  for _, t in ipairs({ "Item", "Jewel", "Flask", "Charm", "Desecrated", "Bloodmarked", "Exclusive" }) do
    if data.itemMods[t][id] then local r = row(id, data.itemMods[t][id]); r.table = t; return json.encode(r) end end
  return "null"
end
function q_essences() local o = {} for _, e in pairs(data.essences) do o[#o+1] = { name = e.name, mods = e.mods } end return json.encode(o) end
function q_emotions() local o = {} for _, e in pairs(data.emotions) do o[#o+1] = { name = e.name, radiusJewel = e.radiusJewel, mods = e.mods } end return json.encode(o) end
-- mods = [{id, flag, lines?}] ; builds the text the game copies with Alt held, pastes it, reports what PoB2 read
function q_paste(name, rarity, ilvl, mods)
  local list = json.decode(mods)
  local t = { "Rarity: " .. rarity, "Test Item", name, "--------", "Item Level: " .. ilvl, "--------" }
  local want = {}
  for _, x in ipairs(list) do
    local m
    for _, k in ipairs({ "Item", "Jewel", "Flask", "Charm", "Desecrated", "Bloodmarked", "Exclusive" }) do m = m or (x.id and data.itemMods[k][x.id]) end
    local side = (x.side == "prefix") and "Prefix" or "Suffix"
    t[#t+1] = "{ " .. (x.flag and (x.flag .. " ") or "") .. side .. " Modifier \"" .. ((m and m.affix) or x.affix or "") .. "\" }"
    for i, l in ipairs(m or x.lines) do
      local s = itemLib.applyRange(l, 0.5)
      for part in s:gmatch("[^\n]+") do t[#t+1] = part; want[#want+1] = part end
    end
  end
  local raw = table.concat(t, "\n")
  local ok, item = pcall(function() return new("Item"):Item(raw) end)
  if not ok then return json.encode({ error = tostring(item) }) end
  if not item.base then return json.encode({ error = "base not read" }) end
  local o = { base = item.baseName, limit = item.affixLimit, lines = {}, unread = {}, prefix = {}, suffix = {}, want = want, crafted = item.crafted and true or false }
  for _, l in ipairs(item.explicitModLines) do o.lines[#o.lines+1] = l.line; if l.extra then o.unread[#o.unread+1] = l.line end end
  for _, a in ipairs(item.prefixes) do if a.modId ~= "None" then o.prefix[#o.prefix+1] = a.modId end end
  for _, a in ipairs(item.suffixes) do if a.modId ~= "None" then o.suffix[#o.suffix+1] = a.modId end end
  o.prefixLimit = item.prefixes.limit or item.affixLimit / 2; o.suffixLimit = item.suffixes.limit or item.affixLimit / 2
  local ok2, raw2 = pcall(function() item:BuildModList(); return item:BuildRaw() end)
  o.modlist = ok2
  return json.encode(o)
end
'''


class Engine:
    def __init__(self, src):
        from lupa import luajit21
        here = os.getcwd()
        os.chdir(Path(src))
        os.environ['CI'] = 'true'
        self.lua = lua = luajit21.LuaRuntime(unpack_returned_tuples=True)
        lua.execute('''
package.path = "./?.lua;../runtime/lua/?.lua;../runtime/lua/?/init.lua;" .. package.path
arg = {}
package.preload["lua-utf8"] = function() local u = {} for k, v in pairs(string) do u[k] = v end
  u.next = function(s, i, n) return (i or 1) + (n or 1) end; u.offset = function(s, n) return n end; return u end
local function strip(fn) local f = io.open(fn, "rb"); if not f then return nil, "no file " .. tostring(fn) end
  local t = f:read("*a"); f:close(); return loadstring((t:gsub("^#[^\\n]*", "")), "@" .. fn) end
loadfile = strip
dofile = function(fn) local f, e = strip(fn); if not f then error(e) end; return f() end
print = function() end
dofile("HeadlessWrapper.lua")''')
        lua.execute(HELP)
        self.version = lua.eval('launch.versionNumber')
        self._pool = {}
        os.chdir(here)

    def _call(self, f, *a):
        return json.loads(self.lua.globals()[f](*a))

    def bases(self):
        return self._call('q_bases')

    def pool(self, base, extra=()):
        k = (base, tuple(extra))
        if k not in self._pool:
            self._pool[k] = self._call('q_pool', base, json.dumps(list(extra)))
        return self._pool[k]

    def mod(self, mid):
        return self._call('q_mod', mid)

    def essences(self):
        return self._call('q_essences')

    def emotions(self):
        return self._call('q_emotions')

    def paste(self, base, mods, rarity='RARE', ilvl=82):
        return self._call('q_paste', base, rarity, ilvl, json.dumps(mods))
