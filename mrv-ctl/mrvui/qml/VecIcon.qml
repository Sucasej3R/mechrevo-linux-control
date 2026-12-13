import QtQuick

Canvas {
    id: icon
    property string name: "dashboard"
    property color color: "#CBD5E1"
    width: 16
    height: 16

    onNameChanged: requestPaint()
    onColorChanged: requestPaint()

    onPaint: {
        var ctx = getContext("2d")
        ctx.reset()
        ctx.strokeStyle = icon.color
        ctx.fillStyle = icon.color
        ctx.lineWidth = 1.5
        ctx.lineCap = "round"
        ctx.lineJoin = "round"
        var w = width, h = height

        if (name === "sun") {
            ctx.beginPath(); ctx.arc(w/2, h/2, 3.2, 0, Math.PI*2); ctx.stroke()
            for (var i = 0; i < 8; i++) {
                var a = i * Math.PI / 4
                ctx.beginPath()
                ctx.moveTo(w/2 + Math.cos(a)*5.2, h/2 + Math.sin(a)*5.2)
                ctx.lineTo(w/2 + Math.cos(a)*6.8, h/2 + Math.sin(a)*6.8)
                ctx.stroke()
            }
        } else if (name === "moon") {
            ctx.beginPath()
            ctx.arc(w/2 + 0.5, h/2, 5.6, 0.35 * Math.PI, 1.75 * Math.PI)
            ctx.arc(w/2 + 3.2, h/2 - 1.5, 4.4, 1.55 * Math.PI, 0.55 * Math.PI, true)
            ctx.closePath()
            ctx.stroke()
        } else if (name === "fan") {
            ctx.beginPath(); ctx.arc(w/2, h/2, 6.0, 0, Math.PI*2); ctx.stroke()
            ctx.beginPath(); ctx.arc(w/2, h/2, 1.5, 0, Math.PI*2); ctx.fill()
            for (var b = 0; b < 3; b++) {
                var ang = b * (Math.PI * 2 / 3) - Math.PI / 2
                ctx.beginPath()
                ctx.moveTo(w/2 + Math.cos(ang)*1.8, h/2 + Math.sin(ang)*1.8)
                ctx.lineTo(w/2 + Math.cos(ang+0.35)*5.4, h/2 + Math.sin(ang+0.35)*5.4)
                ctx.stroke()
            }
        } else if (name === "capsule") {
            ctx.beginPath()
            ctx.roundedRect(2, 4.5, 12, 7, 3.5, 3.5)
            ctx.stroke()
            ctx.beginPath(); ctx.arc(5.5, 8, 1.6, 0, Math.PI*2); ctx.fill()
        } else if (name === "min") {
            ctx.beginPath(); ctx.moveTo(3.5, h/2); ctx.lineTo(w-3.5, h/2); ctx.stroke()
        } else if (name === "close") {
            ctx.beginPath(); ctx.moveTo(4, 4); ctx.lineTo(w-4, h-4); ctx.moveTo(w-4, 4); ctx.lineTo(4, h-4); ctx.stroke()
        } else if (name === "bolt") {
            ctx.beginPath()
            ctx.moveTo(9.5, 1.8); ctx.lineTo(4.2, 8.8); ctx.lineTo(8.2, 8.8); ctx.lineTo(6.5, 14.2); ctx.lineTo(11.8, 7.2); ctx.lineTo(7.8, 7.2)
            ctx.closePath(); ctx.stroke()
        }
    }
}
