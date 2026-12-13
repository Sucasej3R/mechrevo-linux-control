import QtQuick

Rectangle {
    id: root
    property var theme
    property var items: []          // [{key: "...", label: "..."}, ...]
    property string currentKey: ""
    property bool compact: false
    signal picked(string key)

    implicitHeight: compact ? 30 : 34
    height: implicitHeight
    radius: compact ? 9 : 11
    color: theme.segBg
    border.width: 1
    border.color: theme.borderSubtle

    readonly property int currentIndex: {
        for (var i = 0; i < items.length; i++) {
            if (items[i].key === currentKey) return i
        }
        return 0
    }
    readonly property real cellW: items.length > 0 ? (width - 6) / items.length : 0

    // Animated sliding frosted pill indicator
    Rectangle {
        id: indicator
        visible: items.length > 0 && currentKey !== ""
        x: 3 + root.currentIndex * root.cellW
        y: 3
        width: Math.max(0, root.cellW)
        height: parent.height - 6
        radius: root.radius - 2.5
        color: theme.segActiveBg
        border.width: 1
        border.color: theme.segActiveBorder

        Behavior on x { NumberAnimation { duration: 220; easing.type: Easing.OutCubic } }
        Behavior on width { NumberAnimation { duration: 220; easing.type: Easing.OutCubic } }
    }

    Row {
        anchors.fill: parent
        anchors.margins: 3
        Repeater {
            model: root.items
            delegate: Item {
                width: root.cellW
                height: parent.height
                readonly property bool isAct: modelData.key === root.currentKey

                Text {
                    anchors.centerIn: parent
                    text: modelData.label
                    color: isAct ? theme.textPrimary : (ma.containsMouse ? theme.textSecondary : theme.textMuted)
                    font.pixelSize: root.compact ? 11 : 12
                    font.weight: isAct ? Font.DemiBold : Font.Medium
                    font.family: theme.fontFamily
                    Behavior on color { ColorAnimation { duration: 150 } }
                }

                MouseArea {
                    id: ma
                    anchors.fill: parent
                    hoverEnabled: true
                    cursorShape: Qt.PointingHandCursor
                    onClicked: {
                        if (modelData.key !== root.currentKey) {
                            root.currentKey = modelData.key
                            root.picked(modelData.key)
                        }
                    }
                }
            }
        }
    }
}
