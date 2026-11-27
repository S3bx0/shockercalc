from types import SimpleNamespace

import pytest

from tpof.core import Product


@pytest.mark.parametrize("changed_field", ["product_var", "mass_entry"])
def test_desktop_pdf_requires_a_result_for_the_current_form(monkeypatch, changed_field):
    pytest.importorskip("tkinter")
    pytest.importorskip("ttkbootstrap")
    from tpof.desktop import app as desktop

    def field(text):
        return SimpleNamespace(get=lambda: text)

    app = desktop.FreezingCalculatorApp.__new__(desktop.FreezingCalculatorApp)
    app.catalog = {"mis": [Product(nazwa="A", kategoria="mis", c1=3.2, T_zam=-2.0)]}
    app.category_var = field("mis")
    app.product_var = field("A")
    app.mass_entry = field("100")
    app.mass_unit_var = field("kg")
    app.start_temp_entry = field("20")
    app.end_temp_entry = field("4")
    app.time_entry = field("1")
    app._display_results = lambda _results: None
    app._update_meter = lambda _results: None
    app._set_status = lambda *_args, **_kwargs: None

    errors = []
    opened = []
    monkeypatch.setattr(desktop.messagebox, "showerror", lambda *args: errors.append(args))
    monkeypatch.setattr(desktop.filedialog, "asksaveasfilename", lambda **kw: opened.append(kw))

    app.calculate()
    assert app.last_results is not None
    app.generate_pdf()
    assert len(opened) == 1

    setattr(app, changed_field, field("B" if changed_field == "product_var" else "200"))
    app.generate_pdf()

    assert len(opened) == 1
    assert len(errors) == 1
