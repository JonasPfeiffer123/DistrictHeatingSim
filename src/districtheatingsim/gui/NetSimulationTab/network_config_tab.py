"""Network Configuration Tab Module
================================

Tab for network configuration parameters in district heating systems.

:author: M.Eng. Jonas Pfeiffer
"""

import pandapipes as pp
from PySide6.QtWidgets import QCheckBox, QComboBox, QGroupBox, QHBoxLayout, QLabel, QLineEdit, QVBoxLayout, QWidget

from districtheatingsim.gui.utilities import NoScrollComboBox
from districtheatingsim.net_simulation_pandapipes.pipe_std_types import (
    ISOPLUS_GRADE_LABELS,
    group_isoplus_by_grade,
    isoplus_std_type_names,
    parse_isoplus_std_type,
)


class NetworkConfigTab(QWidget):
    """
    Widget for configuring district heating network parameters.
    """

    def __init__(self, dialog_config, parent=None):
        """
        Initialize network configuration tab.

        :param dialog_config: Configuration data.
        :type dialog_config: dict
        :param parent: Parent widget.
        :type parent: QWidget
        """
        super().__init__(parent)
        self.dialog_config = dialog_config
        self.parent = parent
        self.initUI()

    def initUI(self):
        """
        Initialize user interface components.
        """
        layout = QVBoxLayout(self)

        netConfigGroup = QGroupBox("Netzkonfiguration")
        netConfigGroup.setStyleSheet("QGroupBox { font-size: 11pt; font-weight: bold; }")
        netConfigLayout = QVBoxLayout()
        netConfigLayout.addLayout(self.createNetconfigurationControlInput())
        netConfigGroup.setLayout(netConfigLayout)
        layout.addWidget(netConfigGroup)

        tempConfigGroup = QGroupBox("Vorlauftemperatur- und Druckregelung")
        tempConfigGroup.setStyleSheet("QGroupBox { font-size: 11pt; font-weight: bold; }")
        tempConfigLayout = QVBoxLayout()
        tempConfigLayout.addLayout(self.createTemperatureControlInput())
        tempConfigLayout.addLayout(self.createNetParameterInputs())
        tempConfigGroup.setLayout(tempConfigLayout)
        layout.addWidget(tempConfigGroup)

        heatConsumerConfigGroup = QGroupBox("Einstellungen für Wärmeabnehmer")
        heatConsumerConfigGroup.setStyleSheet("QGroupBox { font-size: 11pt; font-weight: bold; }")
        heatConsumerConfigLayout = QVBoxLayout()
        heatConsumerConfigLayout.addLayout(self.createSupplyTemperatureCheckbox())
        heatConsumerConfigLayout.addLayout(self.createReturnTemperatureCheckbox())
        heatConsumerConfigLayout.addLayout(self.createHeatConsumerParameterInputs())
        heatConsumerConfigLayout.addLayout(self.createBuildingTemperatureCheckbox())
        heatConsumerConfigGroup.setLayout(heatConsumerConfigLayout)
        layout.addWidget(heatConsumerConfigGroup)

        pipetypeConfigGroup = QGroupBox("Rohrtyp zur Initialisierung des Netzes")
        pipetypeConfigGroup.setStyleSheet("QGroupBox { font-size: 11pt; font-weight: bold; }")
        pipetypeConfigLayout = QVBoxLayout()
        pipetypeConfigLayout.addLayout(self.createinitialpipetypeInput())
        pipetypeConfigGroup.setLayout(pipetypeConfigLayout)
        layout.addWidget(pipetypeConfigGroup)

        # Update der Sichtbarkeit
        self.updateInputFieldsVisibility()

    def createNetconfigurationControlInput(self):
        """
        Create network configuration selection input.

        :return: Layout containing configuration controls.
        :rtype: QVBoxLayout
        """
        layout = QVBoxLayout()
        layout.addWidget(QLabel("Netzkonfiguration:"))
        self.netconfigurationControlInput = QComboBox(self)
        self.netconfigurationControlInput.addItems(self.dialog_config["netconfiguration"])
        layout.addWidget(self.netconfigurationControlInput)
        self.netconfigurationControlInput.currentIndexChanged.connect(self.updateInputFieldsVisibility)
        return layout

    def createTemperatureControlInput(self):
        """
        Create temperature control selection input.

        :return: Layout containing temperature controls.
        :rtype: QVBoxLayout
        """
        layout = QVBoxLayout()
        self.supplyTemperatureControlInput = QComboBox(self)
        self.supplyTemperatureControlInput.addItems(self.dialog_config["supply_temperature_control"])
        layout.addWidget(QLabel("Vorlauftemperatur-Regelung:"))
        layout.addWidget(self.supplyTemperatureControlInput)
        self.supplyTemperatureControlInput.currentIndexChanged.connect(self.updateInputFieldsVisibility)
        return layout

    def createSupplyTemperatureCheckbox(self):
        """
        Create supply temperature configuration checkbox.

        :return: Layout containing supply temperature checkbox.
        :rtype: QVBoxLayout
        """
        layout = QVBoxLayout()
        layout.addWidget(QLabel("Temperaturregelung HAST:"))

        self.minSupplyTempCheckbox = QCheckBox("Mindestvorlauftemperatur für die Gebäude berücksichtigen.")
        self.minSupplyTempCheckbox.setToolTip(
            """Aktivieren Sie diese Option, um eine Mindestvorlauftemperatur für alle Gebäude festzulegen.\nDas können beispielsweise 60 °C sein um die Warmwasserbereitung zu gewährleisten.\nÜber die Temperaturdifferenz zwischen HAST und Netz ergibt sich dann eine Mindestvorlauftemperatur welche in der Simulation erreicht werden muss.\nWenn nicht definiert, wird keine Mindesttemperatur berücksichtigt."""
        )
        layout.addWidget(self.minSupplyTempCheckbox)
        self.minSupplyTempCheckbox.stateChanged.connect(self.updateInputFieldsVisibility)
        return layout

    def createReturnTemperatureCheckbox(self):
        """
        Create return temperature configuration checkbox.

        :return: Layout containing return temperature checkbox.
        :rtype: QVBoxLayout
        """
        layout = QVBoxLayout()
        self.returnTempCheckbox = QCheckBox("Rücklauftemperatur für alle HA-Stationen festlegen.")
        self.returnTempCheckbox.setToolTip(
            """Aktivieren Sie diese Option, um die Rücklauftemperatur für alle HA-Stationen zentral festzulegen.\nStandardmäßig erfolgt die Berechung der Rücklauftemperaturen der HA-Station aus den Rücklauftemperaturen der Gebäude sowie der vorgegebenen Temperaturdifferenz zwischen Netz und HAST."""
        )
        layout.addWidget(self.returnTempCheckbox)
        self.returnTempCheckbox.stateChanged.connect(self.updateInputFieldsVisibility)
        return layout

    def createBuildingTemperatureCheckbox(self):
        """
        Create building temperature configuration checkbox.

        :return: Layout containing building temperature checkbox.
        :rtype: QVBoxLayout
        """
        layout = QVBoxLayout()
        self.buildingTempCheckbox = QCheckBox("Gebäudeheizungstemperaturen im zeitlichen Verlauf berücksichtigen.")
        self.buildingTempCheckbox.setToolTip(
            """Aktivieren Sie diese Option, um die Vor- und Rücklauftemperaturen in den Gebäuden mittels Temperaturregelung entsprechend der definierten Temperaturen und der Steigung in Abhängigkeit der Außentemperatur zu berechnen.\nIst eine Mindestvorlauftemperatur vorgegeben wird diese berücksichtigt.\nDie vorgabe einer zentralen Rücklauftemperatur ergibt nur bei einem kalten Netz Sinn."""
        )
        layout.addWidget(self.buildingTempCheckbox)
        self.buildingTempCheckbox.stateChanged.connect(self.updateInputFieldsVisibility)
        return layout

    def createNetParameterInputs(self):
        """
        Create network parameter input fields.

        :return: Layout containing parameter inputs.
        :rtype: QVBoxLayout
        """
        layout = QVBoxLayout()
        self.parameter_rows_net = []

        # Hole die aktuelle Netzkonfiguration aus dem Dialog (oder nimm die erste als Fallback)
        netconfig = (
            self.netconfigurationControlInput.currentText()
            if hasattr(self, "netconfigurationControlInput")
            else self.dialog_config["netconfiguration"][0]
        )
        std = self.dialog_config["standardwerte"][netconfig]

        self.max_supply_temp_row = self.createParameterRow(
            "Maximale Vorlauftemperatur Heizzentrale in °C:", str(std["max_supply_temp"])
        )
        self.parameter_rows_net.append(self.max_supply_temp_row)
        layout.addLayout(self.max_supply_temp_row)

        self.min_supply_temp_row = self.createParameterRow(
            "Minimale Vorlauftemperatur Heizzentrale in °C:", str(std["min_supply_temp"])
        )
        self.parameter_rows_net.append(self.min_supply_temp_row)
        layout.addLayout(self.min_supply_temp_row)

        self.max_air_temp_row = self.createParameterRow(
            "Obere Grenze der Lufttemperatur in °C:", str(std["max_air_temp"])
        )
        self.parameter_rows_net.append(self.max_air_temp_row)
        layout.addLayout(self.max_air_temp_row)

        self.min_air_temp_row = self.createParameterRow(
            "Untere Grenze der Lufttemperatur in °C:", str(std["min_air_temp"])
        )
        self.parameter_rows_net.append(self.min_air_temp_row)
        layout.addLayout(self.min_air_temp_row)

        layout.addWidget(QLabel("Druckregelung Heizzentrale:"))

        self.flow_pressure_row = self.createParameterRow("Vorlaufdruck in bar:", str(std["flow_pressure"]))
        self.parameter_rows_net.append(self.flow_pressure_row)
        layout.addLayout(self.flow_pressure_row)

        self.lift_pressure_row = self.createParameterRow(
            "Druckdifferenz Vorlauf/Rücklauf in bar (Startwert):", str(std["lift_pressure"])
        )
        self.parameter_rows_net.append(self.lift_pressure_row)
        layout.addLayout(self.lift_pressure_row)

        return layout

    def createHeatConsumerParameterInputs(self):
        """
        Create heat consumer parameter input fields.

        :return: Layout containing heat consumer inputs.
        :rtype: QVBoxLayout
        """
        layout = QVBoxLayout()
        self.parameter_rows_heat_consumer = []

        # Hole die aktuelle Netzkonfiguration aus dem Dialog (oder nimm die erste als Fallback)
        netconfig = (
            self.netconfigurationControlInput.currentText()
            if hasattr(self, "netconfigurationControlInput")
            else self.dialog_config["netconfiguration"][0]
        )
        std = self.dialog_config["standardwerte"][netconfig]

        self.min_supply_temperature_building_row = self.createParameterRow(
            "Minimale Vorlauftemperatur Gebäude in °C:", str(std["min_supply_temp_building"])
        )
        self.parameter_rows_heat_consumer.append(self.min_supply_temperature_building_row)
        layout.addLayout(self.min_supply_temperature_building_row)

        self.return_temp_row = self.createParameterRow("Soll-Rücklauftemperatur HAST in °C:", str(std["return_temp"]))
        self.parameter_rows_heat_consumer.append(self.return_temp_row)
        layout.addLayout(self.return_temp_row)

        self.dT_RL_row = self.createParameterRow("Temperaturdifferenz Netz/HAST in K:", str(std["dT_RL"]))
        self.parameter_rows_heat_consumer.append(self.dT_RL_row)
        layout.addLayout(self.dT_RL_row)

        return layout

    def createParameterRow(self, label_text, default_text):
        """
        Create a parameter input row with label and text field.

        :param label_text: Label text.
        :type label_text: str
        :param default_text: Default input value.
        :type default_text: str
        :return: Layout containing label and input field.
        :rtype: QHBoxLayout
        """
        row_layout = QHBoxLayout()
        label = QLabel(label_text)
        line_edit = QLineEdit(default_text)
        row_layout.addWidget(label)
        row_layout.addWidget(line_edit)
        return row_layout

    def createinitialpipetypeInput(self):
        """
        Create the cascading pipe-type selection (insulation grade → nominal width).

        The ISOPLUS grades (Dämmstärke) share identical bores, so the user first picks
        a grade and then a diameter *within* that grade; the optimizer keeps the grade
        fixed. Use :meth:`selected_pipe_type` to read the full std-type name.

        :return: Layout containing the grade + diameter selectors.
        :rtype: QVBoxLayout
        """
        layout = QVBoxLayout()

        std_types = pp.std_types.available_std_types(pp.create_empty_network(fluid="water"), "pipe")
        # {grade: [(dn, std_type_name), …]} — only ISOPLUS pipes are relevant for DH.
        self._pipe_groups = group_isoplus_by_grade(isoplus_std_type_names(std_types))

        # Insulation-grade selector (Dämmstärke); userData is the raw grade key.
        layout.addWidget(QLabel("Dämmstärke:"))
        self.pipeGradeInput = NoScrollComboBox(self)
        for grade in self._pipe_groups:
            self.pipeGradeInput.addItem(ISOPLUS_GRADE_LABELS.get(grade, grade), userData=grade)
        layout.addWidget(self.pipeGradeInput)

        # Nominal-width selector, repopulated from the chosen grade; userData is the
        # full std-type name (what selected_pipe_type returns).
        layout.addWidget(QLabel("Nennweite:"))
        self.initialpipetypeInput = NoScrollComboBox(self)
        layout.addWidget(self.initialpipetypeInput)

        self.pipeGradeInput.currentIndexChanged.connect(self._on_pipe_grade_changed)

        # Default (e.g. ISOPLUS_DRE100_2x): pre-select its grade and nominal width.
        netconfig = (
            self.netconfigurationControlInput.currentText()
            if hasattr(self, "netconfigurationControlInput")
            else self.dialog_config["netconfiguration"][0]
        )
        std = self.dialog_config["standardwerte"][netconfig]
        self._select_default_pipe_type(std["default_pipe_type"])

        return layout

    def _on_pipe_grade_changed(self, *_):
        """Repopulate the nominal-width combo for the currently selected grade."""
        grade = self.pipeGradeInput.currentData()
        self.initialpipetypeInput.clear()
        for dn, name in self._pipe_groups.get(grade, []):
            self.initialpipetypeInput.addItem(f"DN {dn}", userData=name)

    def _select_default_pipe_type(self, default_pipe_type):
        """Select *default_pipe_type* across the grade + nominal-width combos."""
        parsed = parse_isoplus_std_type(default_pipe_type)
        if parsed is not None:
            grade_idx = self.pipeGradeInput.findData(parsed[1])
            if grade_idx >= 0:
                self.pipeGradeInput.setCurrentIndex(grade_idx)
        # Ensure the width combo is populated even when the grade index did not change.
        self._on_pipe_grade_changed()
        dim_idx = self.initialpipetypeInput.findData(default_pipe_type)
        if dim_idx >= 0:
            self.initialpipetypeInput.setCurrentIndex(dim_idx)

    def selected_pipe_type(self) -> str:
        """Return the full ISOPLUS std-type name selected via the grade + width combos."""
        return self.initialpipetypeInput.currentData() or ""

    def set_layout_visibility(self, layout, visible):
        """
        Set visibility of all widgets in a layout.

        :param layout: Layout to update.
        :type layout: QLayout
        :param visible: Visibility state.
        :type visible: bool
        """
        for i in range(layout.count()):
            item = layout.itemAt(i)
            widget = item.widget()
            if widget:
                widget.setVisible(visible)
            elif item.layout():
                self.set_layout_visibility(item.layout(), visible)

    def set_default_value(self, parameter_row, value):
        """
        Set default value for a parameter row.

        :param parameter_row: Parameter row layout.
        :type parameter_row: QHBoxLayout
        :param value: Default value to set.
        :type value: str
        """
        # Zugriff auf das QLineEdit Widget in der Parameterzeile und Aktualisieren des Textes
        for i in range(parameter_row.count()):
            widget = parameter_row.itemAt(i).widget()
            if isinstance(widget, QLineEdit):
                widget.setText(value)
                break  # Beendet die Schleife, sobald das QLineEdit gefunden und aktualisiert wurde

    def apply_netconfiguration_defaults(self, netconfiguration):
        """
        Fill the temperature and pressure fields with the defaults of a network type.

        :param netconfiguration: Network type (key of ``standardwerte`` in the dialog config).
        :type netconfiguration: str
        """
        std = self.dialog_config["standardwerte"][netconfiguration]
        for row, key in (
            (self.max_supply_temp_row, "max_supply_temp"),
            (self.min_supply_temp_row, "min_supply_temp"),
            (self.max_air_temp_row, "max_air_temp"),
            (self.min_air_temp_row, "min_air_temp"),
            (self.flow_pressure_row, "flow_pressure"),
            (self.lift_pressure_row, "lift_pressure"),
            (self.min_supply_temperature_building_row, "min_supply_temp_building"),
            (self.return_temp_row, "return_temp"),
            (self.dT_RL_row, "dT_RL"),
        ):
            self.set_default_value(row, str(std[key]))
        self._defaults_netconfiguration = netconfiguration

    def updateInputFieldsVisibility(self):
        """
        Update visibility of input fields based on selected options.
        """
        self.netconfiguration = self.netconfigurationControlInput.currentText()
        # Defaults only when the network type changes: this also runs on every checkbox toggle and
        # used to reset the temperatures typed in (and left the building minimum supply temperature
        # and dT_RL of the previous network type).
        if self.netconfiguration != getattr(self, "_defaults_netconfiguration", None):
            self.apply_netconfiguration_defaults(self.netconfiguration)

        is_control_mode_static = self.supplyTemperatureControlInput.currentText() == "Statisch"
        is_control_mode_dynamic = self.supplyTemperatureControlInput.currentText() == "Gleitend"

        if is_control_mode_static:
            # Zeige die Widgets für Vorlauftemperatur (Index 0)
            for i in range(self.parameter_rows_net[0].count()):
                widget = self.parameter_rows_net[0].itemAt(i).widget()
                if widget:
                    widget.setVisible(True)

            # Blende die Widgets für Maximale Vorlauftemperatur, Minimale Vorlauftemperatur,
            # Obere Grenze der Lufttemperatur und Untere Grenze der Lufttemperatur (Index 1 bis 4) aus
            for parameter_row in self.parameter_rows_net[1:4]:
                for i in range(parameter_row.count()):
                    widget = parameter_row.itemAt(i).widget()
                    if widget:
                        widget.setVisible(False)

        elif is_control_mode_dynamic:
            # Blende die Widgets für Vorlauftemperatur (Index 0) aus
            for i in range(self.parameter_rows_net[0].count()):
                widget = self.parameter_rows_net[0].itemAt(i).widget()
                if widget:
                    widget.setVisible(True)

            # Zeige die Widgets für Maximale Vorlauftemperatur, Minimale Vorlauftemperatur,
            # Obere Grenze der Lufttemperatur und Untere Grenze der Lufttemperatur (Index 1 bis 4)
            for parameter_row in self.parameter_rows_net[1:4]:
                for i in range(parameter_row.count()):
                    widget = parameter_row.itemAt(i).widget()
                    if widget:
                        widget.setVisible(True)

        self.min_supply_temperature_building_checked = self.minSupplyTempCheckbox.isChecked()
        self.set_layout_visibility(
            self.min_supply_temperature_building_row, self.min_supply_temperature_building_checked
        )

        self.return_temp_checked = self.returnTempCheckbox.isChecked()
        self.set_layout_visibility(self.return_temp_row, self.return_temp_checked)

        self.building_temp_checked = self.buildingTempCheckbox.isChecked()

    def getSupplyTemperatureHeatGenerator(self):
        """
        Calculate temperature curve based on selected control mode.
        """
        self.supply_temperature_control = self.supplyTemperatureControlInput.currentText()
        if self.supply_temperature_control == "Statisch":
            self.max_supply_temperature = float(self.parameter_rows_net[0].itemAt(1).widget().text())
            self.min_supply_temperature = None
            self.max_air_temperature = None
            self.min_air_temperature = None

        elif self.supply_temperature_control == "Gleitend":
            self.max_supply_temperature = float(self.parameter_rows_net[0].itemAt(1).widget().text())
            self.min_supply_temperature = float(self.parameter_rows_net[1].itemAt(1).widget().text())
            self.max_air_temperature = float(self.parameter_rows_net[2].itemAt(1).widget().text())
            self.min_air_temperature = float(self.parameter_rows_net[3].itemAt(1).widget().text())
