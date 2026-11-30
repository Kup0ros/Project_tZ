require "PZAPI/ui/organisms/PrintMedia"

local printWindow = PZAPI.UI.PrintMedia
local originalInstantiate = printWindow.instantiate
local thaiCharacters = "[" .. string.char(3585) .. "-" .. string.char(3675) .. "]"

local function useThaiFont(node, text)
    if not text or not string.find(text, thaiCharacters) then return end

    local manager = getTextManager()
    local font = UIFont.Large
    local ratio = manager:getFontHeight(node.font or UIFont.SdfRegular) / manager:getFontHeight(font)
    node:setFont(font)
    node:setScaleX(node.scaleX * ratio)
    node:setScaleY(node.scaleY * ratio)
    if node.autoWidth and node.autoWidth > 0 then
        node.autoWidth = node.autoWidth / ratio
        if node.javaObj then node.javaObj:setAutoWidth(node.autoWidth) end
    end
end

function printWindow:instantiate()
    if Translator.getLanguage():name() == "TH" then
        local barTitle = self.children.bar.children.name
        local body = self.children.body.children
        local reader = body.textNode.children.container.children
        useThaiFont(barTitle, barTitle.text)
        useThaiFont(reader.title, self.textTitle)
        useThaiFont(reader.text, self.textData)

        local originalInit = body.printMedia.init
        body.printMedia.init = function(page)
            originalInit(page)
            for _, element in pairs(page.children) do
                if element.text then useThaiFont(element, element.text) end
            end
        end
    end
    return originalInstantiate(self)
end
