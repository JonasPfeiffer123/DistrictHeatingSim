"""
The generator schematic in a real QGraphicsScene.

PySide6 looks up overridable Qt methods on the instance as well: ``ComponentItem`` kept its shape name
in ``self.shape`` and hid ``QGraphicsItem.shape()``, so placing a pipe next to a second component
failed with a ``TypeError`` (BACKLOG I1). PyQt6 only looks at the class.
"""

import pytest


@pytest.fixture
def scene(qapp):
    from districtheatingsim.gui.EnergySystemTab._11_generator_schematic import SchematicScene

    scene = SchematicScene(500, 500)
    scene.add_component("Consumer", "Wärmenetz")
    return scene


def test_every_component_type_can_be_placed_connected_and_painted(scene):
    from PySide6.QtGui import QImage, QPainter

    for item_type in scene.OBJECTS:
        if item_type not in ("Consumer", "Storage"):
            scene.add_component(item_type, f"{item_type}_1", storage=item_type in ("Solar", "CHP", "Biomass Boiler"))
    image = QImage(400, 400, QImage.Format.Format_ARGB32)
    painter = QPainter(image)
    scene.render(painter)
    painter.end()


def test_deleting_a_generator_removes_its_storage(scene):
    from districtheatingsim.gui.EnergySystemTab._11_generator_schematic import ComponentItem

    def names():
        return sorted(item.item_type for item in scene.items() if isinstance(item, ComponentItem))

    scene.add_component("Gas Boiler", "Gaskessel_1")
    before = names()
    scene.selected_item = scene.add_component("CHP", "BHKW_1", storage=True)
    assert "Storage" in names()
    scene.delete_selected()
    assert names() == before
