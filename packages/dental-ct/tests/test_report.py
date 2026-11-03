from dentalct.report import build_report


def test_report_builds(analysis, tmp_path):
    p = build_report(analysis, tmp_path / "r.html", figures=True, max_figures=3)
    html = p.read_text(encoding="utf-8")
    for s in ("Аналіз КПКТ", "Зубна формула", "Вестибуло-оральні зрізи", "Ділянки відсутніх зубів",
              "Дихальні шляхи", "data:image/png;base64"):
        assert s in html, s
    assert "дегісценц" in html
