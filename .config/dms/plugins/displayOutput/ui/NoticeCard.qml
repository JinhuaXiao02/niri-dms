import QtQuick
import qs.Common
import qs.Widgets
import qs.DCommon.Widgets
import "../js/Config.js" as Config

// One notification: accent icon, app caption, title, detail line and a thin
// countdown bar. Hover pauses the countdown; click dismisses.
Rectangle {
    id: root

    required property var notice      // { id, kind, title, body }
    signal dismissed(int id)

    readonly property var style: ({
            success: { icon: "check_circle", color: Theme.success },
            info: { icon: "info", color: Theme.primary },
            warning: { icon: "warning", color: Theme.warning },
            error: { icon: "error", color: Theme.error },
            connected: { icon: "add_to_queue", color: Theme.success },
            disconnected: { icon: "remove_from_queue", color: Theme.surfaceVariantText }
        })[notice.kind] || { icon: "info", color: Theme.primary }

    width: Config.notice.width
    implicitHeight: content.implicitHeight + Theme.spacingM * 2 + 3
    radius: Theme.cornerRadius
    color: Theme.surfaceContainer
    border.width: 1
    border.color: Theme.outlineVariant
    clip: true

    // Slide in from the right.
    opacity: 0
    transform: Translate { id: shift; x: Theme.spacingXL }
    Component.onCompleted: enter.start()
    ParallelAnimation {
        id: enter
        NumberAnimation { target: root; property: "opacity"; to: 1; duration: Theme.mediumDuration; easing.type: Easing.OutCubic }
        NumberAnimation { target: shift; property: "x"; to: 0; duration: Theme.mediumDuration; easing.type: Easing.OutCubic }
    }

    Row {
        id: content
        x: Theme.spacingM
        y: Theme.spacingM
        width: root.width - Theme.spacingM * 2
        spacing: Theme.spacingM

        Rectangle {
            width: Theme.iconSize + Theme.spacingM
            height: width
            radius: width / 2
            color: Qt.rgba(root.style.color.r, root.style.color.g, root.style.color.b, 0.14)

            DIcon {
                anchors.centerIn: parent
                name: root.style.icon
                size: Theme.iconSizeMedium
                color: root.style.color
            }
        }

        Column {
            width: content.width - 36 - content.spacing - closeBtn.width
            spacing: Theme.spacingXXS

            StyledText {
                text: Config.text.title
                font.pixelSize: Theme.fontSizeSmall - 2
                font.weight: Font.Medium
                font.letterSpacing: 0.4
                color: Theme.surfaceVariantText
            }
            StyledText {
                width: parent.width
                text: root.notice.title
                font.pixelSize: Theme.fontSizeMedium
                font.weight: Font.Medium
                color: Theme.surfaceText
                elide: Text.ElideRight
                wrapMode: Text.NoWrap
                maximumLineCount: 1
            }
            StyledText {
                width: parent.width
                visible: text.length > 0
                text: root.notice.body || ""
                font.pixelSize: Theme.fontSizeSmall
                color: Theme.surfaceVariantText
                wrapMode: Text.Wrap
                maximumLineCount: 2
                elide: Text.ElideRight
            }
        }

        DActionButton {
            id: closeBtn
            iconName: "close"
            iconSize: 16
            iconColor: area.containsMouse ? Theme.surfaceText : Theme.surfaceVariantText
            tooltipText: Config.text.close
            onClicked: root.dismissed(root.notice.id)
        }
    }

    // Countdown bar.
    Rectangle {
        id: bar
        anchors.left: parent.left
        anchors.bottom: parent.bottom
        height: Theme.spacingXXS
        width: root.width
        color: root.style.color
        opacity: 0.7
    }
    NumberAnimation {
        id: countdown
        target: bar
        property: "width"
        from: root.width
        to: 0
        duration: root.notice.kind === "error" ? Config.notice.errorTimeoutMs : Config.notice.timeoutMs
        running: true
        paused: area.containsMouse
        onFinished: root.dismissed(root.notice.id)
    }

    // Whole-card hover: pauses the countdown while the pointer is over the card
    // (including the close button) and resumes it when the pointer leaves.
    MouseArea {
        id: area
        z: -1
        anchors.fill: parent
        hoverEnabled: true
        cursorShape: Qt.PointingHandCursor
        onClicked: root.dismissed(root.notice.id)
    }
}
