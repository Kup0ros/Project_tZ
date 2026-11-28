require "Entity/ISUI/Controls/ISWidgetTitleHeader"
require "Entity/ISUI/CraftRecipe/ISWidgetRecipeListPanel"

local originalTitleHeaderCreateChildren = ISWidgetTitleHeader.createChildren

function ISWidgetTitleHeader:createChildren()
    originalTitleHeaderCreateChildren(self)
    if self.tooltipLabel and self.recipe and self.recipe:getTooltip() then
        self.tooltipLabel.origTooltipText = getText(self.recipe:getTooltip())
    end
end

local originalTitleHeaderCalculateLayout = ISWidgetTitleHeader.calculateLayout

function ISWidgetTitleHeader:calculateLayout(_preferredWidth, _preferredHeight)
    if self.tooltipLabel and self.tooltipLabel.origTooltipText and _preferredWidth and _preferredWidth > 0 then
        local spacing = 15
        local width = math.max(self.minimumWidth or 0, _preferredWidth)
        local tooltipWidth = width
            - ((self.paddingLeft or 0) + (self.marginLeft or 0) + (self.paddingRight or 0) + (self.marginRight or 0))
            - spacing
        if self.favouritesIcon then
            tooltipWidth = tooltipWidth - (self.favouritesIcon:getWidth() / 3)
        end
        if self.icon then
            tooltipWidth = tooltipWidth - (spacing + self.icon:getWidth() + spacing)
        end
        if tooltipWidth > 20 then
            local cleanText = self.tooltipLabel.origTooltipText:gsub("\n", " ")
            local wrappedText = getTextManager():WrapText(self.tooltipLabel.font, cleanText, tooltipWidth)
            self.tooltipLabel:setName(wrappedText)
            self.tooltipLabel:setHeightToName(0)
        end
    end

    return originalTitleHeaderCalculateLayout(self, _preferredWidth, _preferredHeight)
end

local originalRecipeListCreateChildren = ISWidgetRecipeListPanel.createChildren

function ISWidgetRecipeListPanel:createChildren()
    originalRecipeListCreateChildren(self)
    if self.recipeListPanel and self.wrapTooltipText ~= nil then
        self.recipeListPanel.wrapTooltipText = self.wrapTooltipText
    end
end

local originalRecipeListCalculateLayout = ISWidgetRecipeListPanel.calculateLayout

function ISWidgetRecipeListPanel:calculateLayout(_preferredWidth, _preferredHeight)
    if self.recipeListPanel and self.wrapTooltipText ~= nil then
        self.recipeListPanel.wrapTooltipText = self.wrapTooltipText
    end
    return originalRecipeListCalculateLayout(self, _preferredWidth, _preferredHeight)
end

require "OptionScreens/NewGameScreen"

local function patchModePanel(modePanelClass)
    if not modePanelClass or modePanelClass._ptzDescFitFixed then
        return
    end
    modePanelClass._ptzDescFitFixed = true

    local originalUpdateView = modePanelClass.updateView

    function modePanelClass:updateView()
        if self.richText then
            self.richText.autosetheight = true
        end

        originalUpdateView(self)

        if not self.richText or not self.richText.textRaw or self.richText.textRaw == "" then
            return
        end

        local maxHeight = self.height - self.richText:getY() - 5
        if maxHeight <= 0 or self.richText:getHeight() <= maxHeight then
            return
        end

        local fallbackSizes
        if self.parent and self.parent.smallResolution then
            fallbackSizes = {}
        elseif self.parent and self.parent.mediumResolution then
            fallbackSizes = { "small" }
        else
            fallbackSizes = { "medium", "small" }
        end

        for _, size in ipairs(fallbackSizes) do
            self.richText.text = string.format(" <CENTRE> <SIZE:%s> %s", size, self.richText.textRaw)
            self.richText:paginate()
            if self.richText:getHeight() <= maxHeight then
                return
            end
        end

        self.richText.autosetheight = false
        self.richText:setHeight(maxHeight)
    end
end

local originalNewGameScreenCreate = NewGameScreen.create

function NewGameScreen:create()
    originalNewGameScreenCreate(self)
    if self.panels and self.panels[1] then
        local modePanelClass = getmetatable(self.panels[1])
        patchModePanel(modePanelClass)
        for _, panel in ipairs(self.panels) do
            if panel.data then
                panel:updateView()
            end
        end
    end
end
