import QtQuick

Rectangle {
    id: card
    property var theme
    property bool subtle: false
    property bool hoverable: false
    property bool hovered: false
    property color accentBorder: "transparent"
    property color tintColor: "transparent"

    radius: subtle ? 11 : 14
    color: {
        if (tintColor.a > 0) return tintColor
        if (subtle) return theme.surfaceSubtle
        return (hoverable && hovered) ? theme.surfaceCardHover : theme.surfaceCard
    }
    border.width: 1
    border.color: accentBorder.a > 0 ? accentBorder : (hoverable && hovered ? theme.borderHover : theme.borderSubtle)

    Behavior on color { ColorAnimation { duration: 180; easing.type: Easing.OutCubic } }
    Behavior on border.color { ColorAnimation { duration: 180; easing.type: Easing.OutCubic } }

    // Top-edge glass specular highlight
    Rectangle {
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.top: parent.top
        anchors.leftMargin: card.radius
        anchors.rightMargin: card.radius
        height: 1
        color: theme.specularTop
        visible: !subtle
    }
}
