import QtQuick

Item {
    id: root
    property var theme
    property bool checked: false
    property color accent: theme ? theme.accent : "#5657F5"
    signal toggled(bool value)

    implicitWidth: 42
    implicitHeight: 24
    width: implicitWidth
    height: implicitHeight

    Rectangle {
        anchors.fill: parent
        radius: height / 2
        color: root.checked ? root.accent : (theme ? theme.switchTrackOff : "#2F3340")
        border.width: 1
        border.color: root.checked ? Qt.lighter(root.accent, 1.15) : (theme ? theme.borderSubtle : "#3B4050")
        Behavior on color { ColorAnimation { duration: 180; easing.type: Easing.OutCubic } }

        Rectangle {
            width: parent.height - 6
            height: width
            radius: width / 2
            y: 3
            x: root.checked ? (parent.width - width - 3) : 3
            color: "#FFFFFF"
            Behavior on x { NumberAnimation { duration: 180; easing.type: Easing.OutBack; easing.overshoot: 0.6 } }
        }
    }

    MouseArea {
        anchors.fill: parent
        cursorShape: Qt.PointingHandCursor
        onClicked: {
            root.checked = !root.checked
            root.toggled(root.checked)
        }
    }
}
