import os
import sys

from streamlit.testing.v1 import AppTest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)


def test_streamlit_presets_and_edge_inputs():
    app = AppTest.from_file(os.path.join(ROOT, "streamlit_app.py"), default_timeout=60)
    app.run()
    assert not app.exception
    assert any("Collateral value" in str(metric.label) for metric in app.metric)

    for preset in [
        "Thane West, Mumbai — desk review",
        "Whitefield with a low Circular Rate — review",
        "Electronics City Phase 1 — refer for physical valuation",
    ]:
        app.sidebar.selectbox[0].set_value(preset).run()
        assert not app.exception, preset

    app.sidebar.number_input[0].set_value(300.0).run()
    assert not app.exception
