import QtQuick
import qs.Common
import qs.Widgets
import "../js/Config.js" as Config

// Label on the left, control on the right. Children go into the control slot
// and should fill its width (anchors.left/right or width: parent.width).
Item {
    id: root

    property string label: ""
    default property alias content: slot.data

    implicitHeight: Config.ui.rowHeight

    StyledText {
        id: labelText
        width: Config.ui.labelWidth
        anchors.left: parent.left
        anchors.verticalCenter: parent.verticalCenter
        text: root.label
        font.pixelSize: Theme.fontSizeSmall
        color: Theme.surfaceVariantText
        elide: Text.ElideRight
    }

    Item {
        id: slot
        anchors.left: labelText.right
        anchors.right: parent.right
        anchors.top: parent.top
        anchors.bottom: parent.bottom
    }
}
