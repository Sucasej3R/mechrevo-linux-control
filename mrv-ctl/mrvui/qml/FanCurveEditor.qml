import QtQuick

Item {
    id: root
    property var theme
    property color accent: "#58B1F4"
    property var points: [
        {temp: 30, duty: 0}, {temp: 45, duty: 28}, {temp: 52, duty: 35},
        {temp: 58, duty: 42}, {temp: 64, duty: 50}, {temp: 70, duty: 60},
        {temp: 76, duty: 72}, {temp: 82, duty: 84}, {temp: 88, duty: 94},
        {temp: 94, duty: 100}
    ]
    property real liveTemp: -1
    property real liveDuty: -1
    property int dragIdx: -1
    property int hoverIdx: -1
    signal curveEdited(var pts)

    implicitHeight: 220

    readonly property real tMin: 20
    readonly property real tMax: 100
    readonly property real padL: 42
    readonly property real padR: 16
    readonly property real padT: 16
    readonly property real padB: 28

    function toScreen(t, d) {
        var pw = Math.max(60, width - padL - padR)
        var ph = Math.max(60, height - padT - padB)
        return {
            x: padL + ((t - tMin) / (tMax - tMin)) * pw,
            y: padT + ph - (d / 100.0) * ph
        }
    }

    function fromScreen(px, py) {
        var pw = Math.max(60, width - padL - padR)
        var ph = Math.max(60, height - padT - padB)
        var tx = Math.max(0, Math.min(1, (px - padL) / pw))
        var dy = Math.max(0, Math.min(1, (padT + ph - py) / ph))
        return {
            temp: Math.round(tMin + tx * (tMax - tMin)),
            duty: Math.round(dy * 100)
        }
    }

    function nearestIdx(px, py) {
        var best = -1, bestD = 15
        for (var i = 0; i < points.length; i++) {
            var sp = toScreen(points[i].temp, points[i].duty)
            var dist = Math.hypot(sp.x - px, sp.y - py)
            if (dist < bestD) { bestD = dist; best = i }
        }
        return best
    }

    onPointsChanged: cv.requestPaint()
    onAccentChanged: cv.requestPaint()
    onLiveTempChanged: cv.requestPaint()
    onLiveDutyChanged: cv.requestPaint()
    onWidthChanged: cv.requestPaint()

    Connections {
        target: theme
        function onDarkChanged() { cv.requestPaint() }
    }

    Canvas {
        id: cv
        anchors.fill: parent
        onPaint: {
            var ctx = getContext("2d")
            ctx.reset()
            var w = width, h = height
            var pw = Math.max(60, w - padL - padR)
            var ph = Math.max(60, h - padT - padB)

            // Canvas backdrop
            ctx.fillStyle = theme.surfaceSubtle
            ctx.strokeStyle = theme.borderSubtle
            ctx.lineWidth = 1
            ctx.beginPath()
            ctx.roundedRect(0.5, 0.5, w - 1, h - 1, 11, 11)
            ctx.fill()
            ctx.stroke()

            // Grid lines & labels
            ctx.font = "10px 'Noto Sans CJK SC', sans-serif"
            ctx.setLineDash([3, 3])
            ctx.strokeStyle = theme.borderSubtle
            for (var d = 0; d <= 100; d += 20) {
                var gy = toScreen(tMin, d).y
                ctx.beginPath(); ctx.moveTo(padL, gy); ctx.lineTo(padL + pw, gy); ctx.stroke()
                ctx.fillStyle = theme.textDim
                ctx.textAlign = "right"
                ctx.fillText(d + "%", padL - 6, gy + 3)
            }
            for (var t = 20; t <= 100; t += 10) {
                var gx = toScreen(t, 0).x
                ctx.beginPath(); ctx.moveTo(gx, padT); ctx.lineTo(gx, padT + ph); ctx.stroke()
                ctx.fillStyle = theme.textDim
                ctx.textAlign = "center"
                ctx.fillText(t + "°", gx, padT + ph + 16)
            }
            ctx.setLineDash([])

            if (!points || points.length < 2) return
            var spts = []
            for (var i = 0; i < points.length; i++) spts.push(toScreen(points[i].temp, points[i].duty))

            // Gradient area under curve
            ctx.beginPath()
            ctx.moveTo(spts[0].x, spts[0].y)
            for (var j = 1; j < spts.length; j++) ctx.lineTo(spts[j].x, spts[j].y)
            ctx.strokeStyle = root.accent
            ctx.lineWidth = 2.2
            ctx.stroke()

            ctx.lineTo(spts[spts.length - 1].x, padT + ph)
            ctx.lineTo(spts[0].x, padT + ph)
            ctx.closePath()
            var grad = ctx.createLinearGradient(0, padT, 0, padT + ph)
            grad.addColorStop(0, theme.alpha(root.accent, theme.dark ? 0.30 : 0.22))
            grad.addColorStop(1, theme.alpha(root.accent, 0.02))
            ctx.fillStyle = grad
            ctx.fill()

            // Live crosshair
            if (liveTemp >= 0 && liveDuty >= 0) {
                var lp = toScreen(Math.max(tMin, Math.min(tMax, liveTemp)), Math.max(0, Math.min(100, liveDuty)))
                ctx.setLineDash([2, 3])
                ctx.strokeStyle = "#F59E0B"
                ctx.lineWidth = 1
                ctx.beginPath()
                ctx.moveTo(lp.x, padT); ctx.lineTo(lp.x, padT + ph)
                ctx.moveTo(padL, lp.y); ctx.lineTo(padL + pw, lp.y)
                ctx.stroke()
                ctx.setLineDash([])
                ctx.beginPath(); ctx.arc(lp.x, lp.y, 4.5, 0, Math.PI * 2)
                ctx.fillStyle = "#F59E0B"; ctx.fill()
                ctx.strokeStyle = "#FFFFFF"; ctx.lineWidth = 1.5; ctx.stroke()
            }

            // Draggable nodes
            var act = dragIdx >= 0 ? dragIdx : hoverIdx
            for (var k = 0; k < spts.length; k++) {
                var isAct = (k === act)
                var rad = isAct ? 6.2 : 4.5
                ctx.beginPath(); ctx.arc(spts[k].x, spts[k].y, rad, 0, Math.PI * 2)
                if (k === 0) {
                    ctx.fillStyle = theme.textDim
                    ctx.strokeStyle = theme.textMuted
                } else {
                    ctx.fillStyle = isAct ? "#FFFFFF" : root.accent
                    ctx.strokeStyle = isAct ? root.accent : "#FFFFFF"
                }
                ctx.lineWidth = 1.8
                ctx.fill(); ctx.stroke()
            }

            // Hover / drag tooltip pill
            if (act >= 0 && act < points.length) {
                var pt = points[act], sp = spts[act]
                var tip = "点" + act + " · " + pt.temp + "°C → " + pt.duty + "%" + (act === 0 ? " (待机)" : "")
                var tw = act === 0 ? 124 : 96
                var tx = Math.max(padL + 4, Math.min(padL + pw - tw - 4, sp.x - tw / 2))
                var ty = sp.y > padT + 34 ? sp.y - 30 : sp.y + 12
                ctx.fillStyle = theme.dark ? "#E61C202B" : "#F0FFFFFF"
                ctx.strokeStyle = root.accent
                ctx.lineWidth = 1
                ctx.beginPath(); ctx.roundedRect(tx, ty, tw, 22, 6, 6); ctx.fill(); ctx.stroke()
                ctx.fillStyle = theme.textPrimary
                ctx.textAlign = "center"
                ctx.fillText(tip, tx + tw / 2, ty + 14.5)
            }
        }
    }

    MouseArea {
        anchors.fill: parent
        hoverEnabled: true
        cursorShape: dragIdx >= 0 ? Qt.ClosedHandCursor : (hoverIdx >= 0 ? Qt.OpenHandCursor : Qt.ArrowCursor)

        onPressed: function(mouse) {
            var idx = root.nearestIdx(mouse.x, mouse.y)
            if (idx >= 0) {
                root.dragIdx = idx
                cv.requestPaint()
            }
        }
        onPositionChanged: function(mouse) {
            if (root.dragIdx >= 0) {
                var i = root.dragIdx
                var v = root.fromScreen(mouse.x, mouse.y)
                var pts = root.points.slice()
                var tLo = i === 0 ? root.tMin : pts[i - 1].temp + 4
                var tHi = i === pts.length - 1 ? root.tMax : pts[i + 1].temp - 4
                tHi = Math.max(tLo, tHi)
                var t = Math.max(tLo, Math.min(tHi, v.temp))
                var d = 0
                if (i > 0) {
                    var dLo = i === 1 ? Math.max(10, pts[0].duty) : pts[i - 1].duty
                    var dHi = i === pts.length - 1 ? 100 : pts[i + 1].duty
                    dHi = Math.max(dLo, dHi)
                    d = Math.max(dLo, Math.min(dHi, v.duty))
                }
                pts[i] = {temp: t, duty: d}
                root.points = pts
                cv.requestPaint()
            } else {
                var hi = root.nearestIdx(mouse.x, mouse.y)
                if (hi !== root.hoverIdx) {
                    root.hoverIdx = hi
                    cv.requestPaint()
                }
            }
        }
        onReleased: {
            if (root.dragIdx >= 0) {
                root.dragIdx = -1
                root.curveEdited(root.points)
                cv.requestPaint()
            }
        }
        onExited: {
            if (root.dragIdx < 0 && root.hoverIdx >= 0) {
                root.hoverIdx = -1
                cv.requestPaint()
            }
        }
    }
}
