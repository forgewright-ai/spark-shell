VERSION = "1.0.0"
local micro = import("micro")
local config = import("micro/config")
local time = import("time")
local seconds = SAVE_SECONDS
local generation = 0

-- In micro a plain .txt buffer has no syntax. A typed .txt (e.g. cmake) keeps its own settings.
local function plain(b)
    return b:FileType() == "unknown" and b.Path:lower():match("%.txt$")
end

function onBufferOpen(b)
    if plain(b) and not b.Type.Scratch then
        local restore = b.StartCursor.X == 0 and b.StartCursor.Y == 0
            and not b.Settings["savecursor"] and not b.Settings["saveundo"]
-- TEXT_DEFAULTS
        if restore and (b.Settings["savecursor"] or b.Settings["saveundo"]) then
            if b:Unserialize() == nil and b.Settings["savecursor"] then
                b:GetActiveCursor():GotoLoc(b.StartCursor)
                b:GetActiveCursor():Relocate()
            end
        end
    end
end

-- The built-in autosave timer is global. Visit only open prose buffers on the editor thread.
local function save(pane)
    local b = pane.Buf
    if b == nil or b.Type.Scratch or b.Type.Readonly or b.Path == "" then return end
    local kind = b:FileType()
    if kind ~= "markdown" and kind ~= "text" and kind ~= "txt" and not plain(b) then return end
    if b.Settings["autosave"] == nil and not b:ExternallyModified() and b:Modified() then b:AutoSave() end
end

local function tick(token)
    if token ~= generation then return end
    if config.GetGlobalOption("autosave") == 0 and config.GetGlobalOption("sparknotes") ~= false then
        local tabs = micro.Tabs().List
        for i = 1, #tabs do
            local panes = tabs[i].Panes
            for j = 1, #panes do pcall(save, panes[j]) end
        end
    end
    micro.After(seconds * time.Second, function() tick(token) end)
end

function deinit()
    generation = generation + 1
end

function init()
    generation = generation + 1
    local token = generation
    if seconds > 0 and micro.After ~= nil then micro.After(seconds * time.Second, function() tick(token) end) end
end
