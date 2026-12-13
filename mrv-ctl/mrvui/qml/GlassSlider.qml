import QtQuick
import QtQuick.Controls.Basic

Item {
    id: root
    property var theme
    property string label: ""
    property string unit: ""
    property real from: 0
    property real to: 100
    property real value: 50
    property real stepSize: 1
    property color accent: theme ? theme.accent : "#5657F5"
    property bool liveDragging: sl.pressed
    signal movedValue(real v)
    signal committed(real v)

    implicitHeight: 46

    Row {
        id: hdr
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.top: parent.top
        height: 20

        Text {
            text: root.label
            color: theme.textMuted
            font.pixelSize: 12
            font.family: theme.fontFamily
            width: parent.width - valText.implicitWidth - 8
            elide: Text.ElideRight
            anchors.verticalCenter: parent.verticalCenter
        }
        Text {
            id: valText
            text: Math.round(sl.value) + (root.unit ? " " + root.unit : "")
            color: theme.textPrimary
            font.pixelSize: 12
            font.weight: Font.DemiBold
            font.family: theme.fontFamily
            anchors.verticalCenter: parent.verticalCenter
        }
    }

    Slider {
        id: sl
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.top: hdr.bottom
        anchors.topMargin: 4
        height: 22
        from: root.from
        to: root.to
        stepSize: root.stepSize
        snapMode: Slider.SnapAlways
        value: root.value
        wheelEnabled: false

        onMoved: {
            root.value = sl.value
            root.movedValue(sl.value)
            if (!sl.pressed) {
                commitTimer.restart()
            }
        }
        onPressedChanged: {
            if (!pressed) {
                commitTimer.stop()
                root.committed(sl.value)
            }
        }

        background: Rectangle {
            x: sl.leftPadding
            y: sl.topPadding + sl.availableHeight / 2 - height / 2
            width: sl.availableWidth
            height: 5
            radius: 2.5
            color: theme.sliderTrack

            Rectangle {
                width: sl.visualPosition * parent.width
                height: parent.height
                radius: 2.5
                gradient: Gradient {
                    orientation: Gradient.Horizontal
                    GradientStop { position: 0.0; color: root.accent }
                    GradientStop { position: 1.0; color: Qt.lighter(root.accent, 1.25) }
                }
            }
        }

        handle: Rectangle {
            x: sl.leftPadding + sl.visualPosition * (sl.availableWidth - width)
            y: sl.topPadding + sl.availableHeight / 2 - height / 2
            width: sl.pressed ? 17 : 15
            height: width
            radius: width / 2
            color: "#FFFFFF"
            border.width: 2.2
            border.color: root.accent
            Behavior on width { NumberAnimation { duration: 110 } }
        }
    }

    Timer {
        id: commitTimer
        interval: 220
        repeat: false
        onTriggered: root.committed(sl.value)
    }
}
