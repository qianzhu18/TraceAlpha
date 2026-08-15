from pathlib import Path


STATIC = Path(__file__).parents[1] / "apps/api/tracealpha_api/static"


def landing_markup() -> str:
    html = (STATIC / "index.html").read_text(encoding="utf-8")
    return html.split('<section id="landing"', 1)[1].split('<div id="workspace"', 1)[0]


def test_landing_is_result_first_and_public_facing():
    landing = landing_markup()

    for required in (
        'id="landing-query"',
        "data-run-demo",
        'id="decision-pack"',
        'id="boundaries"',
        'id="team"',
        "叶茂",
        "张锦鸿",
        "Paper-only",
    ):
        assert required in landing

    for internal_term in ("Planner", "Verifier", "Composer", "MockBroker"):
        assert internal_term not in landing


def test_competition_copy_matches_registration():
    html = (STATIC / "index.html").read_text(encoding="utf-8")

    assert "无界应用 · 赛题三：AI+金融" in html
    assert "赛道二" not in html


def test_landing_demo_is_wired_to_the_existing_task_flow():
    script = (STATIC / "app.js").read_text(encoding="utf-8")

    assert "runLandingDemo" in script
    assert "createResearchTask" in script
    assert 'state.targetView = "pack"' in script
    assert "landing-query" in script


def test_public_preview_uses_current_workbench_and_pack_is_full_width():
    html = (STATIC / "index.html").read_text(encoding="utf-8")
    styles = (STATIC / "style.css").read_text(encoding="utf-8")

    assert 'src="/assets/product-decision-pack.png"' in html
    assert "#pack-body { grid-column: 1 / -1; }" in styles


def test_workbench_humanizes_system_terms_in_research_output():
    script = (STATIC / "app.js").read_text(encoding="utf-8")

    assert "humanizeResearchText" in script
    assert "确定性风险规则" in script
    assert "已授权观点来源" in script


def test_decision_pack_preview_tabs_are_real_controls():
    html = (STATIC / "index.html").read_text(encoding="utf-8")
    script = (STATIC / "app.js").read_text(encoding="utf-8")

    assert html.count("data-pack-preview=") == 5
    assert html.count("data-pack-panel=") == 5
    assert "activatePackPreview" in script


def test_public_preview_matches_the_crm_fixture():
    landing = landing_markup()
    script = (STATIC / "app.js").read_text(encoding="utf-8")

    for claim_id in ("C-FIL-3", "C-MKT-1", "C-NEWS-2"):
        assert claim_id in landing
        assert claim_id in script
    assert "cRPO 增长约 10%" in landing
    assert "4 周趋势 +6.2%" in landing
    assert "9</b><span>支持依据" in landing
    assert "3</b><span>反方依据" in landing
    assert "C-01" not in landing


def test_public_demo_validates_the_fixed_crm_scope():
    script = (STATIC / "app.js").read_text(encoding="utf-8")

    assert "validatePublicDemoQuery" in script
    assert "当前公开原型仅开放 CRM 合成样例" in script
