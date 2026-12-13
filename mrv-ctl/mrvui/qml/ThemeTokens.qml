import QtQuick

QtObject {
    id: t
    property bool dark: true
    property string activeProfile: "office"
    property string fontFamily: "Noto Sans CJK SC"

    readonly property color accent: "#5657F5"           // KDE Layan exact signature violet-indigo
    readonly property color accentAlt: "#58B1F4"        // KDE Layan sky cyan highlight
    readonly property color modeOffice: "#10B981"       // Emerald
    readonly property color modeBalanced: "#38BDF8"     // Luminous Sky
    readonly property color modeBoost: "#F43F5E"        // OpenRevo Rose
    readonly property color modeCustom: "#7C6AF6"       // Layan Violet

    readonly property color activeModeColor: {
        if (activeProfile === "office") return modeOffice
        if (activeProfile === "balanced") return modeBalanced
        if (activeProfile === "boost") return modeBoost
        if (activeProfile === "custom") return modeCustom
        return accent
    }

    // Surfaces (Layan translucent glass dark vs porcelain light)
    readonly property color windowBg: dark ? "#EC1A1D26" : "#F5F5F7FB"
    readonly property color windowBorder: dark ? "#28FFFFFF" : "#1C0F172A"
    readonly property color surfaceCard: dark ? "#14FFFFFF" : "#D9FFFFFF"
    readonly property color surfaceCardHover: dark ? "#1FFFFFFF" : "#F5FFFFFF"
    readonly property color surfaceSubtle: dark ? "#0CFFFFFF" : "#0B0F172A"
    readonly property color specularTop: dark ? "#1CFFFFFF" : "#99FFFFFF"

    // Borders
    readonly property color borderSubtle: dark ? "#18FFFFFF" : "#140F172A"
    readonly property color borderHover: dark ? "#2EFFFFFF" : "#260F172A"

    // Segmented controls & switches
    readonly property color segBg: dark ? "#240B0D14" : "#120F172A"
    readonly property color segActiveBg: dark ? "#26FFFFFF" : "#FFFFFFFF"
    readonly property color segActiveBorder: dark ? "#28FFFFFF" : "#180F172A"
    readonly property color switchTrackOff: dark ? "#28FFFFFF" : "#280F172A"
    readonly property color sliderTrack: dark ? "#22FFFFFF" : "#1E0F172A"
    readonly property color barBg: dark ? "#1AFFFFFF" : "#140F172A"

    // Buttons
    readonly property color ghostBg: dark ? "#14FFFFFF" : "#0D0F172A"
    readonly property color ghostHover: dark ? "#22FFFFFF" : "#180F172A"
    readonly property color dangerBg: dark ? "#38F43F5E" : "#1EF43F5E"
    readonly property color dangerBorder: dark ? "#70F43F5E" : "#55F43F5E"
    readonly property color dangerText: dark ? "#FDA4AF" : "#BE123C"

    // Badges
    readonly property color badgeBg: dark ? "#16FFFFFF" : "#0F0F172A"
    readonly property color badgeOkBg: dark ? "#2410B981" : "#1E10B981"
    readonly property color badgeOkText: dark ? "#34D399" : "#047857"
    readonly property color badgeOkBorder: dark ? "#4510B981" : "#3A10B981"

    // Typography
    readonly property color textPrimary: dark ? "#F8FAFC" : "#181A22"
    readonly property color textSecondary: dark ? "#CBD5E1" : "#3F4554"
    readonly property color textMuted: dark ? "#94A3B8" : "#646D80"
    readonly property color textDim: dark ? "#68738A" : "#8B93A5"

    // Ambient mode glow
    readonly property color ambientGlow: {
        var c = activeModeColor
        return Qt.rgba(c.r, c.g, c.b, dark ? 0.20 : 0.14)
    }

    function modeColor(key) {
        if (key === "office") return modeOffice
        if (key === "balanced") return modeBalanced
        if (key === "boost") return modeBoost
        if (key === "custom") return modeCustom
        return accent
    }

    function alpha(c, a) {
        return Qt.rgba(c.r, c.g, c.b, a)
    }
}
