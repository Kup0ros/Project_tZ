require "DebugUIs/DebugMenu/ISDebugMenu"

local borderSpacing = 10
local buttonTextPadding = 10
local originalSetupButtons = ISDebugMenu.setupButtons

function ISDebugMenu:setupButtons()
    originalSetupButtons(self)

    local textManager = getTextManager()
    local titleWidth = textManager:MeasureStringX(UIFont.Medium, getText("IGUI_DebugMenu_Title"))
    local mainWidth = textManager:MeasureStringX(UIFont.Small, getText("IGUI_DebugMenu_Main"))
    local devWidth = textManager:MeasureStringX(UIFont.Small, getText("IGUI_DebugMenu_Dev"))

    local tabsWidth = 2 * (math.max(mainWidth, devWidth) + buttonTextPadding) + borderSpacing
    local contentWidth = math.max(titleWidth, tabsWidth)
    local panelWidth = contentWidth + 2 * (borderSpacing + 1)

    -- Set the minimum width before the game lays out the title, tabs and buttons.
    self:setWidth(math.max(self.width, math.ceil(panelWidth)))
end
