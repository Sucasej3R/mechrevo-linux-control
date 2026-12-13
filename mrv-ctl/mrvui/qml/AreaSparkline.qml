import QtQuick

Canvas {
    id: spark
    property var theme
    property var points: []
    property color accent: "#58B1F4"
    property real maxVal: 120

    height: 44
    onPointsChanged: requestPaint()
    onAccentChanged: requestPaint()
    onWidthChanged: requestPaint()

    Connections {
        target: theme
        function onDarkChanged() { spark.requestPaint() }
    }

    onPaint: {
        var ctx = getContext("2d")
        ctx.reset()
        var w = width, h = height
        if (w <= 4 || h <= 4) return

        // Subtle sunken glass strip
        ctx.fillStyle = theme.surfaceSubtle
        ctx.beginPath()
        ctx.roundedRect(0.5, 0.5, w - 1, h - 1, 8, 8)
        ctx.fill()

        var data = spark.points || []
        if (data.length < 2) return

        var mx = Math.max(spark.maxVal, 10)
        for (var i = 0; i < data.length; i++) {
            if (data[i] * 1.15 > mx) mx = data[i] * 1.15
        }

        var pad = 6
        var coords = []
        for (var j = 0; j < data.length; j++) {
            var x = pad + (w - pad * 2) * (j / Math.max(1, data.length - 1))
            var y = h - pad - (h - pad * 2) * Math.max(0, Math.min(1, data[j] / mx))
            coords.push({x: x, y: y})
        }

        // Smooth area fill
        ctx.beginPath()
        ctx.moveTo(coords[0].x, coords[0].y)
        for (var k = 1; k < coords.length; k++) {
            var cx = (coords[k - 1].x + coords[k].x) / 2
            ctx.quadraticCurveTo(coords[k - 1].x, coords[k - 1].y, cx, (coords[k - 1].y + coords[k].y) / 2)
        }
        var last = coords[coords.length - 1]
        ctx.lineTo(last.x, last.y)

        ctx.strokeStyle = spark.accent
        ctx.lineWidth = 1.8
        ctx.stroke()

        ctx.lineTo(last.x, h - pad)
        ctx.lineTo(coords[0].x, h - pad)
        ctx.closePath()

        var grad = ctx.createLinearGradient(0, 0, 0, h)
        grad.addColorStop(0.0, theme.alpha(spark.accent, theme.dark ? 0.34 : 0.24))
        grad.addColorStop(1.0, theme.alpha(spark.accent, 0.01))
        ctx.fillStyle = grad
        ctx.fill()
    }
}
