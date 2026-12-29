import QtQuick
import qs.Common
import qs.Widgets
import qs.DCommon.Widgets
import "../js/Config.js" as Config
import "../js/Layout.js" as Layout

// Drag-to-arrange canvas for lit, unmirrored outputs. On release the dragged
// output snaps to the nearest free edge of another one and the new positions
// are sent to the service.
Rectangle {
    id: root

    required property var monitors
    required property var service

    readonly property var shown: monitors.filter(m => m.enabled && !m.mirrorOf)
    readonly property var rects: {
        const r = {};
        for (const m of shown) {
            const s = Layout.size(m);
            r[m.name] = { x: m.x, y: m.y, w: s.w, h: s.h };
        }
        return r;
    }
    readonly property var bounds: {
        let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
        for (const n in rects) {
            const r = rects[n];
            x0 = Math.min(x0, r.x); y0 = Math.min(y0, r.y);
            x1 = Math.max(x1, r.x + r.w); y1 = Math.max(y1, r.y + r.h);
        }
        return { x: x0, y: y0, w: Math.max(1, x1 - x0), h: Math.max(1, y1 - y0) };
    }
    readonly property real pad: 14
    // Leave room around the layout so an output can be dropped on any side.
    readonly property real k: Math.min((canvas.width - pad * 2) / (bounds.w * 1.35), (canvas.height - pad * 2) / (bounds.h * 1.35))
    readonly property real offX: (canvas.width - bounds.w * k) / 2
    readonly property real offY: (canvas.height - bounds.h * k) / 2

    implicitHeight: header.height + canvas.height + Theme.spacingM * 2 + Theme.spacingS
    radius: Theme.cornerRadius
    color: Theme.surfaceContainerHigh

    Item {
        id: header
        x: Theme.spacingM
        y: Theme.spacingM
        width: root.width - Theme.spacingM * 2
        height: Theme.iconSize

        StyledText {
            anchors.verticalCenter: parent.verticalCenter
            text: Config.text.arrangement
            font.pixelSize: Theme.fontSizeSmall
            font.weight: Font.Medium
            color: Theme.surfaceText
        }
        Row {
            anchors.right: parent.right
            anchors.verticalCenter: parent.verticalCenter
            spacing: Theme.spacingXS

            Pill {
                icon: "visibility"
                label: Config.text.identify
                onClicked: root.service.identify()
            }
        }
    }

    component Pill: Rectangle {
        id: pill
        property string icon
        property string label
        signal clicked

        height: Theme.iconSize
        width: pillRow.implicitWidth + (label ? 16 : 10)
        radius: height / 2
        color: pillArea.containsMouse ? Theme.surfaceContainerHighest : "transparent"
        border.width: 1
        border.color: Theme.outlineVariant

        Row {
            id: pillRow
            anchors.centerIn: parent
            spacing: Theme.spacingXS
            DIcon {
                anchors.verticalCenter: parent.verticalCenter
                name: pill.icon
                size: Theme.fontSizeMedium
                color: Theme.surfaceText
            }
            StyledText {
                visible: pill.label !== ""
                anchors.verticalCenter: parent.verticalCenter
                text: pill.label
                font.pixelSize: Theme.fontSizeSmall - 1
                color: Theme.surfaceText
            }
        }
        MouseArea {
            id: pillArea
            anchors.fill: parent
            hoverEnabled: true
            cursorShape: Qt.PointingHandCursor
            onClicked: pill.clicked()
        }
    }

    Rectangle {
        id: canvas
        x: Theme.spacingM
        anchors.top: header.bottom
        anchors.topMargin: Theme.spacingS
        width: root.width - Theme.spacingM * 2
        height: Config.ui.arrangementHeight
        radius: Theme.cornerRadius - 4
        color: Theme.surfaceContainer
        clip: true

        StyledText {
            anchors.left: parent.left
            anchors.bottom: parent.bottom
            anchors.margins: Theme.spacingXS
            text: Config.text.arrangementHint
            font.pixelSize: Theme.fontSizeSmall - 2
            color: Theme.surfaceVariantText
            opacity: 0.8
        }

        Repeater {
            model: root.shown
            delegate: Rectangle {
                id: tile
                required property var modelData
                required property int index
                readonly property var r: root.rects[modelData.name] || ({ x: 0, y: 0, w: 1, h: 1 })
                readonly property real homeX: root.offX + (r.x - root.bounds.x) * root.k
                readonly property real homeY: root.offY + (r.y - root.bounds.y) * root.k

                x: homeX
                y: homeY
                width: r.w * root.k - 3
                height: r.h * root.k - 3
                radius: Theme.cornerRadiusXS
                color: drag.active ? Qt.rgba(Theme.primary.r, Theme.primary.g, Theme.primary.b, 0.22) : Theme.surfaceContainerHighest
                border.width: drag.active || drag.containsMouse ? 2 : 1
                border.color: drag.active || drag.containsMouse ? Theme.primary : Theme.outlineVariant
                z: drag.active ? 2 : 1

                Column {
                    anchors.centerIn: parent
                    spacing: 0
                    StyledText {
                        anchors.horizontalCenter: parent.horizontalCenter
                        text: (tile.index + 1) + "  " + tile.modelData.name
                        font.pixelSize: Theme.fontSizeSmall - 1
                        font.weight: Font.Medium
                        color: Theme.surfaceText
                    }
                    StyledText {
                        anchors.horizontalCenter: parent.horizontalCenter
                        text: tile.modelData.width + "×" + tile.modelData.height
                        font.pixelSize: Theme.fontSizeSmall - 3
                        color: Theme.surfaceVariantText
                    }
                }

                MouseArea {
                    id: drag
                    anchors.fill: parent
                    hoverEnabled: true
                    enabled: root.shown.length > 1
                    cursorShape: pressed ? Qt.ClosedHandCursor : Qt.OpenHandCursor
                    drag.target: tile
                    drag.threshold: 2
                    onReleased: {
                        const lx = Math.round((tile.x - root.offX) / root.k + root.bounds.x);
                        const ly = Math.round((tile.y - root.offY) / root.k + root.bounds.y);
                        const pos = Layout.snap(root.rects, tile.modelData.name, lx, ly);
                        tile.x = Qt.binding(() => tile.homeX);
                        tile.y = Qt.binding(() => tile.homeY);
                        root.service.setPositions(pos);
                    }
                }
            }
        }
    }
}
