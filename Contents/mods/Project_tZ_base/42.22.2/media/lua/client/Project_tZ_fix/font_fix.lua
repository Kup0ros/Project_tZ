require "ISUI/ISPanelJoypad"
require "OptionScreens/CreditsScreen"
require "ISUI/PlayerStats/ISPlayerStatsUI"

local creditsRoleFallback = { CH = true, CN = true, FR = true, KO = true, RO = true, RU = true, UA = true }
local creditsGroupFallback = { CH = true, CN = true, KO = true, PL = true, RO = true, RU = true, UA = true }
local statsHeadingFallback = { CH = true, CN = true, JP = true, KO = true, RU = true, UA = true }

-- The game's Lua file compiler can truncate Unicode literals. Build these strings
-- from code points so they match the translator credits read from JSON.
local japaneseAcknowledgement = string.char(26085, 26412, 12503, 12524, 12452, 12516, 12540, 12398, 30342, 12373, 12435)
local traditionalAcknowledgement = string.char(21516, 27171, 24863, 35613, 32, 20808, 21069, 24037, 22346, 25152, 26377, 28450, 21270, 27169, 32068, 30340, 28961, 31169, 22857, 29563)
local simplifiedAcknowledgement = string.char(21516, 26679, 24863, 35874, 20808, 21069, 24037, 22346, 25152, 26377, 27721, 21270, 27169, 32452, 30340, 26080, 31169, 22857, 29486)
-- Ukrainian: Усім гравцям із Японії
local ukrainianJapaneseThanks = string.char(1059, 1089, 1110, 1084, 32, 1075, 1088, 1072, 1074, 1094, 1103, 1084, 32, 1110, 1079, 32, 1071, 1087, 1086, 1085, 1110, 1111)
-- Ukrainian: Дякуємо авторам китайських перекладів у Майстерні
local ukrainianChineseThanks = string.char(1044, 1103, 1082, 1091, 1108, 1084, 1086, 32, 1072, 1074, 1090, 1086, 1088, 1072, 1084, 32, 1082, 1080, 1090, 1072, 1081, 1089, 1100, 1082, 1080, 1093, 32, 1087, 1077, 1088, 1077, 1082, 1083, 1072, 1076, 1110, 1074, 32, 1091, 32, 1052, 1072, 1081, 1089, 1090, 1077, 1088, 1085, 1110)

local originalCreditsText = CreditsScreen.doCreditsText

function CreditsScreen:doCreditsText()
    local text = originalCreditsText(self)
    local language = Translator.getLanguage():name()
    if creditsRoleFallback[language] then
        text = text:gsub("<SIZE:credits1>", "<SIZE:medium>")
    end
    if creditsGroupFallback[language] then
        text = text:gsub("<SIZE:credits2>", "<SIZE:large>")
    end
    if language ~= "JP" then
        -- This acknowledgement is shown in every locale, even without a Japanese font.
        local japanesePlayers = language == "UA" and ukrainianJapaneseThanks or "All players in Japan"
        text = text:gsub(japaneseAcknowledgement, japanesePlayers)
    end
    local traditionalThanks = traditionalAcknowledgement
    local simplifiedThanks = simplifiedAcknowledgement
    if language == "CH" or language == "CN" then
        -- The installed Chinese font covers the traditional form of this line.
        text = text:gsub(simplifiedThanks, traditionalThanks)
    else
        local chineseThanks = language == "UA"
            and ukrainianChineseThanks
            or "Thanks also to the creators of all earlier Chinese translations in the Workshop"
        text = text:gsub(traditionalThanks, chineseThanks)
        text = text:gsub(simplifiedThanks, chineseThanks)
    end
    if language == "PTBR" then
        -- U+3164 (Hangul Filler) is used as a blank role label in the base translation.
        text = text:gsub(string.char(12644), " ")
    end
    return text
end

local originalStatsDrawText = ISPlayerStatsUI.drawText

function ISPlayerStatsUI:drawText(text, x, y, r, g, b, a, font)
    if font == UIFont.Cred1
        and statsHeadingFallback[Translator.getLanguage():name()]
        and text == getText("IGUI_PlayerStats_PlayerStats") then
        font = UIFont.Medium
        x = (self.width - getTextManager():MeasureStringX(font, text)) / 2
    end
    return originalStatsDrawText(self, text, x, y, r, g, b, a, font)
end
