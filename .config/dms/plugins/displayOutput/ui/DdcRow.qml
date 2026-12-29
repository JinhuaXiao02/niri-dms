import QtQuick
import qs.Common
import qs.Widgets
import qs.DCommon.Widgets
import "../js/Config.js" as Config

// One DDC/CI feature (brightness or contrast) as a slider. value -1 = not read yet.
SettingRow {
    id: root

    required property var mon
    required property string feature
    property int value: -1

    signal valueRequested(int value)

    label: Config.text.rows[feature] || feature

    DSlider {
        id: slider
        anchors.left: parent.left
        anchors.right: valueText.left
        anchors.rightMargin: Theme.spacingS
        anchors.verticalCenter: parent.verticalCenter
        showValue: false
        value: Math.max(0, root.value)
        enabled: root.value >= 0
        opacity: enabled ? 1 : 0.5
        onSliderValueChanged: v => root.valueRequested(v)
    }

    StyledText {
        id: valueText
        width: Theme.buttonHeightS
        anchors.right: parent.right
        anchors.verticalCenter: parent.verticalCenter
        horizontalAlignment: Text.AlignRight
        text: root.value >= 0 ? slider.value + "%" : "–"
        font.pixelSize: Theme.fontSizeSmall
        font.features: { "tnum": 1 }
        color: Theme.surfaceVariantText
    }
}
