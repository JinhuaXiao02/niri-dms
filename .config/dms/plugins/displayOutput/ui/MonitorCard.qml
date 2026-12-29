import QtQuick
import qs.Common
import "../js/Config.js" as Config

// One monitor. Rows come from Config.ui.cardRows; each row only emits requests,
// which this card forwards to `service`.
Rectangle {
    id: root

    required property var mon
    required property var service
    property var tracker: null

    readonly property bool isMirror: mon.mirrorOf !== ""
    readonly property var mirrorSources: service.mirrorSources(mon.name)
    readonly property bool hasDdc: mon.ddcBus >= 0 && service.ddcEnabled()
    // Built-in panel: backlight through DMS. External: DDC/CI. Both follow the
    // "Brightness & DDC/CI controls" setting.
    readonly property bool hasBacklight: mon.internal && service.ddcEnabled() && service.backlightDevice() !== ""
    function ddcHas(key) {
        return hasDdc && service.ddcSupports(mon.name, key);
    }

    // Row name -> [component, shown?]. Add a row here and list it in Config.ui.cardRows.
    readonly property var rowTable: ({
            mode: [modeRow, mon.enabled && mon.modes.length > 0],
            scale: [scaleRow, mon.enabled && !isMirror],
            mirror: [mirrorRow, mon.enabled && (mirrorSources.length > 0 || isMirror)],
            rotation: [rotationRow, mon.enabled && !isMirror],
            brightness: [brightnessRow, mon.enabled && (hasBacklight || ddcHas("brightness"))],
            contrast: [contrastRow, mon.enabled && ddcHas("contrast")]
        })
    readonly property bool hasRows: Config.ui.cardRows.some(r => rowTable[r] && rowTable[r][1])

    implicitHeight: body.implicitHeight + Theme.spacingM * 2
    radius: Theme.cornerRadius
    color: Theme.surfaceContainerHigh

    Column {
        id: body
        x: Theme.spacingM
        y: Theme.spacingM
        width: root.width - Theme.spacingM * 2
        spacing: Theme.spacingS

        CardHeader {
            width: parent.width
            mon: root.mon
            canDisable: root.service.activeCount > 1
            onPowerRequested: on => root.service.setEnabled(root.mon.name, on)
        }

        Rectangle {
            visible: root.hasRows
            width: parent.width
            height: 1
            color: Theme.outlineVariant
            opacity: 0.5
        }

        Repeater {
            model: Config.ui.cardRows
            delegate: Loader {
                required property string modelData
                readonly property var entry: root.rowTable[modelData]
                width: body.width
                active: entry !== undefined && entry[1]
                visible: active
                sourceComponent: entry ? entry[0] : null
            }
        }
    }

    Component {
        id: modeRow
        ModeRow {
            mon: root.mon
            tracker: root.tracker
            onResolutionRequested: (w, h) => root.service.setResolution(root.mon.name, w, h)
            onModeRequested: (w, h, r) => root.service.setMode(root.mon.name, w, h, r)
        }
    }

    Component {
        id: scaleRow
        ScaleRow {
            mon: root.mon
            onStepRequested: dir => root.service.stepScale(root.mon.name, dir)
        }
    }

    Component {
        id: mirrorRow
        MirrorRow {
            mon: root.mon
            tracker: root.tracker
            sources: root.mirrorSources
            onMirrorRequested: src => root.service.setMirror(root.mon.name, src)
        }
    }

    Component {
        id: rotationRow
        RotationRow {
            mon: root.mon
            tracker: root.tracker
            onTransformRequested: t => root.service.setTransform(root.mon.name, t)
        }
    }

    Component {
        id: brightnessRow
        DdcRow {
            mon: root.mon
            feature: "brightness"
            value: root.hasBacklight ? root.service.backlightValue() : root.service.ddcValue(root.mon.name, "brightness")
            onValueRequested: v => root.hasBacklight ? root.service.setBacklight(v) : root.service.setDdc(root.mon.name, "brightness", v)
        }
    }


    Component {
        id: contrastRow
        DdcRow {
            mon: root.mon
            feature: "contrast"
            value: root.service.ddcValue(root.mon.name, "contrast")
            onValueRequested: v => root.service.setDdc(root.mon.name, "contrast", v)
        }
    }
}
