import QtQuick

Item {
    id: root
    property var theme
    property real value: -1
    property real maxValue: 100
    property string label: "CPU"
    property string unit: "°C"
    property real animVal: value >= 0 ? value : 0

    Behavior on animVal { NumberAnimation { duration: 420; easing.type: Easing.OutCubic } }
    onAnimValChanged: cv.requestPaint()
    onValueChanged: cv.requestPaint()

    width: 86
    height: 86

    readonly property color ringColor: {
        if (value < 0) return theme.textDim
        var f = value / maxValue
        if (f >= 0.85) return "#F43F5E"
        if (f >= 0.70) return "#F59E0B"
        return "#10B981"
    }

    Canvas {
        id: cv
        anchors.fill: parent
        renderTarget: Canvas.FramebufferObject
        renderStrategy: Canvas.Cooperative

        onPaint: {
            var ctx = getContext("2d")
            ctx.reset()
            var cx = width / 2, cy = height / 2, r = Math.min(width, height) / 2 - 7
            var start = Math.PI * 0.75
            var span = Math.PI * 1.5

            // Track arc
            ctx.beginPath()
            ctx.arc(cx, cy, r, start, start + span, false)
            ctx.lineWidth = 6
            ctx.lineCap = "round"
            ctx.strokeStyle = theme.barBg
            ctx.stroke()

            if (root.value >= 0) {
                var frac = Math.max(0, Math.min(1, root.animVal / root.maxValue))
                var end = start + span * frac
                // Soft glow under-stroke
                ctx.beginPath()
                ctx.arc(cx, cy, r, start, end, false)
                ctx.lineWidth = 10
                ctx.lineCap = "round"
                ctx.strokeStyle = theme.alpha(root.ringColor, theme.dark ? 0.22 : 0.16)
                ctx.stroke()

                // Crisp foreground arc
                ctx.beginPath()
                ctx.arc(cx, cy, r, start, end, false)
                ctx.lineWidth = 6
                ctx.lineCap = "round"
                ctx.strokeStyle = root.ringColor
                ctx.stroke()
            }
        }
    }

    Connections {
        target: theme
        function onDarkChanged() { cv.requestPaint() }
    }

    Column {
        anchors.centerIn: parent
        spacing: 1
        Text {
            anchors.horizontalCenter: parent.horizontalCenter
            text: root.value >= 0 ? (Math.round(root.value) + root.unit) : "--"
            color: theme.textPrimary
            font.pixelSize: 17
            font.weight: Font.Bold
            font.family: theme.fontFamily
        }
        Text {
            anchors.horizontalCenter: parent.horizontalCenter
            text: root.label
            color: theme.textMuted
            font.pixelSize: 10
            font.family: theme.fontFamily
        }
    }
}
