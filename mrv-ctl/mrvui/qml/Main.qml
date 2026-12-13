import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

Window {
    id: win
    width: 860
    height: 615
    minimumWidth: 800
    minimumHeight: 540
    visible: false
    color: "transparent"
    flags: Qt.Window | Qt.FramelessWindowHint
    title: "机械革命控制台 · MRV"

    property int currentTab: 0
    property string fanTab: "cpu"
    property bool fanStrategyManualCurve: false
    property string pendingMux: ""

    // Local editable mirrors for custom tuning & curve
    property int editPl1: 65
    property int editPl2: 85
    property int editPl4: 115
    property int editTemp: 88
    property bool editGpuDbEn: true
    property int editGpuDbW: 15
    property int editGpuCtgp: 0
    property bool customDirty: false

    property bool fanCurveDirty: false
    property bool fanLinked: true
    property int fanRampMs: 200
    property var cpuCurvePts: bridge.defaultCurve
    property var gpuCurvePts: bridge.defaultCurve

    ThemeTokens {
        id: pal
        dark: bridge.darkTheme
        activeProfile: bridge.profile
    }

    onVisibleChanged: bridge.onMainWindowVisibleChanged(visible)
    onClosing: function(close) {
        close.accepted = false
        win.hide()
    }

    Connections {
        target: bridge
        function onWakeRequested() {
            win.show()
            win.raise()
            win.requestActivate()
        }
        function onStatusUpdated() {
            if (!customDirty && !bridge.customBusy) {
                var cp = bridge.customPower
                if (cp && cp.pl1 !== undefined) {
                    editPl1 = cp.pl1
                    editPl2 = cp.pl2
                    editPl4 = cp.pl4
                    editTemp = cp.temp_limit
                    editGpuDbEn = cp.gpu_db_enabled
                    editGpuDbW = cp.gpu_db_watts > 0 ? cp.gpu_db_watts : 15
                    editGpuCtgp = cp.gpu_ctgp_offset
                }
            }
            if (!fanCurveDirty && !bridge.curveBusy) {
                var fc = bridge.fanCurve
                if (fc) {
                    fanLinked = fc.linked !== undefined ? fc.linked : true
                    if (fc.ramp_ms) fanRampMs = fc.ramp_ms
                    if (fc.cpu_curve && fc.cpu_curve.length >= 2) cpuCurvePts = fc.cpu_curve
                    if (fc.gpu_curve && fc.gpu_curve.length >= 2) gpuCurvePts = fc.gpu_curve
                    fanStrategyManualCurve = (bridge.fanStrategy === "curve")
                }
            }
        }
    }

    function applyCustomPreset(p1, p2, p4, tp, dbEn, dbW, ctgp) {
        editPl1 = p1; editPl2 = p2; editPl4 = p4; editTemp = tp
        editGpuDbEn = dbEn; editGpuDbW = dbW; editGpuCtgp = ctgp
        customDirty = true
        bridge.showToast("已填入快捷方案，点击「应用自定义参数到 EC」下发")
    }

    // Outer frameless glass container
    Rectangle {
        id: shell
        anchors.fill: parent
        anchors.margins: 6
        radius: 18
        color: pal.windowBg
        border.width: 1
        border.color: pal.windowBorder
        clip: true

        Behavior on color { ColorAnimation { duration: 240; easing.type: Easing.OutCubic } }

        // OpenRevo-style subtle top radial ambient aura following active performance mode
        Canvas {
            id: auraCanvas
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.top: parent.top
            height: 220
            property color glowColor: pal.ambientGlow
            Behavior on glowColor { ColorAnimation { duration: 380; easing.type: Easing.OutCubic } }
            onGlowColorChanged: requestPaint()
            onWidthChanged: requestPaint()
            onPaint: {
                var ctx = getContext("2d")
                ctx.reset()
                var g = ctx.createRadialGradient(width * 0.5, -20, 10, width * 0.5, -20, width * 0.62)
                g.addColorStop(0.0, glowColor)
                g.addColorStop(1.0, "rgba(0,0,0,0)")
                ctx.fillStyle = g
                ctx.fillRect(0, 0, width, height)
            }
        }

        // Top specular glass edge
        Rectangle {
            anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top
            anchors.leftMargin: 22; anchors.rightMargin: 22; height: 1
            color: pal.specularTop
        }

        ColumnLayout {
            anchors.fill: parent
            spacing: 0

            // ============================================================ TOP HEADER BAR
            Item {
                id: topBar
                Layout.fillWidth: true
                Layout.preferredHeight: 58

                MouseArea {
                    anchors.fill: parent
                    onPressed: win.startSystemMove()
                }

                RowLayout {
                    anchors.fill: parent
                    anchors.leftMargin: 18
                    anchors.rightMargin: 14
                    spacing: 12

                    // Brand emblem + model
                    RowLayout {
                        spacing: 10
                        Rectangle {
                            width: 30; height: 30; radius: 9
                            gradient: Gradient {
                                orientation: Gradient.Horizontal
                                GradientStop { position: 0.0; color: pal.accent }
                                GradientStop { position: 1.0; color: pal.accentAlt }
                            }
                            Text {
                                anchors.centerIn: parent
                                text: "M"
                                color: "#FFFFFF"
                                font.pixelSize: 15
                                font.weight: Font.Black
                                font.family: pal.fontFamily
                            }
                        }
                        ColumnLayout {
                            spacing: 0
                            Text {
                                text: "MECHREVO"
                                color: pal.textPrimary
                                font.pixelSize: 13
                                font.weight: Font.Bold
                                font.letterSpacing: 0.6
                                font.family: pal.fontFamily
                            }
                            Text {
                                text: bridge.modelShort
                                color: pal.textMuted
                                font.pixelSize: 11
                                font.family: pal.fontFamily
                            }
                        }
                    }

                    Item { Layout.fillWidth: true }

                    // Center floating frosted navigation pill
                    SegmentedPill {
                        id: navPill
                        theme: pal
                        Layout.preferredWidth: 320
                        Layout.preferredHeight: 34
                        items: [
                            {key: "0", label: "概览"},
                            {key: "1", label: "性能"},
                            {key: "2", label: "电池"},
                            {key: "3", label: "外设"}
                        ]
                        currentKey: String(win.currentTab)
                        onPicked: function(k) { win.currentTab = parseInt(k) }
                    }

                    Item { Layout.fillWidth: true }

                    // Right utility buttons (Theme toggle, Capsule, Min, Close)
                    RowLayout {
                        spacing: 4

                        // Dark / Light instant switcher
                        Rectangle {
                            width: 30; height: 30; radius: 8
                            color: maTheme.containsMouse ? pal.ghostHover : "transparent"
                            VecIcon {
                                anchors.centerIn: parent
                                name: pal.dark ? "sun" : "moon"
                                color: maTheme.containsMouse ? pal.textPrimary : pal.textMuted
                            }
                            MouseArea {
                                id: maTheme; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                                onClicked: bridge.toggleDarkTheme()
                            }
                            ToolTip.visible: maTheme.containsMouse
                            ToolTip.text: pal.dark ? "切换浅色瓷白主题" : "切换深色玻璃主题"
                        }

                        // Mini Capsule toggle
                        Rectangle {
                            width: 30; height: 30; radius: 8
                            color: maCap.containsMouse ? pal.ghostHover : "transparent"
                            VecIcon {
                                anchors.centerIn: parent
                                name: "capsule"
                                color: maCap.containsMouse ? pal.textPrimary : pal.textMuted
                            }
                            MouseArea {
                                id: maCap; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                                onClicked: bridge.toggleCapsule()
                            }
                            ToolTip.visible: maCap.containsMouse
                            ToolTip.text: "显示/隐藏迷你悬浮窗"
                        }

                        // Minimize
                        Rectangle {
                            width: 30; height: 30; radius: 8
                            color: maMin.containsMouse ? pal.ghostHover : "transparent"
                            VecIcon {
                                anchors.centerIn: parent
                                name: "min"
                                color: maMin.containsMouse ? pal.textPrimary : pal.textMuted
                            }
                            MouseArea {
                                id: maMin; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                                onClicked: win.showMinimized()
                            }
                        }

                        // Hide to tray
                        Rectangle {
                            width: 30; height: 30; radius: 8
                            color: maCls.containsMouse ? "#D93848" : "transparent"
                            VecIcon {
                                anchors.centerIn: parent
                                name: "close"
                                color: maCls.containsMouse ? "#FFFFFF" : pal.textMuted
                            }
                            MouseArea {
                                id: maCls; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                                onClicked: win.hide()
                            }
                        }
                    }
                }
            }

            // Hairline separator
            Rectangle { Layout.fillWidth: true; height: 1; color: pal.borderSubtle }

            // ============================================================ MAIN CONTENT STACK
            StackLayout {
                Layout.fillWidth: true
                Layout.fillHeight: true
                currentIndex: win.currentTab

                // -------------------------------------------------------- TAB 0: OVERVIEW BENTO
                ScrollView {
                    clip: true
                    contentWidth: availableWidth
                    contentHeight: ovCol.implicitHeight + 30
                    ScrollBar.horizontal.policy: ScrollBar.AlwaysOff

                    ColumnLayout {
                        id: ovCol
                        width: parent.width - 36
                        x: 18; y: 14
                        spacing: 12

                        // Row 1: 4 Hero Mode Cards
                        RowLayout {
                            Layout.fillWidth: true
                            spacing: 10
                            Repeater {
                                model: [
                                    {key: "office", title: "静音办公", sub: bridge.officeSub},
                                    {key: "balanced", title: "均衡模式", sub: bridge.balancedSub},
                                    {key: "boost", title: "狂暴性能", sub: bridge.boostSub},
                                    {key: "custom", title: "自定义档", sub: bridge.customSub}
                                ]
                                delegate: GlassCard {
                                    theme: pal
                                    Layout.fillWidth: true
                                    Layout.preferredHeight: 74
                                    hoverable: true
                                    hovered: maMode.containsMouse
                                    readonly property bool isAct: bridge.profile === modelData.key
                                    readonly property color mc: pal.modeColor(modelData.key)
                                    accentBorder: isAct ? pal.alpha(mc, 0.72) : "transparent"
                                    tintColor: isAct ? pal.alpha(mc, pal.dark ? 0.16 : 0.12) : "transparent"

                                    ColumnLayout {
                                        anchors.fill: parent
                                        anchors.margins: 13
                                        spacing: 5
                                        RowLayout {
                                            spacing: 7
                                            Rectangle {
                                                width: 8; height: 8; radius: 4
                                                color: mc
                                            }
                                            Text {
                                                text: modelData.title
                                                color: pal.textPrimary
                                                font.pixelSize: 14
                                                font.weight: Font.Bold
                                                font.family: pal.fontFamily
                                            }
                                            Item { Layout.fillWidth: true }
                                            Rectangle {
                                                visible: isAct
                                                radius: 6
                                                color: pal.alpha(mc, pal.dark ? 0.24 : 0.18)
                                                implicitWidth: tagT.implicitWidth + 10
                                                implicitHeight: 17
                                                Text {
                                                    id: tagT
                                                    anchors.centerIn: parent
                                                    text: "生效中"
                                                    color: pal.dark ? Qt.lighter(mc, 1.35) : Qt.darker(mc, 1.25)
                                                    font.pixelSize: 10
                                                    font.weight: Font.DemiBold
                                                    font.family: pal.fontFamily
                                                }
                                            }
                                        }
                                        Text {
                                            text: modelData.sub
                                            color: pal.textMuted
                                            font.pixelSize: 11
                                            font.family: pal.fontFamily
                                            elide: Text.ElideRight
                                            Layout.fillWidth: true
                                        }
                                    }

                                    MouseArea {
                                        id: maMode; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                                        onClicked: bridge.setProfile(modelData.key)
                                    }
                                }
                            }
                        }

                        // Row 2: Context-Sensitive Quick Strip (ONLY controls valid for CURRENT mode!)
                        GlassCard {
                            theme: pal
                            Layout.fillWidth: true
                            Layout.preferredHeight: 46
                            RowLayout {
                                anchors.fill: parent
                                anchors.leftMargin: 14; anchors.rightMargin: 12
                                spacing: 12

                                Text {
                                    text: bridge.platformSummary
                                    color: pal.textSecondary
                                    font.pixelSize: 12
                                    font.family: pal.fontFamily
                                    Layout.fillWidth: true
                                    elide: Text.ElideRight
                                }

                                // Office-only inline switch
                                RowLayout {
                                    visible: bridge.profile === "office"
                                    spacing: 8
                                    Text { text: "静音关睿频"; color: pal.textMuted; font.pixelSize: 12; font.family: pal.fontFamily }
                                    PillSwitch {
                                        theme: pal
                                        checked: bridge.officeNoBoost
                                        accent: pal.modeOffice
                                        onToggled: function(v) { bridge.setOfficeNoBoost(v) }
                                    }
                                }

                                // Boost-only inline submode pill
                                SegmentedPill {
                                    visible: bridge.profile === "boost" && bridge.capTurboSub
                                    theme: pal
                                    compact: true
                                    Layout.preferredWidth: 168
                                    items: [{key: "silent", label: "静音狂暴"}, {key: "extreme", label: "高能狂暴"}]
                                    currentKey: bridge.turboSilent ? "silent" : "extreme"
                                    onPicked: function(k) { bridge.setTurboSilent(k === "silent") }
                                }

                                // Custom-only quick jump
                                Rectangle {
                                    visible: bridge.profile === "custom"
                                    radius: 8; height: 28; width: 102
                                    color: maJump.containsMouse ? pal.ghostHover : pal.ghostBg
                                    border.width: 1; border.color: pal.borderSubtle
                                    Text {
                                        anchors.centerIn: parent; text: "调校参数 →"
                                        color: pal.textPrimary; font.pixelSize: 12; font.weight: Font.Medium; font.family: pal.fontFamily
                                    }
                                    MouseArea {
                                        id: maJump; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                                        onClicked: win.currentTab = 1
                                    }
                                }

                                // Quick Fan Boost Pill
                                Rectangle {
                                    id: bstPill
                                    radius: 8; height: 28; width: 96
                                    readonly property bool isBst: bridge.fanMode === "boost"
                                    color: bstPill.isBst ? pal.dangerBg : (maBst.containsMouse ? pal.ghostHover : pal.ghostBg)
                                    border.width: 1
                                    border.color: bstPill.isBst ? pal.dangerBorder : pal.borderSubtle
                                    Row {
                                        anchors.centerIn: parent; spacing: 5
                                        VecIcon { name: "fan"; width: 13; height: 13; color: bstPill.isBst ? pal.dangerText : pal.textSecondary; anchors.verticalCenter: parent.verticalCenter }
                                        Text {
                                            text: bstPill.isBst ? "强冷中" : "一键强冷"
                                            color: bstPill.isBst ? pal.dangerText : pal.textPrimary
                                            font.pixelSize: 12; font.weight: Font.DemiBold; font.family: pal.fontFamily
                                            anchors.verticalCenter: parent.verticalCenter
                                        }
                                    }
                                    MouseArea {
                                        id: maBst; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                                        onClicked: bridge.toggleFanBoost()
                                    }
                                }
                            }
                        }

                        // Row 3: Dual Hero CPU & GPU Telemetry Bento Cards
                        RowLayout {
                            Layout.fillWidth: true
                            spacing: 12

                            // CPU Bento Card
                            GlassCard {
                                theme: pal
                                Layout.fillWidth: true
                                Layout.preferredHeight: 192
                                ColumnLayout {
                                    anchors.fill: parent; anchors.margins: 15; spacing: 8
                                    RowLayout {
                                        Text { text: bridge.cpuName; color: pal.textPrimary; font.pixelSize: 14; font.weight: Font.DemiBold; font.family: pal.fontFamily }
                                        Item { Layout.fillWidth: true }
                                        Rectangle {
                                            radius: 7; height: 21; implicitWidth: cbTxt.implicitWidth + 14
                                            color: pal.badgeBg; border.width: 1; border.color: pal.borderSubtle
                                            Text { id: cbTxt; anchors.centerIn: parent; text: bridge.cpuBoost ? "睿频开启" : "睿频已关"; color: pal.textSecondary; font.pixelSize: 11; font.weight: Font.Medium; font.family: pal.fontFamily }
                                        }
                                    }
                                    RowLayout {
                                        spacing: 14
                                        RingGauge { theme: pal; value: bridge.cpuTemp; maxValue: 100; label: "CPU 温度" }
                                        ColumnLayout {
                                            Layout.fillWidth: true; spacing: 3
                                            Text { text: bridge.cpuPowerText; color: pal.textPrimary; font.pixelSize: 25; font.weight: Font.Bold; font.family: pal.fontFamily }
                                            Text { text: bridge.cpuFreqText; color: pal.textMuted; font.pixelSize: 12; font.family: pal.fontFamily }
                                            Text { text: bridge.cpuLimitText; color: pal.textDim; font.pixelSize: 11; font.family: pal.fontFamily }
                                        }
                                    }
                                    AreaSparkline {
                                        theme: pal
                                        Layout.fillWidth: true
                                        points: bridge.cpuHistory
                                        accent: pal.accentAlt
                                        maxVal: 130
                                    }
                                }
                            }

                            // GPU Bento Card
                            GlassCard {
                                theme: pal
                                Layout.fillWidth: true
                                Layout.preferredHeight: 192
                                ColumnLayout {
                                    anchors.fill: parent; anchors.margins: 15; spacing: 8
                                    RowLayout {
                                        Text { text: bridge.gpuName; color: pal.textPrimary; font.pixelSize: 14; font.weight: Font.DemiBold; font.family: pal.fontFamily }
                                        Item { Layout.fillWidth: true }
                                        Rectangle {
                                            radius: 7; height: 21; implicitWidth: gbTxt.implicitWidth + 14
                                            color: pal.badgeBg; border.width: 1; border.color: pal.borderSubtle
                                            Text { id: gbTxt; anchors.centerIn: parent; text: bridge.gpuBadge; color: pal.textSecondary; font.pixelSize: 11; font.weight: Font.Medium; font.family: pal.fontFamily }
                                        }
                                    }
                                    RowLayout {
                                        spacing: 14
                                        RingGauge { theme: pal; value: bridge.gpuTemp; maxValue: 95; label: "GPU 温度" }
                                        ColumnLayout {
                                            Layout.fillWidth: true; spacing: 3
                                            Text { text: bridge.gpuPowerText; color: pal.textPrimary; font.pixelSize: 25; font.weight: Font.Bold; font.family: pal.fontFamily }
                                            Text { text: bridge.gpuClockText; color: pal.textMuted; font.pixelSize: 12; font.family: pal.fontFamily }
                                            Text { text: bridge.gpuVramText; color: pal.textDim; font.pixelSize: 11; font.family: pal.fontFamily }
                                        }
                                    }
                                    AreaSparkline {
                                        theme: pal
                                        Layout.fillWidth: true
                                        points: bridge.gpuHistory
                                        accent: pal.modeOffice
                                        maxVal: 145
                                    }
                                }
                            }
                        }

                        // Row 4: Bottom Dual Bento Cards (Fans + Battery)
                        RowLayout {
                            Layout.fillWidth: true
                            spacing: 12

                            // Fans Card
                            GlassCard {
                                theme: pal
                                Layout.fillWidth: true
                                Layout.fillHeight: true
                                Layout.preferredWidth: 3
                                Layout.preferredHeight: 106
                                hoverable: true; hovered: maFanCard.containsMouse
                                ColumnLayout {
                                    anchors.fill: parent; anchors.margins: 14; spacing: 8
                                    RowLayout {
                                        Text { text: "散热风扇"; color: pal.textPrimary; font.pixelSize: 13; font.weight: Font.DemiBold; font.family: pal.fontFamily }
                                        Item { Layout.fillWidth: true }
                                        Rectangle {
                                            radius: 7; height: 20; implicitWidth: fmTxt.implicitWidth + 12
                                            color: pal.badgeBg; border.width: 1; border.color: pal.borderSubtle
                                            Text { id: fmTxt; anchors.centerIn: parent; text: bridge.fanBadge; color: pal.textSecondary; font.pixelSize: 11; font.family: pal.fontFamily }
                                        }
                                    }
                                    // Fan 1 bar
                                    RowLayout {
                                        spacing: 10
                                        Text { text: "主扇 " + bridge.fan1Rpm + " RPM (" + bridge.fan1Pct + "%)"; color: pal.textMuted; font.pixelSize: 12; font.family: pal.fontFamily; Layout.preferredWidth: 140 }
                                        Rectangle {
                                            Layout.fillWidth: true; height: 6; radius: 3; color: pal.barBg
                                            Rectangle {
                                                width: parent.width * Math.min(1, bridge.fan1Rpm / 6000.0)
                                                height: parent.height; radius: 3
                                                gradient: Gradient {
                                                    orientation: Gradient.Horizontal
                                                    GradientStop { position: 0; color: pal.accent }
                                                    GradientStop { position: 1; color: pal.accentAlt }
                                                }
                                                Behavior on width { NumberAnimation { duration: 350 } }
                                            }
                                        }
                                    }
                                    // Fan 2 bar
                                    RowLayout {
                                        spacing: 10
                                        Text { text: "副扇 " + bridge.fan2Rpm + " RPM (" + bridge.fan2Pct + "%)"; color: pal.textMuted; font.pixelSize: 12; font.family: pal.fontFamily; Layout.preferredWidth: 140 }
                                        Rectangle {
                                            Layout.fillWidth: true; height: 6; radius: 3; color: pal.barBg
                                            Rectangle {
                                                width: parent.width * Math.min(1, bridge.fan2Rpm / 6000.0)
                                                height: parent.height; radius: 3
                                                gradient: Gradient {
                                                    orientation: Gradient.Horizontal
                                                    GradientStop { position: 0; color: pal.accent }
                                                    GradientStop { position: 1; color: pal.accentAlt }
                                                }
                                                Behavior on width { NumberAnimation { duration: 350 } }
                                            }
                                        }
                                    }
                                }
                                MouseArea {
                                    id: maFanCard; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                                    onClicked: win.currentTab = 1
                                }
                            }

                            // Battery Quick Card
                            GlassCard {
                                theme: pal
                                Layout.fillWidth: true
                                Layout.preferredWidth: 2
                                Layout.preferredHeight: 106
                                hoverable: true; hovered: maBatCard.containsMouse
                                ColumnLayout {
                                    anchors.fill: parent; anchors.margins: 14; spacing: 6
                                    RowLayout {
                                        Text { text: "供电与限充"; color: pal.textPrimary; font.pixelSize: 13; font.weight: Font.DemiBold; font.family: pal.fontFamily }
                                        Item { Layout.fillWidth: true }
                                        Rectangle {
                                            radius: 7; height: 20; implicitWidth: chTxt.implicitWidth + 12
                                            color: bridge.chargeBlocked ? pal.badgeOkBg : pal.badgeBg
                                            border.width: 1
                                            border.color: bridge.chargeBlocked ? pal.badgeOkBorder : pal.borderSubtle
                                            Text {
                                                id: chTxt; anchors.centerIn: parent
                                                text: bridge.chargeBadgeShort
                                                color: bridge.chargeBlocked ? pal.badgeOkText : pal.textSecondary
                                                font.pixelSize: 11; font.weight: Font.DemiBold; font.family: pal.fontFamily
                                            }
                                        }
                                    }
                                    Text { text: bridge.batHeroText; color: pal.textPrimary; font.pixelSize: 15; font.weight: Font.Bold; font.family: pal.fontFamily }
                                    Text { text: bridge.batSubText; color: pal.textMuted; font.pixelSize: 11; font.family: pal.fontFamily; elide: Text.ElideRight; Layout.fillWidth: true }
                                }
                                MouseArea {
                                    id: maBatCard; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                                    onClicked: win.currentTab = 2
                                }
                            }
                        }

                        // Subtle Footer Daemon Status
                        RowLayout {
                            Layout.fillWidth: true
                            Text {
                                text: "● " + bridge.daemonText
                                color: bridge.connected ? pal.modeOffice : "#F43F5E"
                                font.pixelSize: 11; font.family: pal.fontFamily
                            }
                            Item { Layout.fillWidth: true }
                            Text {
                                text: "窗口关闭后隐藏到托盘（零后台唤醒）"
                                color: pal.textDim
                                font.pixelSize: 11; font.family: pal.fontFamily
                            }
                        }
                    }
                }

                // -------------------------------------------------------- TAB 1: PERFORMANCE & COOLING (STRICT ACTIVE-MODE!)
                ScrollView {
                    clip: true
                    contentWidth: availableWidth
                    contentHeight: perfCol.implicitHeight + 30
                    ScrollBar.horizontal.policy: ScrollBar.AlwaysOff

                    ColumnLayout {
                        id: perfCol
                        width: parent.width - 36
                        x: 18; y: 14
                        spacing: 12

                        // Card 1: Performance Mode & Exclusive Active Parameters
                        GlassCard {
                            theme: pal
                            Layout.fillWidth: true
                            implicitHeight: pmInner.implicitHeight + 28
                            ColumnLayout {
                                id: pmInner
                                anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top
                                anchors.margins: 15; spacing: 12

                                RowLayout {
                                    Text { text: "性能模式与当前生效参数"; color: pal.textPrimary; font.pixelSize: 14; font.weight: Font.DemiBold; font.family: pal.fontFamily }
                                    Item { Layout.fillWidth: true }
                                    Rectangle {
                                        radius: 7; height: 21; implicitWidth: pmBdg.implicitWidth + 14
                                        color: pal.alpha(pal.activeModeColor, pal.dark ? 0.22 : 0.14)
                                        border.width: 1; border.color: pal.alpha(pal.activeModeColor, 0.5)
                                        Text {
                                            id: pmBdg; anchors.centerIn: parent
                                            text: "生效中 · " + bridge.profileLabel
                                            color: pal.dark ? Qt.lighter(pal.activeModeColor, 1.3) : Qt.darker(pal.activeModeColor, 1.2)
                                            font.pixelSize: 11; font.weight: Font.DemiBold; font.family: pal.fontFamily
                                        }
                                    }
                                }

                                SegmentedPill {
                                    theme: pal
                                    Layout.fillWidth: true
                                    items: [
                                        {key: "office", label: "静音办公"},
                                        {key: "balanced", label: "均衡模式"},
                                        {key: "boost", label: "狂暴性能"},
                                        {key: "custom", label: "自定义档"}
                                    ]
                                    currentKey: bridge.profile
                                    onPicked: function(k) { bridge.setProfile(k) }
                                }

                                // ---- OFFICE ONLY
                                ColumnLayout {
                                    visible: bridge.profile === "office"
                                    Layout.fillWidth: true; spacing: 10
                                    Text { text: bridge.officeSpec; color: pal.textMuted; font.pixelSize: 12; font.family: pal.fontFamily }
                                    RowLayout {
                                        ColumnLayout {
                                            spacing: 2; Layout.fillWidth: true
                                            Text { text: "静音档关闭 CPU 睿频"; color: pal.textPrimary; font.pixelSize: 13; font.weight: Font.Medium; font.family: pal.fontFamily }
                                            Text { text: "压制 9955HX 单核瞬时冲频导致的风扇起跳（仅静音办公模式生效）"; color: pal.textMuted; font.pixelSize: 11; font.family: pal.fontFamily }
                                        }
                                        PillSwitch {
                                            theme: pal; checked: bridge.officeNoBoost; accent: pal.modeOffice
                                            onToggled: function(v) { bridge.setOfficeNoBoost(v) }
                                        }
                                    }
                                }

                                // ---- BALANCED ONLY
                                ColumnLayout {
                                    visible: bridge.profile === "balanced"
                                    Layout.fillWidth: true; spacing: 6
                                    Text { text: bridge.balancedSpec; color: pal.textMuted; font.pixelSize: 12; font.family: pal.fontFamily }
                                    Text {
                                        text: "均衡模式由 EC 固件自动动态平衡性能与噪音，无需手动调参。如需独立调节功耗墙与温度墙，请在上方切入「自定义档」。"
                                        color: pal.textDim; font.pixelSize: 12; font.family: pal.fontFamily; wrapMode: Text.WordWrap; Layout.fillWidth: true
                                    }
                                }

                                // ---- BOOST ONLY
                                ColumnLayout {
                                    visible: bridge.profile === "boost"
                                    Layout.fillWidth: true; spacing: 10
                                    Text { text: bridge.boostSpec; color: pal.textMuted; font.pixelSize: 12; font.family: pal.fontFamily }
                                    RowLayout {
                                        Layout.fillWidth: true; spacing: 10
                                        Repeater {
                                            model: [
                                                {key: "silent", title: "静音狂暴", desc: "95°C 温控 · 平台 TPP 75W 低噪高性能"},
                                                {key: "extreme", title: "高能狂暴", desc: "97°C 温控 · 平台 TPP 105W 满血释放"}
                                            ]
                                            delegate: GlassCard {
                                                theme: pal; subtle: true; hoverable: true; hovered: maSub.containsMouse
                                                Layout.fillWidth: true; Layout.preferredHeight: 58
                                                readonly property bool isSel: (bridge.turboSilent ? "silent" : "extreme") === modelData.key
                                                accentBorder: isSel ? pal.alpha(pal.modeBoost, 0.7) : "transparent"
                                                tintColor: isSel ? pal.alpha(pal.modeBoost, pal.dark ? 0.14 : 0.10) : "transparent"
                                                ColumnLayout {
                                                    anchors.fill: parent; anchors.margins: 11; spacing: 2
                                                    Text { text: modelData.title; color: pal.textPrimary; font.pixelSize: 13; font.weight: Font.DemiBold; font.family: pal.fontFamily }
                                                    Text { text: modelData.desc; color: pal.textMuted; font.pixelSize: 11; font.family: pal.fontFamily }
                                                }
                                                MouseArea {
                                                    id: maSub; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                                                    onClicked: bridge.setTurboSilent(modelData.key === "silent")
                                                }
                                            }
                                        }
                                    }
                                }

                                // ---- CUSTOM ONLY (ZERO misleading controls when in other modes!)
                                ColumnLayout {
                                    visible: bridge.profile === "custom"
                                    Layout.fillWidth: true; spacing: 10

                                    RowLayout {
                                        spacing: 8
                                        Text { text: "快捷方案"; color: pal.textMuted; font.pixelSize: 12; font.family: pal.fontFamily }
                                        Repeater {
                                            model: [
                                                {lbl: "静音游戏 65W", p1: 55, p2: 65, p4: 95, tp: 85, dbE: true, dbW: 15, c: 0},
                                                {lbl: "均衡全能 85W", p1: 75, p2: 85, p4: 115, tp: 90, dbE: true, dbW: 15, c: 0},
                                                {lbl: "高能释放 115W", p1: 105, p2: 115, p4: 145, tp: 93, dbE: true, dbW: 25, c: 0},
                                                {lbl: "满血狂暴 145W", p1: 145, p2: 145, p4: 174, tp: 95, dbE: true, dbW: 25, c: 0}
                                            ]
                                            delegate: Rectangle {
                                                height: 27; radius: 8; implicitWidth: pTxt.implicitWidth + 18
                                                color: maP.containsMouse ? pal.ghostHover : pal.ghostBg
                                                border.width: 1; border.color: pal.borderSubtle
                                                Text { id: pTxt; anchors.centerIn: parent; text: modelData.lbl; color: pal.textPrimary; font.pixelSize: 11; font.family: pal.fontFamily }
                                                MouseArea {
                                                    id: maP; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                                                    onClicked: win.applyCustomPreset(modelData.p1, modelData.p2, modelData.p4, modelData.tp, modelData.dbE, modelData.dbW, modelData.c)
                                                }
                                            }
                                        }
                                        Item { Layout.fillWidth: true }
                                    }

                                    GridLayout {
                                        Layout.fillWidth: true; columns: 2; columnSpacing: 18; rowSpacing: 8
                                        GlassSlider {
                                            theme: pal; Layout.fillWidth: true
                                            label: "CPU 长时功耗墙 PL1"; unit: "W"; from: 15; to: 175; value: win.editPl1
                                            onMovedValue: function(v) {
                                                win.editPl1 = Math.round(v)
                                                if (win.editPl2 < win.editPl1) win.editPl2 = win.editPl1
                                                if (win.editPl4 < Math.min(220, win.editPl2 + 20)) win.editPl4 = Math.min(220, win.editPl2 + 20)
                                                win.customDirty = true
                                            }
                                        }
                                        GlassSlider {
                                            theme: pal; Layout.fillWidth: true
                                            label: "CPU 短时功耗墙 PL2"; unit: "W"; from: 15; to: 175; value: win.editPl2
                                            onMovedValue: function(v) {
                                                win.editPl2 = Math.max(win.editPl1, Math.round(v))
                                                if (win.editPl4 < Math.min(220, win.editPl2 + 20)) win.editPl4 = Math.min(220, win.editPl2 + 20)
                                                win.customDirty = true
                                            }
                                        }
                                        GlassSlider {
                                            theme: pal; Layout.fillWidth: true
                                            label: "CPU 峰值功耗墙 PL4 (≥PL2+20W)"; unit: "W"; from: 35; to: 220; value: win.editPl4
                                            onMovedValue: function(v) {
                                                win.editPl4 = Math.max(Math.min(220, win.editPl2 + 20), Math.round(v))
                                                win.customDirty = true
                                            }
                                        }
                                        GlassSlider {
                                            theme: pal; Layout.fillWidth: true
                                            label: "AMD CPU 温度墙 (TjMax)"; unit: "°C"; from: 75; to: 97; value: win.editTemp
                                            onMovedValue: function(v) { win.editTemp = Math.round(v); win.customDirty = true }
                                        }
                                    }

                                    RowLayout {
                                        Layout.fillWidth: true; spacing: 12
                                        Text { text: "GPU Dynamic Boost 动态加速"; color: pal.textPrimary; font.pixelSize: 12; font.weight: Font.Medium; font.family: pal.fontFamily }
                                        PillSwitch {
                                            theme: pal; checked: win.editGpuDbEn
                                            onToggled: function(v) { win.editGpuDbEn = v; win.customDirty = true }
                                        }
                                        Item { Layout.fillWidth: true }
                                    }

                                    GridLayout {
                                        Layout.fillWidth: true; columns: 2; columnSpacing: 18; rowSpacing: 8
                                        GlassSlider {
                                            visible: win.editGpuDbEn
                                            theme: pal; Layout.fillWidth: true
                                            label: "Dynamic Boost 上限"; unit: "W"; from: 5; to: 25; value: win.editGpuDbW
                                            onMovedValue: function(v) { win.editGpuDbW = Math.round(v); win.customDirty = true }
                                        }
                                        GlassSlider {
                                            theme: pal; Layout.fillWidth: true
                                            label: "GPU cTGP 偏移 (0=出厂)"; unit: "W"; from: 0; to: 65; value: win.editGpuCtgp
                                            onMovedValue: function(v) { win.editGpuCtgp = Math.round(v); win.customDirty = true }
                                        }
                                    }

                                    RowLayout {
                                        Layout.fillWidth: true
                                        Text { text: "参数仅在点击应用后写入 EC"; color: pal.textDim; font.pixelSize: 11; font.family: pal.fontFamily }
                                        Item { Layout.fillWidth: true }
                                        Rectangle {
                                            height: 32; radius: 9; implicitWidth: apTxt.implicitWidth + 28
                                            opacity: bridge.customBusy ? 0.55 : 1.0
                                            gradient: Gradient {
                                                orientation: Gradient.Horizontal
                                                GradientStop { position: 0; color: pal.accent }
                                                GradientStop { position: 1; color: pal.accentAlt }
                                            }
                                            Text { id: apTxt; anchors.centerIn: parent; text: bridge.customBusy ? "写入 EC 中..." : "应用自定义参数到 EC"; color: "#FFFFFF"; font.pixelSize: 12; font.weight: Font.DemiBold; font.family: pal.fontFamily }
                                            MouseArea {
                                                anchors.fill: parent; enabled: !bridge.customBusy; cursorShape: Qt.PointingHandCursor
                                                onClicked: {
                                                    win.customDirty = false
                                                    bridge.applyCustomPower(win.editPl1, win.editPl2, win.editPl4, win.editTemp, win.editGpuDbEn, win.editGpuDbW, win.editGpuCtgp)
                                                }
                                            }
                                        }
                                    }
                                }
                            }
                        }

                        // Card 2: Fan & Cooling Strategy (ONLY unfolds RamFan1 curve when selected!)
                        GlassCard {
                            theme: pal
                            Layout.fillWidth: true
                            implicitHeight: fanInner.implicitHeight + 28
                            ColumnLayout {
                                id: fanInner
                                anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top
                                anchors.margins: 15; spacing: 12

                                RowLayout {
                                    Text { text: "散热与风扇策略"; color: pal.textPrimary; font.pixelSize: 14; font.weight: Font.DemiBold; font.family: pal.fontFamily }
                                    Item { Layout.fillWidth: true }
                                    Rectangle {
                                        radius: 7; height: 21; implicitWidth: fbTxt.implicitWidth + 14
                                        color: pal.badgeBg; border.width: 1; border.color: pal.borderSubtle
                                        Text { id: fbTxt; anchors.centerIn: parent; text: bridge.fanBadge; color: pal.textSecondary; font.pixelSize: 11; font.family: pal.fontFamily }
                                    }
                                }

                                SegmentedPill {
                                    theme: pal
                                    Layout.fillWidth: true
                                    items: [
                                        {key: "auto", label: "EC 自动温控"},
                                        {key: "curve", label: "自定义曲线 (RamFan1)"},
                                        {key: "boost", label: "全速强冷"}
                                    ]
                                    currentKey: win.fanStrategyManualCurve ? "curve" : bridge.fanStrategy
                                    onPicked: function(k) {
                                        if (k === "curve") {
                                            win.fanStrategyManualCurve = true
                                            win.fanCurveDirty = true
                                            if (bridge.fanMode === "boost") bridge.setFanMode("auto")
                                            if (!bridge.fanCurve.enabled) bridge.showToast("调整下方曲线节点后，点击「写入并锁存曲线到 EC」生效")
                                        } else {
                                            win.fanStrategyManualCurve = false
                                            win.fanCurveDirty = false
                                            bridge.setFanStrategy(k)
                                        }
                                    }
                                }

                                Text {
                                    visible: !win.fanStrategyManualCurve
                                    text: bridge.fanMode === "boost"
                                          ? "全速强冷已开启，双风扇全速排热。"
                                          : "当前由 EC 固件温度表自动控制双风扇转速，零额外开销。"
                                    color: pal.textDim; font.pixelSize: 12; font.family: pal.fontFamily
                                }

                                // Expandable RamFan1 Editor
                                ColumnLayout {
                                    visible: win.fanStrategyManualCurve
                                    Layout.fillWidth: true; spacing: 10

                                    RowLayout {
                                        Layout.fillWidth: true; spacing: 10
                                        SegmentedPill {
                                            theme: pal; compact: true; Layout.preferredWidth: 186
                                            items: [{key: "cpu", label: "CPU 主风扇"}, {key: "gpu", label: "GPU 副风扇"}]
                                            currentKey: win.fanTab
                                            onPicked: function(k) { win.fanTab = k }
                                        }
                                        RowLayout {
                                            spacing: 6
                                            Text { text: "主副同曲线"; color: pal.textMuted; font.pixelSize: 12; font.family: pal.fontFamily }
                                            PillSwitch {
                                                theme: pal; checked: win.fanLinked
                                                onToggled: function(v) {
                                                    win.fanLinked = v; win.fanCurveDirty = true
                                                    if (v) win.gpuCurvePts = win.cpuCurvePts.slice()
                                                }
                                            }
                                        }
                                        Item { Layout.fillWidth: true }
                                        Repeater {
                                            model: [{k: "quiet", l: "静音"}, {k: "balanced", l: "均衡"}, {k: "cool", l: "激进"}]
                                            delegate: Rectangle {
                                                height: 26; radius: 7; implicitWidth: fpT.implicitWidth + 16
                                                color: maFp.containsMouse ? pal.ghostHover : pal.ghostBg
                                                border.width: 1; border.color: pal.borderSubtle
                                                Text { id: fpT; anchors.centerIn: parent; text: modelData.l; color: pal.textPrimary; font.pixelSize: 11; font.family: pal.fontFamily }
                                                MouseArea {
                                                    id: maFp; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                                                    onClicked: {
                                                        var pts = bridge.fanPreset(modelData.k)
                                                        if (win.fanLinked) { win.cpuCurvePts = pts; win.gpuCurvePts = pts }
                                                        else if (win.fanTab === "cpu") win.cpuCurvePts = pts
                                                        else win.gpuCurvePts = pts
                                                        win.fanCurveDirty = true
                                                    }
                                                }
                                            }
                                        }
                                    }

                                    FanCurveEditor {
                                        theme: pal
                                        Layout.fillWidth: true
                                        accent: win.fanTab === "cpu" ? pal.accentAlt : pal.modeOffice
                                        points: win.fanTab === "cpu" ? win.cpuCurvePts : win.gpuCurvePts
                                        liveTemp: win.fanTab === "cpu" ? bridge.cpuTemp : bridge.gpuTemp
                                        liveDuty: win.fanTab === "cpu" ? bridge.fan1Pct : bridge.fan2Pct
                                        onCurveEdited: function(pts) {
                                            win.fanCurveDirty = true
                                            if (win.fanTab === "cpu") {
                                                win.cpuCurvePts = pts
                                                if (win.fanLinked) win.gpuCurvePts = pts
                                            } else {
                                                win.gpuCurvePts = pts
                                                if (win.fanLinked) win.cpuCurvePts = pts
                                            }
                                        }
                                    }

                                    GlassSlider {
                                        theme: pal; Layout.fillWidth: true
                                        label: "风扇提速平滑斜率 (0x0787)"; unit: "ms/步"; from: 100; to: 1000; stepSize: 100; value: win.fanRampMs
                                        onMovedValue: function(v) { win.fanRampMs = Math.round(v); win.fanCurveDirty = true }
                                    }

                                    RowLayout {
                                        Layout.fillWidth: true
                                        Text { text: "含 60°C 独立温源停转看门狗自动回退 EC"; color: pal.textDim; font.pixelSize: 11; font.family: pal.fontFamily }
                                        Item { Layout.fillWidth: true }
                                        Rectangle {
                                            height: 32; radius: 9; implicitWidth: wcTxt.implicitWidth + 28
                                            opacity: bridge.curveBusy ? 0.55 : 1.0
                                            gradient: Gradient {
                                                orientation: Gradient.Horizontal
                                                GradientStop { position: 0; color: pal.accent }
                                                GradientStop { position: 1; color: pal.accentAlt }
                                            }
                                            Text { id: wcTxt; anchors.centerIn: parent; text: bridge.curveBusy ? "写入 EC 中 (约 6 秒)..." : "写入并锁存曲线到 EC"; color: "#FFFFFF"; font.pixelSize: 12; font.weight: Font.DemiBold; font.family: pal.fontFamily }
                                            MouseArea {
                                                anchors.fill: parent; enabled: !bridge.curveBusy; cursorShape: Qt.PointingHandCursor
                                                onClicked: {
                                                    win.fanCurveDirty = false
                                                    bridge.applyFanCurve(win.fanLinked, win.fanRampMs, win.cpuCurvePts, win.gpuCurvePts)
                                                }
                                            }
                                        }
                                    }
                                }
                            }
                        }

                        // Card 3: Overheat Guard (thresholds collapse when OFF!)
                        GlassCard {
                            theme: pal
                            Layout.fillWidth: true
                            implicitHeight: guardInner.implicitHeight + 28
                            ColumnLayout {
                                id: guardInner
                                anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top
                                anchors.margins: 15; spacing: 10

                                RowLayout {
                                    ColumnLayout {
                                        spacing: 2; Layout.fillWidth: true
                                        Text { text: "高温自动强冷保护"; color: pal.textPrimary; font.pixelSize: 14; font.weight: Font.DemiBold; font.family: pal.fontFamily }
                                        Text { text: "超过触发温度自动拉满风扇，回落至恢复温度后交还 EC"; color: pal.textMuted; font.pixelSize: 11; font.family: pal.fontFamily }
                                    }
                                    PillSwitch {
                                        theme: pal; checked: bridge.guardEnabled; accent: pal.modeBoost
                                        onToggled: function(v) { bridge.setFanGuard(v, bridge.guardOn, bridge.guardOff) }
                                    }
                                }

                                GridLayout {
                                    visible: bridge.guardEnabled
                                    Layout.fillWidth: true; columns: 2; columnSpacing: 18
                                    GlassSlider {
                                        theme: pal; Layout.fillWidth: true; accent: pal.modeBoost
                                        label: "触发强冷温度"; unit: "°C"; from: 70; to: 95; value: bridge.guardOn
                                        onCommitted: function(v) {
                                            var onT = Math.round(v)
                                            var offT = Math.min(bridge.guardOff, onT - 4)
                                            bridge.setFanGuard(true, onT, offT)
                                        }
                                    }
                                    GlassSlider {
                                        theme: pal; Layout.fillWidth: true; accent: pal.modeBoost
                                        label: "回落恢复温度"; unit: "°C"; from: 60; to: 88; value: bridge.guardOff
                                        onCommitted: function(v) {
                                            var offT = Math.min(Math.round(v), bridge.guardOn - 4)
                                            bridge.setFanGuard(true, bridge.guardOn, offT)
                                        }
                                    }
                                }
                            }
                        }
                    }
                }

                // -------------------------------------------------------- TAB 2: BATTERY CARE
                ScrollView {
                    clip: true
                    contentWidth: availableWidth
                    contentHeight: batCol.implicitHeight + 30
                    ScrollBar.horizontal.policy: ScrollBar.AlwaysOff

                    ColumnLayout {
                        id: batCol
                        width: parent.width - 36
                        x: 18; y: 14
                        spacing: 12

                        // Hero Battery Status Bento Strip
                        GlassCard {
                            theme: pal
                            Layout.fillWidth: true
                            Layout.preferredHeight: 86
                            RowLayout {
                                anchors.fill: parent; anchors.margins: 16; spacing: 18
                                ColumnLayout {
                                    spacing: 2
                                    Text { text: bridge.batHeroText; color: pal.textPrimary; font.pixelSize: 20; font.weight: Font.Bold; font.family: pal.fontFamily }
                                    Text { text: bridge.batHealthLine; color: pal.textMuted; font.pixelSize: 12; font.family: pal.fontFamily }
                                }
                                Item { Layout.fillWidth: true }
                                Rectangle {
                                    radius: 9; height: 28; implicitWidth: bVoltT.implicitWidth + 20
                                    color: pal.badgeBg; border.width: 1; border.color: pal.borderSubtle
                                    Text { id: bVoltT; anchors.centerIn: parent; text: bridge.batVoltBadge; color: pal.textSecondary; font.pixelSize: 12; font.weight: Font.Medium; font.family: pal.fontFamily }
                                }
                            }
                        }

                        // Card 1: Timed Charge Hold (0x07F4-0x07F6)
                        GlassCard {
                            theme: pal
                            Layout.fillWidth: true
                            implicitHeight: chInner.implicitHeight + 28
                            ColumnLayout {
                                id: chInner
                                anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top
                                anchors.margins: 15; spacing: 12

                                RowLayout {
                                    ColumnLayout {
                                        spacing: 2; Layout.fillWidth: true
                                        Text { text: "定时充电上限保护（0x07F4–0x07F6 · 关机持续生效）"; color: pal.textPrimary; font.pixelSize: 14; font.weight: Font.DemiBold; font.family: pal.fontFamily }
                                        Text { text: "达到上限自动拦截充电，电量回落 5% 或拔电时自动解除恢复"; color: pal.textMuted; font.pixelSize: 11; font.family: pal.fontFamily }
                                    }
                                    Rectangle {
                                        radius: 8; height: 24; implicitWidth: chStateT.implicitWidth + 16
                                        color: bridge.chargeBlocked ? pal.badgeOkBg : pal.badgeBg
                                        border.width: 1; border.color: bridge.chargeBlocked ? pal.badgeOkBorder : pal.borderSubtle
                                        Text {
                                            id: chStateT; anchors.centerIn: parent
                                            text: bridge.chargeBadgeLong
                                            color: bridge.chargeBlocked ? pal.badgeOkText : pal.textSecondary
                                            font.pixelSize: 11; font.weight: Font.DemiBold; font.family: pal.fontFamily
                                        }
                                    }
                                    PillSwitch {
                                        theme: pal; checked: bridge.chargeLimit < 100; accent: pal.modeOffice
                                        onToggled: function(v) { bridge.toggleChargeLimit(v) }
                                    }
                                }

                                ColumnLayout {
                                    visible: bridge.chargeLimit < 100
                                    Layout.fillWidth: true; spacing: 10
                                    GlassSlider {
                                        theme: pal; Layout.fillWidth: true; accent: pal.modeOffice
                                        label: "充电上限阈值"; unit: "%"; from: 40; to: 95; stepSize: 5; value: Math.min(95, bridge.chargeLimit)
                                        onCommitted: function(v) { bridge.setChargeLimit(Math.round(v)) }
                                    }
                                    RowLayout {
                                        spacing: 8
                                        Repeater {
                                            model: [{p: 60, l: "60% 长期插电"}, {p: 80, l: "80% 日常护航"}, {p: 90, l: "90% 均衡续航"}]
                                            delegate: Rectangle {
                                                height: 28; radius: 8; implicitWidth: qT.implicitWidth + 20
                                                readonly property bool isSel: bridge.chargeLimit === modelData.p
                                                color: isSel ? pal.alpha(pal.modeOffice, pal.dark ? 0.22 : 0.14) : (maQ.containsMouse ? pal.ghostHover : pal.ghostBg)
                                                border.width: 1; border.color: isSel ? pal.alpha(pal.modeOffice, 0.65) : pal.borderSubtle
                                                Text { id: qT; anchors.centerIn: parent; text: modelData.l; color: pal.textPrimary; font.pixelSize: 12; font.weight: isSel ? Font.DemiBold : Font.Normal; font.family: pal.fontFamily }
                                                MouseArea { id: maQ; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: bridge.setChargeLimit(modelData.p) }
                                            }
                                        }
                                        Item { Layout.fillWidth: true }
                                    }
                                }
                            }
                        }

                        // Card 2: Official 3-Tier Voltage Protection (BAT0/charge_types)
                        GlassCard {
                            theme: pal
                            Layout.fillWidth: true
                            implicitHeight: bmInner.implicitHeight + 28
                            ColumnLayout {
                                id: bmInner
                                anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top
                                anchors.margins: 15; spacing: 12
                                Text { text: "官方三档降压护电池（内核 BAT0/charge_types）"; color: pal.textPrimary; font.pixelSize: 14; font.weight: Font.DemiBold; font.family: pal.fontFamily }
                                RowLayout {
                                    Layout.fillWidth: true; spacing: 10
                                    Repeater {
                                        model: [
                                            {key: "Long_Life", title: "长效模式", desc: "满电压充放，适合外出续航"},
                                            {key: "Standard", title: "均衡保护", desc: "每节降压 100mV，兼顾寿命"},
                                            {key: "Trickle", title: "工作站保护", desc: "每节降压 200mV，适合常年插电"}
                                        ]
                                        delegate: GlassCard {
                                            theme: pal; subtle: true; hoverable: true; hovered: maBm.containsMouse
                                            Layout.fillWidth: true; Layout.preferredHeight: 62
                                            readonly property bool isSel: bridge.batteryMode === modelData.key
                                            accentBorder: isSel ? pal.alpha(pal.accent, 0.75) : "transparent"
                                            tintColor: isSel ? pal.alpha(pal.accent, pal.dark ? 0.16 : 0.10) : "transparent"
                                            ColumnLayout {
                                                anchors.fill: parent; anchors.margins: 12; spacing: 3
                                                Text { text: modelData.title; color: pal.textPrimary; font.pixelSize: 13; font.weight: Font.DemiBold; font.family: pal.fontFamily }
                                                Text { text: modelData.desc; color: pal.textMuted; font.pixelSize: 11; font.family: pal.fontFamily }
                                            }
                                            MouseArea {
                                                id: maBm; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                                                onClicked: bridge.setBatteryMode(modelData.key)
                                            }
                                        }
                                    }
                                }
                            }
                        }
                    }
                }

                // -------------------------------------------------------- TAB 3: DEVICES & SYSTEM
                ScrollView {
                    clip: true
                    contentWidth: availableWidth
                    contentHeight: devCol.implicitHeight + 30
                    ScrollBar.horizontal.policy: ScrollBar.AlwaysOff

                    ColumnLayout {
                        id: devCol
                        width: parent.width - 36
                        x: 18; y: 14
                        spacing: 12

                        // Card 1: Keyboard RGB (context-aware: off hides both, rainbow hides color dots!)
                        GlassCard {
                            theme: pal
                            Layout.fillWidth: true
                            implicitHeight: rgbInner.implicitHeight + 28
                            ColumnLayout {
                                id: rgbInner
                                anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top
                                anchors.margins: 15; spacing: 12

                                RowLayout {
                                    Text { text: "ITE 8291 键盘 RGB 背光"; color: pal.textPrimary; font.pixelSize: 14; font.weight: Font.DemiBold; font.family: pal.fontFamily }
                                    Item { Layout.fillWidth: true }
                                    SegmentedPill {
                                        theme: pal; compact: true; Layout.preferredWidth: 216
                                        items: [{key: "off", label: "关闭"}, {key: "solid", label: "单色常亮"}, {key: "rainbow", label: "硬件彩虹"}]
                                        currentKey: bridge.kbdEffect
                                        onPicked: function(k) { bridge.setKbdEffect(k) }
                                    }
                                }

                                GlassSlider {
                                    visible: bridge.kbdEffect !== "off"
                                    theme: pal; Layout.fillWidth: true
                                    label: "背光亮度"; unit: "/ 200"; from: 10; to: 200; value: Math.max(10, bridge.kbdBrightness)
                                    onCommitted: function(v) { bridge.setKbdBrightness(Math.round(v)) }
                                }

                                RowLayout {
                                    visible: bridge.kbdEffect === "solid"
                                    Layout.fillWidth: true; spacing: 9
                                    Text { text: "配色"; color: pal.textMuted; font.pixelSize: 12; font.family: pal.fontFamily }
                                    Repeater {
                                        model: [
                                            {hex: "#F1F5F9", r: 200, g: 200, b: 200},
                                            {hex: "#00DFC8", r: 0, g: 200, b: 180},
                                            {hex: "#3898FF", r: 40, g: 120, b: 200},
                                            {hex: "#A855F7", r: 150, g: 50, b: 200},
                                            {hex: "#F43F5E", r: 200, g: 30, b: 40},
                                            {hex: "#FB923C", r: 200, g: 100, b: 15},
                                            {hex: "#22C55E", r: 20, g: 190, b: 80},
                                            {hex: "#FACC15", r: 200, g: 165, b: 25}
                                        ]
                                        delegate: Rectangle {
                                            width: 22; height: 22; radius: 11
                                            color: modelData.hex
                                            border.width: maCol.containsMouse ? 2.2 : 1.5
                                            border.color: maCol.containsMouse ? "#FFFFFF" : pal.borderHover
                                            MouseArea {
                                                id: maCol; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                                                onClicked: bridge.setKbdColor(modelData.r, modelData.g, modelData.b)
                                            }
                                        }
                                    }
                                    Item { Layout.fillWidth: true }
                                    Rectangle {
                                        height: 26; radius: 7; implicitWidth: cpT.implicitWidth + 16
                                        color: maCp.containsMouse ? pal.ghostHover : pal.ghostBg
                                        border.width: 1; border.color: pal.borderSubtle
                                        Text { id: cpT; anchors.centerIn: parent; text: "自定义色盘..."; color: pal.textPrimary; font.pixelSize: 11; font.family: pal.fontFamily }
                                        MouseArea { id: maCp; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: bridge.openColorDialog() }
                                    }
                                }

                                RowLayout {
                                    Text { text: "离电自动关灯（拔掉电源熄灭，插电自动恢复）"; color: pal.textMuted; font.pixelSize: 12; font.family: pal.fontFamily; Layout.fillWidth: true }
                                    PillSwitch {
                                        theme: pal; checked: bridge.acLedOff
                                        onToggled: function(v) { bridge.setAcLedOff(v) }
                                    }
                                }
                            }
                        }

                        // Card 2: 2x2 Bento Hardware Toggles Grid
                        GlassCard {
                            theme: pal
                            Layout.fillWidth: true
                            implicitHeight: swInner.implicitHeight + 28
                            ColumnLayout {
                                id: swInner
                                anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top
                                anchors.margins: 15; spacing: 10
                                Text { text: "平台硬件开关（开机与唤醒自动恢复）"; color: pal.textPrimary; font.pixelSize: 14; font.weight: Font.DemiBold; font.family: pal.fontFamily }
                                GridLayout {
                                    Layout.fillWidth: true; columns: 2; columnSpacing: 10; rowSpacing: 10
                                    Repeater {
                                        model: [
                                            {key: "fn_lock", title: "Fn 锁定", desc: "F1–F12 直接触发多媒体快捷键"},
                                            {key: "super_key_enable", title: "Win / Super 键", desc: "关闭可防游戏误触开始菜单"},
                                            {key: "breathing_in_suspend", title: "睡眠呼吸灯", desc: "合盖休眠时指示灯呼吸提示"},
                                            {key: "touchpad_toggle_enable", title: "触控板双击开关", desc: "双击左上角快速启停触控板"}
                                        ]
                                        delegate: GlassCard {
                                            theme: pal; subtle: true
                                            Layout.fillWidth: true; Layout.preferredHeight: 56
                                            RowLayout {
                                                anchors.fill: parent; anchors.margins: 12; spacing: 8
                                                ColumnLayout {
                                                    spacing: 1; Layout.fillWidth: true
                                                    Text { text: modelData.title; color: pal.textPrimary; font.pixelSize: 12; font.weight: Font.Medium; font.family: pal.fontFamily }
                                                    Text { text: modelData.desc; color: pal.textDim; font.pixelSize: 11; font.family: pal.fontFamily; elide: Text.ElideRight; Layout.fillWidth: true }
                                                }
                                                PillSwitch {
                                                    theme: pal
                                                    checked: Boolean(bridge.toggles[modelData.key])
                                                    onToggled: function(v) { bridge.setToggle(modelData.key, modelData.title, v) }
                                                }
                                            }
                                        }
                                    }
                                }
                            }
                        }

                        // Card 3: MUX + Hardware Matrix
                        GlassCard {
                            theme: pal
                            Layout.fillWidth: true
                            implicitHeight: muxInner.implicitHeight + 28
                            ColumnLayout {
                                id: muxInner
                                anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top
                                anchors.margins: 15; spacing: 10
                                RowLayout {
                                    Text { text: "显卡输出模式 (MUX · 需重启生效)"; color: pal.textPrimary; font.pixelSize: 14; font.weight: Font.DemiBold; font.family: pal.fontFamily }
                                    Item { Layout.fillWidth: true }
                                    Rectangle {
                                        radius: 7; height: 21; implicitWidth: mxT.implicitWidth + 14
                                        color: pal.badgeBg; border.width: 1; border.color: pal.borderSubtle
                                        Text { id: mxT; anchors.centerIn: parent; text: bridge.muxState; color: pal.textSecondary; font.pixelSize: 11; font.family: pal.fontFamily }
                                    }
                                }
                                SegmentedPill {
                                    theme: pal; Layout.fillWidth: true
                                    items: [{key: "standard", label: "标准混合输出"}, {key: "dgpu", label: "独显直连 (dGPU)"}]
                                    currentKey: win.pendingMux !== "" ? win.pendingMux : bridge.muxKey
                                    onPicked: function(k) { win.pendingMux = k }
                                }
                                GlassCard {
                                    visible: win.pendingMux !== "" && win.pendingMux !== bridge.muxKey
                                    theme: pal; subtle: true; Layout.fillWidth: true; Layout.preferredHeight: 42
                                    accentBorder: pal.dangerBorder; tintColor: pal.dangerBg
                                    RowLayout {
                                        anchors.fill: parent; anchors.leftMargin: 12; anchors.rightMargin: 10; spacing: 8
                                        Text {
                                            text: "确认切换为「" + (win.pendingMux === "dgpu" ? "独显直连" : "混合输出") + "」？需重启生效"
                                            color: pal.dangerText; font.pixelSize: 12; font.family: pal.fontFamily; Layout.fillWidth: true
                                        }
                                        Rectangle {
                                            height: 26; radius: 7; width: 52; color: pal.ghostBg; border.width: 1; border.color: pal.borderSubtle
                                            Text { anchors.centerIn: parent; text: "取消"; color: pal.textPrimary; font.pixelSize: 11; font.family: pal.fontFamily }
                                            MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: win.pendingMux = "" }
                                        }
                                        Rectangle {
                                            height: 26; radius: 7; width: 72; color: "#E11D48"
                                            Text { anchors.centerIn: parent; text: "确认切换"; color: "#FFFFFF"; font.pixelSize: 11; font.weight: Font.DemiBold; font.family: pal.fontFamily }
                                            MouseArea {
                                                anchors.fill: parent; cursorShape: Qt.PointingHandCursor
                                                onClicked: { bridge.commitMux(win.pendingMux); win.pendingMux = "" }
                                            }
                                        }
                                    }
                                }

                                Rectangle { Layout.fillWidth: true; height: 1; color: pal.borderSubtle }
                                Text { text: bridge.sysInfoLine; color: pal.textMuted; font.pixelSize: 11; font.family: pal.fontFamily; wrapMode: Text.WordWrap; Layout.fillWidth: true; lineHeight: 1.4 }
                            }
                        }
                    }
                }
            }
        }

        // Floating Bottom Toast Pill
        Rectangle {
            id: toastBox
            anchors.horizontalCenter: parent.horizontalCenter
            anchors.bottom: parent.bottom
            anchors.bottomMargin: 16
            height: 32
            width: Math.min(parent.width - 60, toastTxt.implicitWidth + 28)
            radius: 16
            color: pal.dark ? "#EB222634" : "#F5FFFFFF"
            border.width: 1
            border.color: pal.borderHover
            opacity: bridge.toastText !== "" ? 1.0 : 0.0
            visible: opacity > 0.01
            Behavior on opacity { NumberAnimation { duration: 180 } }

            Text {
                id: toastTxt
                anchors.centerIn: parent
                text: bridge.toastText
                color: pal.textPrimary
                font.pixelSize: 12
                font.weight: Font.Medium
                font.family: pal.fontFamily
            }
        }
    }
}
