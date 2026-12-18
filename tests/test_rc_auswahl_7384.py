"""Proben von ReviewCodex zur Zweitprüfung (#7384, 37139 H1): auswahl.wert und auswahl.titel sind Pflichttext."""
import pytest
from swfme.core.parameters import InputParameter

@pytest.mark.parametrize("feld",["wert","titel"])
def test_auswahl_ist_text(feld):
    a={"wert":"x","titel":"X"}
    a[feld]=None
    with pytest.raises(ValueError):
        InputParameter("apps",list,auswahl=[a])
