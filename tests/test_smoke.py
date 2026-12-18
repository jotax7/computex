"""Tests de humo del esqueleto ComputeX."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

# Raíz del proyecto (un nivel arriba de tests/).
ROOT = Path(__file__).resolve().parent.parent
DATA_JS = ROOT / "web" / "data.js"


def _load_window_data() -> dict:
    """Lee web/data.js y extrae el objeto JSON asignado a window.DATA."""
    text = DATA_JS.read_text(encoding="utf-8")
    prefix = "window.DATA = "
    assert text.startswith(prefix), "data.js debe empezar con 'window.DATA = '"
    assert text.rstrip().endswith(";"), "data.js debe terminar con ';'"
    return json.loads(text[len(prefix):].rstrip()[:-1])


def test_build_genera_data_js_con_esquema():
    """`python -m computex build` escribe web/data.js con el esquema esperado."""
    result = subprocess.run(
        [sys.executable, "-m", "computex", "build", "--seed", "123"],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    assert DATA_JS.exists()

    data = _load_window_data()

    # meta
    meta = data["meta"]
    assert meta["seed"] == 123
    assert meta["scenarios"] == ["estable", "pico"]
    assert meta["simulated"] is True
    assert meta["placeholder"] is True

    # escenarios y estrategias
    for name in ["estable", "pico"]:
        scenario = data["scenarios"][name]
        assert scenario["hours"] == list(range(168))
        assert len(scenario["demand"]) == 168
        for strategy_name in ["fixed", "computex"]:
            strategy = scenario["strategies"][strategy_name]
            assert len(strategy["price"]) == 168
            assert len(strategy["occupied"]) == 168
            for field in ["margin", "utilization", "rejected"]:
                assert field in strategy
        # price_changes solo es obligatorio en computex, con claves hour/from/to/reason
        for change in scenario["strategies"]["computex"]["price_changes"]:
            assert set(change) == {"hour", "from", "to", "reason"}


@pytest.mark.skip(reason="pendiente")
def test_no_overlap():
    """Una GPU nunca se vende dos veces en horas que se pisan."""
    pass


@pytest.mark.skip(reason="pendiente")
def test_determinismo():
    """Misma seed produce exactamente las mismas solicitudes y resultados."""
    pass


@pytest.mark.skip(reason="pendiente")
def test_piso_techo():
    """El precio adaptativo siempre respeta floor y ceiling."""
    pass


@pytest.mark.skip(reason="pendiente")
def test_sin_look_ahead():
    """El pricer solo ve HistoryView y nunca solicitudes futuras ni max_price."""
    pass
