# TraceAlpha Result-First Product Site Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [x]`) syntax for tracking.

**Goal:** Rebuild TraceAlpha as a production-facing, result-first financial research product site with a real CRM demo input-to-decision-pack path and a quieter workbench.

**Architecture:** Keep the existing no-build HTML/CSS/JavaScript frontend and FastAPI demo API. Separate the public product narrative from the workbench: the landing page explains the user problem, accepts a CRM research question, previews a verifiable output, and starts the existing task API; the workbench owns evidence, review, and paper simulation while internal agent details move below the primary workflow.

**Tech Stack:** HTML5, CSS, browser-native JavaScript, FastAPI, pytest, Playwright browser QA.

---

### Task 1: Lock The Public Product Contract With Tests

**Files:**
- Create: `tests/test_product_site.py`
- Test: `tests/test_product_site.py`

- [x] **Step 1: Write a failing narrative contract test**

```python
from pathlib import Path


STATIC = Path(__file__).parents[1] / "apps/api/tracealpha_api/static"


def landing_markup() -> str:
    html = (STATIC / "index.html").read_text(encoding="utf-8")
    return html.split('<section id="landing"', 1)[1].split('<div id="workspace"', 1)[0]


def test_landing_is_result_first_and_public_facing():
    landing = landing_markup()
    for required in (
        'id="landing-query"',
        'data-run-demo',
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
```

- [x] **Step 2: Run the test and verify RED**

Run: `.venv/bin/pytest tests/test_product_site.py -q`

Expected: FAIL because the landing lacks the result-first IDs/team and still exposes implementation-led copy.

- [x] **Step 3: Add an interaction contract test**

```python
def test_landing_demo_is_wired_to_the_existing_task_flow():
    script = (STATIC / "app.js").read_text(encoding="utf-8")
    assert "runLandingDemo" in script
    assert "createResearchTask" in script
    assert 'state.targetView = "pack"' in script
    assert "landing-query" in script
```

- [x] **Step 4: Confirm the interaction test also fails for the missing public flow**

Run: `.venv/bin/pytest tests/test_product_site.py -q`

Expected: FAIL with missing `runLandingDemo` or `createResearchTask`.

### Task 2: Rebuild The Public Narrative And Product Preview

**Files:**
- Modify: `apps/api/tracealpha_api/static/index.html`
- Modify: `apps/api/tracealpha_api/static/style.css`
- Test: `tests/test_product_site.py`

- [x] **Step 1: Replace the document-style navigation and hero**

Implement navigation labels `产品 / 示例决策包 / 安全与边界 / 团队`, the pain-led headline, an editable CRM research question, fixed CRM scope, and two commands: `生成 CRM 研究决策包` and `查看示例决策包`.

- [x] **Step 2: Add a readable output before the process explanation**

Create `#decision-pack` with a visible thesis, support/opposition/conflict counts, three scenarios, no-action conditions, and clickable claim references that reveal source, publication time, availability time, and quoted evidence.

- [x] **Step 3: Add the complete narrative arc**

Implement, in order: user-language process, four verifiability differences, deliverable preview with a real workbench screenshot, Paper-only safety boundaries, intended team, the two-person team credit, and a final CRM CTA.

- [x] **Step 4: Replace the landing visual system**

Use white and cool neutral section bands, charcoal text, oxblood interaction emphasis, and semantic support/conflict colors. Keep individual framed product surfaces at 8px radius or less; do not add decorative gradients, nested cards, or marketing illustration.

- [x] **Step 5: Run the narrative tests and verify GREEN**

Run: `.venv/bin/pytest tests/test_product_site.py -q`

Expected: `3 passed`.

### Task 3: Connect The Public Input And Simplify The Workbench

**Files:**
- Modify: `apps/api/tracealpha_api/static/index.html`
- Modify: `apps/api/tracealpha_api/static/app.js`
- Modify: `apps/api/tracealpha_api/static/style.css`
- Test: `tests/test_product_site.py`

- [x] **Step 1: Extract the existing task creation handler**

Create `async function createResearchTask()` from the current anonymous click handler. Keep the existing `/v1/tasks`, timeline, evidence, and decision-pack calls unchanged.

- [x] **Step 2: Implement the public CRM demo command**

Create `function runLandingDemo()` that copies `#landing-query` into `#instruction`, fixes `#ticker` to `CRM`, sets `state.targetView = "pack"`, opens the workbench, and calls `createResearchTask()`.

- [x] **Step 3: Make task progress user-readable**

Replace raw `task_id/status` output with `正在核对 CRM 样例材料…`, `研究完成，正在打开决策包`, or an explicit stopped/needs-input message. Keep identifiers only in detailed views.

- [x] **Step 4: Reframe the workbench around user tasks**

Rename the primary views to `研究问题 / 研究进度 / 证据 / 研究决策包 / 模拟评估`. Replace the right-side agent explainer with a compact `你将获得` result preview, fold advanced risk inputs, move failure injection behind `?demo=controls`, and move role/reset controls into a utility disclosure.

- [x] **Step 5: Humanize internal labels without changing API contracts**

Translate visible timeline stages and approval/guard messages while retaining raw agent names and IDs only in technical details. Correct the competition line to `无界应用 · 赛题三：AI+金融`.

- [x] **Step 6: Run the focused and full test suites**

Run: `.venv/bin/pytest tests/test_product_site.py -q`

Expected: `3 passed`.

Run: `.venv/bin/pytest -q`

Expected: all tests pass with no failures.

### Task 4: Browser QA And Delivery

**Files:**
- Modify if defects are found: `apps/api/tracealpha_api/static/index.html`
- Modify if defects are found: `apps/api/tracealpha_api/static/style.css`
- Modify if defects are found: `apps/api/tracealpha_api/static/app.js`
- Create: `docs/screenshots/product-home-desktop.png`
- Create: `docs/screenshots/product-home-mobile.png`
- Create: `docs/screenshots/product-decision-pack.png`

- [x] **Step 1: Start the local FastAPI server**

Run: `.venv/bin/uvicorn tracealpha_api.main:app --app-dir apps/api --host 127.0.0.1 --port 8790`

Expected: server responds at `http://127.0.0.1:8790`.

- [x] **Step 2: Verify the desktop path with Playwright**

At `1440x1000`, capture the homepage, click a claim reference, click `生成 CRM 研究决策包`, wait for the decision pack, and capture the workbench result. Verify no console errors, no horizontal overflow, and visible evidence/source metadata.

- [x] **Step 3: Verify the mobile layout with Playwright**

At `390x844`, capture the homepage and verify the input, output preview, navigation, CTA, team copy, and footer do not overlap or overflow.

- [x] **Step 4: Run fresh completion verification**

Run: `.venv/bin/pytest -q`

Expected: all tests pass.

Run: `git diff --check`

Expected: no whitespace errors.

- [x] **Step 5: Commit only the product-site changes**

```bash
git add docs/superpowers/plans/2026-08-15-result-first-product-site.md \
  tests/test_product_site.py \
  apps/api/tracealpha_api/static/index.html \
  apps/api/tracealpha_api/static/style.css \
  apps/api/tracealpha_api/static/app.js \
  docs/screenshots/product-home-desktop.png \
  docs/screenshots/product-home-mobile.png \
  docs/screenshots/product-decision-pack.png
git commit -m "feat: rebuild TraceAlpha product narrative"
```

Do not stage the pre-existing `.gitignore` change.
