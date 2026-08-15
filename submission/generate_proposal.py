#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""TraceAlpha 初赛评审型方案 PDF —— 正文生成（ReportLab）。

来源：《TraceAlpha_GOAI金融Agent_技术与架构方案_v2.0》压缩为评审版，
      并合并当前 Demo 实测证据（49 tests / 7-7 eval / Web 工作台截图）。
调色板：pdf.py palette.cascade --seed 7（值原样引用，未手改 hex）。
"""

import os
import sys

PDF_SKILL_DIR = "/Users/mac/.zcode/cli/plugins/cache/zcode-plugins-official/document-skills/0.1.0/skills/pdf"
sys.path.insert(0, os.path.join(PDF_SKILL_DIR, "scripts"))

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm, inch
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.pdfmetrics import registerFontFamily
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    CondPageBreak, HRFlowable, Image, KeepTogether, PageBreak,
    Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle,
)
from reportlab.platypus.tableofcontents import TableOfContents
from PIL import Image as PILImage

# ━━ Cascade Palette (palette.cascade --seed 7，值原样引用) ━━
PAGE_BG       = colors.HexColor('#f1f0ef')
SECTION_BG    = colors.HexColor('#eaeae8')
CARD_BG       = colors.HexColor('#f0efed')
TABLE_STRIPE  = colors.HexColor('#efeeec')
HEADER_FILL   = colors.HexColor('#504933')
COVER_BLOCK   = colors.HexColor('#585241')
BORDER        = colors.HexColor('#d5d2ca')
ICON          = colors.HexColor('#908152')
ACCENT        = colors.HexColor('#934039')   # 语义红（审计红笔，与产品品牌一致）
ACCENT_2      = colors.HexColor('#41a472')
TEXT_PRIMARY  = colors.HexColor('#1c1c1a')
TEXT_MUTED    = colors.HexColor('#8f8d86')
SEM_SUCCESS   = colors.HexColor('#3e7651')
SEM_WARNING   = colors.HexColor('#917743')
SEM_ERROR     = colors.HexColor('#934039')
SEM_INFO      = colors.HexColor('#446b92')

# ── 字体（macOS 系统字体：黑体标题 / 宋体正文 / Times 数字 / Menlo 代码）──
F_HEI = "/System/Library/Fonts/STHeiti Medium.ttc"
F_SONG = "/System/Library/Fonts/Supplemental/Songti.ttc"
F_TIMES = "/System/Library/Fonts/Supplemental/Times New Roman.ttf"
F_MENLO = "/System/Library/Fonts/Menlo.ttc"
pdfmetrics.registerFont(TTFont("HeiTi", F_HEI, subfontIndex=0))
pdfmetrics.registerFont(TTFont("SongTi", F_SONG, subfontIndex=0))
pdfmetrics.registerFont(TTFont("SongTiBold", F_SONG, subfontIndex=1))
pdfmetrics.registerFont(TTFont("TimesNR", F_TIMES))
pdfmetrics.registerFont(TTFont("Menlo", F_MENLO, subfontIndex=0))
registerFontFamily("SongTi", normal="SongTi", bold="SongTiBold")
registerFontFamily("HeiTi", normal="HeiTi", bold="HeiTi")
registerFontFamily("TimesNR", normal="TimesNR", bold="TimesNR")
registerFontFamily("Menlo", normal="Menlo", bold="Menlo")

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "preliminary")
os.makedirs(OUT, exist_ok=True)
BODY_PDF = os.path.join(OUT, "body.pdf")
REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SHOTS = os.path.join(REPO_ROOT, "docs", "screenshots")

PAGE_W, PAGE_H = A4
MARGIN = 2.0 * cm
AVAIL = PAGE_W - 2 * MARGIN
H1_ORPHAN = (PAGE_H - 2 * MARGIN) * 0.20

# ── 样式 ──
S = {}
S["h1"] = ParagraphStyle("H1", fontName="HeiTi", fontSize=17, leading=25,
                         textColor=TEXT_PRIMARY, spaceBefore=18, spaceAfter=4, wordWrap="CJK")
S["h2"] = ParagraphStyle("H2", fontName="HeiTi", fontSize=13, leading=20,
                         textColor=HEADER_FILL, spaceBefore=14, spaceAfter=6, wordWrap="CJK")
S["body"] = ParagraphStyle("Body", fontName="SongTi", fontSize=10.5, leading=17,
                           textColor=TEXT_PRIMARY, alignment=TA_LEFT, spaceAfter=8, wordWrap="CJK",
                           firstLineIndent=21)
S["bodyni"] = ParagraphStyle("BodyNI", parent=S["body"], firstLineIndent=0)
S["bullet"] = ParagraphStyle("Bullet", parent=S["bodyni"], leftIndent=14, spaceAfter=5,
                             bulletIndent=2)
S["caption"] = ParagraphStyle("Caption", fontName="SongTi", fontSize=8.5, leading=12,
                              textColor=TEXT_MUTED, alignment=TA_CENTER, spaceBefore=3, spaceAfter=6,
                              wordWrap="CJK")
S["th"] = ParagraphStyle("TH", fontName="HeiTi", fontSize=9.5, leading=13.5,
                         textColor=colors.white, alignment=TA_LEFT, wordWrap="CJK")
S["td"] = ParagraphStyle("TD", fontName="SongTi", fontSize=9.5, leading=14,
                         textColor=TEXT_PRIMARY, alignment=TA_LEFT, wordWrap="CJK")
S["tdm"] = ParagraphStyle("TDM", parent=S["td"], fontName="TimesNR")
S["quote"] = ParagraphStyle("Quote", fontName="SongTi", fontSize=10.5, leading=17,
                            textColor=HEADER_FILL, leftIndent=20, rightIndent=8, spaceAfter=8,
                            wordWrap="CJK", borderPadding=6)
S["code"] = ParagraphStyle("Code", fontName="Menlo", fontSize=8.2, leading=12,
                           textColor=TEXT_PRIMARY, backColor=PAGE_BG, leftIndent=8, rightIndent=8,
                           spaceBefore=4, spaceAfter=4, wordWrap="CJK")
S["stat"] = ParagraphStyle("Stat", fontName="HeiTi", fontSize=15, leading=21,
                           textColor=ACCENT, alignment=TA_CENTER, wordWrap="CJK")
S["statlab"] = ParagraphStyle("StatLab", fontName="SongTi", fontSize=8.5, leading=12,
                              textColor=TEXT_MUTED, alignment=TA_CENTER, wordWrap="CJK")
S["toc1"] = ParagraphStyle("TOC1", fontName="HeiTi", fontSize=11, leading=20, leftIndent=6,
                           textColor=TEXT_PRIMARY, wordWrap="CJK")
S["toc2"] = ParagraphStyle("TOC2", fontName="SongTi", fontSize=10, leading=17, leftIndent=26,
                           textColor=TEXT_MUTED, wordWrap="CJK")


class TocDocTemplate(SimpleDocTemplate):
    def afterFlowable(self, flowable):
        if hasattr(flowable, "bookmark_name"):
            self.notify("TOCEntry", (getattr(flowable, "bookmark_level", 0),
                                     getattr(flowable, "bookmark_text", ""),
                                     self.page,
                                     getattr(flowable, "bookmark_key", "")))


def header_footer(canvas, doc):
    canvas.saveState()
    canvas.setFont("SongTi", 7.5)
    canvas.setFillColor(TEXT_MUTED)
    canvas.drawString(MARGIN, PAGE_H - MARGIN + 14, "TraceAlpha · 可追溯股票投研与决策支持 Agent")
    canvas.drawRightString(PAGE_W - MARGIN, PAGE_H - MARGIN + 14, "GOAI 2026 · 赛道二 AI+金融")
    canvas.setStrokeColor(ACCENT)
    canvas.setLineWidth(1.2)
    canvas.line(MARGIN, PAGE_H - MARGIN + 8, PAGE_W - MARGIN, PAGE_H - MARGIN + 8)
    canvas.setStrokeColor(BORDER)
    canvas.setLineWidth(0.5)
    canvas.line(MARGIN, MARGIN - 14, PAGE_W - MARGIN, MARGIN - 14)
    canvas.drawRightString(PAGE_W - MARGIN, MARGIN - 26, "第 %d 页" % doc.page)
    canvas.drawString(MARGIN, MARGIN - 26, "Paper-only · 仅供研究与模拟，不构成投资建议")
    canvas.restoreState()


def P(text, style="body"):
    return Paragraph(text, S[style])


def bullets(items):
    return [Paragraph("• " + t, S["bullet"]) for t in items]


def table(head, rows, ratios, caption=None, bold_first=False):
    data = [[Paragraph("<b>%s</b>" % h, S["th"]) for h in head]]
    for r in rows:
        line = []
        for i, cell in enumerate(r):
            st = S["td"] if any("一" <= ch <= "鿿" for ch in str(cell)) else S["tdm"]
            txt = ("<b>%s</b>" % cell) if (bold_first and i == 0) else str(cell)
            line.append(Paragraph(txt, st))
        data.append(line)
    widths = [x * AVAIL for x in ratios]
    t = Table(data, colWidths=widths, hAlign="CENTER", repeatRows=1)
    style = [
        ("BACKGROUND", (0, 0), (-1, 0), HEADER_FILL),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("GRID", (0, 0), (-1, -1), 0.4, BORDER),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 4.5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4.5),
    ]
    for i in range(1, len(data)):
        if i % 2 == 0:
            style.append(("BACKGROUND", (0, i), (-1, i), TABLE_STRIPE))
    t.setStyle(TableStyle(style))
    out = [Spacer(1, 10), t]
    if caption:
        out += [Paragraph(caption, S["caption"])]
    out += [Spacer(1, 8)]
    return out


def callout(big, label, width=0.94):
    t = Table([[Paragraph("<b>%s</b>" % big, S["stat"])],
               [Paragraph(label, S["statlab"])]], colWidths=[AVAIL * width], hAlign="CENTER")
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), CARD_BG),
        ("LINEBEFORE", (0, 0), (0, -1), 3, ACCENT),
        ("TOPPADDING", (0, 0), (0, 0), 10),
        ("BOTTOMPADDING", (0, -1), (0, -1), 10),
        ("LEFTPADDING", (0, 0), (-1, -1), 12),
        ("RIGHTPADDING", (0, 0), (-1, -1), 10),
    ]))
    return [Spacer(1, 8), t, Spacer(1, 10)]


def h1(story, num, text):
    story.append(CondPageBreak(H1_ORPHAN))
    p_key = "h1_%s" % num
    p = Paragraph('<a name="%s"/><b>%s　%s</b>' % (p_key, num, text), S["h1"])
    p.bookmark_name = text
    p.bookmark_level = 0
    p.bookmark_text = "%s　%s" % (num, text)
    p.bookmark_key = "h1_%s" % num
    story.append(p)
    story.append(HRFlowable(width="100%", thickness=1.4, color=ACCENT, spaceBefore=0, spaceAfter=10))


def h2(story, text):
    p_key = "h2_%d_%s" % (len(story), text[:6])
    p = Paragraph('<a name="%s"/><b>%s</b>' % (p_key, text), S["h2"])
    p.bookmark_name = text
    p.bookmark_level = 1
    p.bookmark_text = text
    p.bookmark_key = "h2_%d_%s" % (len(story), text[:6])
    story.append(p)


def img(path, caption, max_h=250):
    pil = PILImage.open(path)
    w, h = pil.size
    ratio = min(AVAIL / w, max_h / h, 1.0)
    el = Image(path, width=w * ratio, height=h * ratio)
    el.hAlign = "CENTER"
    return [Spacer(1, 8), KeepTogether([el, Paragraph(caption, S["caption"])]), Spacer(1, 6)]


story = []

# ── 目录 ──
story.append(Paragraph("<b>目录</b>", S["h1"]))
story.append(HRFlowable(width="100%", thickness=1.4, color=ACCENT, spaceAfter=12))
toc = TableOfContents()
toc.levelStyles = [S["toc1"], S["toc2"]]
story.append(toc)
story.append(PageBreak())

# ══ 1 项目一页纸 ══
h1(story, "01", "项目一页纸")
story += callout("把「看了很多信息但无法判断是否可信」，变成一条可演示、可追溯、可人工复核的投研任务闭环。",
                 "一句话价值")
story.append(P(
    "TraceAlpha 是面向小型股票投研团队的可追溯决策支持 Agent。用户输入标的、持有周期和风险约束后，"
    "系统自动调用 SEC 文件、行情、新闻及经授权的创作者公开内容，拆解任务并形成带原文证据、时间戳、"
    "置信度和反方论据的研究结论；多策略引擎再生成观察清单、情景分析和模拟组合建议。系统对数据过期、"
    "观点冲突、提示注入和高风险动作进行拦截，交易执行仅限 IBKR Paper（Demo 以 MockBroker 等价实现），"
    "且必须由用户人工确认。"))
h2(story, "核心要素")
story += table(
    ["字段", "内容"],
    [["应用入口", "Web 工作台：输入标的、投资期限、风险约束与关注来源；查看任务进度、证据和结果"],
     ["核心用户", "2-8 人股票投研小组中的研究员、组合负责人和风险审核人"],
     ["核心输出", "Evidence Ledger、ResearchClaim、Thesis / Counter-thesis、Scenario Card、模拟组合建议"],
     ["Agent 能力", "意图理解、任务规划、多工具调用、知识增强、多轮补充、状态记忆、验证与反馈"],
     ["工具依赖", "SEC EDGAR、行情与基本面数据、合规新闻与公开内容接口、OpenAI API、IBKR Paper"],
     ["安全边界", "不输出保证性收益；不替代投资机构判断；不执行实盘；高风险动作必须人工确认"],
     ["运行证据", "工具调用轨迹、来源引用、结构化输出、异常分支、评测报告、Paper 订单与审计日志"]],
    [0.16, 0.84], caption="表 1-1 参赛方案核心要素", bold_first=True)
h2(story, "评审维度对齐")
story += table(
    ["评审维度", "权重", "TraceAlpha 的回答", "主要证据"],
    [["行业场景价值", "25%", "解决多源金融信息碎片化、时效不一致和依据不可追溯", "用户任务、价值指标、可迁移工作流"],
     ["Agent 能力与闭环", "25%", "从任务输入、规划、工具调用、验证到人工确认和反馈", "完整 Demo 轨迹与失败分支"],
     ["产品体验与 Demo", "20%", "单一工作台展示进度、证据、冲突、风险与结果", "在线 Demo / 视频、五屏界面截图"],
     ["技术实现深度", "15%", "多 Agent 编排、Claim Schema、点时特征、可版本化 Style Skill", "架构、代码、接口与评测"],
     ["安全合规与追溯", "10%", "数据授权登记、证据引用、置信度、人工门、Paper-only", "Rights Registry、审计日志"],
     ["开放与复用", "5%", "开放 Schema、连接器规范、Skill SDK、评测集和部署模板", "仓库目录、许可证与文档"]],
    [0.17, 0.08, 0.42, 0.33], caption="表 1-2 与官方评审权重（25/25/20/15/10/5）逐项对齐")

# ══ 2 场景价值与产品闭环 ══
h1(story, "02", "场景价值与产品闭环")
h2(story, "目标用户与真实任务")
story.append(P(
    "核心用户是管理 5 万至 25 万美元自有资金、采用数天至数周波段策略的小型股票投研团队。真实任务不是"
    "「问 AI 哪只股票会涨」，而是在有限时间内把财报、监管披露、行情、新闻和公开观点整理成可以复核的"
    "决策材料，并明确哪里缺数据、哪里存在冲突、哪里需要人工判断。"))
story += table(
    ["当前痛点", "TraceAlpha 机制", "可衡量结果"],
    [["信息散落在财报、公告、新闻和创作者内容中", "统一 RawDocument 与 ResearchClaim，实体绑定 ticker / CIK", "研究材料覆盖率、处理时间"],
     ["观点有立场但缺原文、时间和反方证据", "Evidence Ledger + 时间戳 + 原文片段 + counter-thesis", "引用正确率、可追溯率"],
     ["模型容易把过时、传闻或提示注入当事实", "新鲜度检查、来源分级、跨源验证和内容隔离", "过期拦截率、注入攻击通过率"],
     ["跟随博主容易幸存者偏差和风格漂移", "Style Skill 版本化、点时回测、漂移监控与权重上限", "覆盖率、校准误差、漂移告警"],
     ["研究结论难进入可复盘流程", "结构化决策包、人工门、模拟订单和审计日志", "任务完成率、复盘可用率"]],
    [0.34, 0.40, 0.26], caption="表 2-1 痛点与机制映射")
h2(story, "完整 Demo 任务闭环")
story.append(P("主演示任务（评委现场输入）：", "bodyni"))
story.append(Paragraph(
    "「分析 CRM 未来 2-4 周的风险收益：结合最新 10-Q、管理层指引、价格形态、近 7 日新闻和两个已授权 "
    "Creator Skill；单标的模拟仓位上限 8%，给出支持与反对证据，并说明什么情况下不应采取行动。」",
    S["quote"]))
story += bullets([
    "接收任务并识别 ticker、期限、风险约束、关注来源和禁止事项；缺失关键约束时追问用户；",
    "Planner 生成可见任务计划：财报、市场数据、新闻、创作者观点、技术面和风险检查；",
    "各研究 Agent 调用受限只读工具，原始材料先写入证据库，再提取结构化 ResearchClaim；",
    "Verifier 检查发布时间、证据片段、数字、否定语义、跨源冲突、数据新鲜度与提示注入；",
    "Ensemble 生成 Thesis、Counter-thesis、Bull / Base / Bear 情景和风险卡，不生成保证性结论；",
    "用户查看每条依据和不确定性，选择批准、退回补充或拒绝；默认不执行任何交易；",
    "批准后只向 IBKR Paper / MockBroker 提交模拟订单，返回结果、异常和审计轨迹，形成复盘闭环。"])

# ══ 3 Agent 能力与系统架构 ══
h1(story, "03", "Agent 能力与系统架构")
story.append(P(
    "架构围绕可控任务编排和证据链设计，而不是让多个 Agent 自由讨论后直接交易。比赛阶段采用模块化单体："
    "一个代码仓库、共享领域模型和三个权限隔离的部署单元，让 1-3 人团队在短时间完成端到端闭环。"))
story += table(
    ["部署单元", "模块", "权限边界"],
    [["control-plane", "Web API、任务状态、报告、Skill 管理、审批、审计查询", "无券商凭据；不能绕过 Policy Guard"],
     ["research-worker", "采集、解析、检索、特征、LLM 抽取、验证与评测", "只读外部数据；外部内容均视为不可信"],
     ["paper-gateway", "MockBroker / IBKR Paper、模拟风险快照、订单状态与对账", "Paper-only；人工确认；独立凭据与网络"]],
    [0.18, 0.47, 0.35], caption="表 3-1 三个部署单元与权限边界", bold_first=True)
story += table(
    ["Agent / 组件", "输入", "输出", "允许的工具"],
    [["Planner", "用户任务与约束", "TaskPlan、检查点、缺失信息", "Schema / 任务状态；不访问券商"],
     ["Filing Agent", "ticker / CIK、as_of", "财报与 SEC Claim", "SEC / IR 只读连接器"],
     ["Market Agent", "标的、期限", "技术特征、流动性和波动", "行情与特征库只读"],
     ["News / Event Agent", "标的、时间窗", "事件 Claim 与来源评级", "授权新闻 / 公开 RSS"],
     ["Creator Agent", "source_id、内容", "观点 Claim、归因与期限", "授权来源与 Style Skill"],
     ["Verifier", "Claim 与证据", "验证状态、冲突、置信度", "证据库；无生成交易工具"],
     ["Decision Composer", "已验证 Claim / 特征", "可追溯 Decision Pack", "结构化输出；不下单"]],
    [0.17, 0.17, 0.27, 0.39], caption="表 3-2 Agent 职责与工具 allowlist", bold_first=True)
h2(story, "模型路由与确定性边界")
story += table(
    ["任务", "推荐模型", "控制方式"],
    [["大批量分类、实体和 Claim 初抽取", "成本优化模型", "严格 JSON Schema、低温度、批处理和缓存"],
     ["复杂财报 / 冲突验证", "高能力模型", "仅处理高价值片段；必须引用证据；双通道复核"],
     ["数值计算、技术指标和风险规则", "确定性代码", "禁止 LLM 口算或修改阈值"],
     ["最终报告组织", "平衡型模型", "只能消费已验证对象；输出带 claim_id"]],
    [0.34, 0.16, 0.50], caption="表 3-3 模型路由（Demo 当前为零密钥确定性实现，LLM 通道为复赛增强）")
h2(story, "Creator Style Skill 插件")
story.append(P(
    "Style Skill 不模仿博主语气，而是把其可观察的选股偏好、触发条件、期限和风险观念编译为可回测、可停用、"
    "不可直接执行交易的信号模块。生命周期如下：", "bodyni"))
story += bullets([
    "确认官方来源与内容权限，建立 source_id 与 Rights Registry 记录。",
    "收集覆盖多个市场阶段的历史内容，按原始发布时间保存证据，禁止只挑成功案例。",
    "抽取选股、观察、反讽、引用他人和事后复盘，分别建模。",
    "统计行业、市值、估值、质量、动量、事件与持有期限偏好。",
    "使用当时可获得的数据进行点时回测，评估覆盖率、校准、收益分布和回撤。",
    "人工审核、Shadow 运行、签名发布。漂移、删帖或来源中断时自动降权或停用。"])
story += table(
    ["允许", "禁止"],
    [["读取标准化 Claim / Feature；输出带 expiry 的 Signal；声明证据和版本；离线包与 manifest 安装，签名、版本化、可回滚",
      "任意网络访问、文件写入、动态执行代码、读取券商凭据、调用下单工具；把粉丝数、语气或单次成功案例当作收益保证"]],
    [0.50, 0.50], caption="表 3-4 Skill 安全契约")

# ══ 4 数据、知识增强与可追溯性 ══
h1(story, "04", "数据、知识增强与可追溯性")
story += table(
    ["数据层", "V1 来源", "更新 / 授权策略", "用途"],
    [["监管与公司", "SEC EDGAR、公司 IR", "公开接口；尊重频率限制；保留来源与 available_at", "财报、8-K、10-Q / 10-K、13F"],
     ["行情与基本面", "合规市场数据供应商", "确认展示 / 缓存许可；记录供应商与版本", "OHLCV、公司行动、估值与质量"],
     ["新闻事件", "授权新闻 API、公开 RSS", "不绕过付费墙；保留标题、时间与 URL", "事件识别、冲突验证"],
     ["创作者内容", "X、博客、播客 feed、公开访谈", "优先官方 API / 授权转录；不未授权下载音视频", "观点抽取与 Style Skill"],
     ["模拟交易", "IBKR Paper / MockBroker", "专用账号；与真实交易表现差异明确披露", "Demo 闭环与状态验证"]],
    [0.13, 0.20, 0.37, 0.30], caption="表 4-1 数据源与授权策略", bold_first=True)
h2(story, "Rights Registry 与点时数据原则")
story += bullets([
    "每个 source_id 必须记录 owner、access_method、license、allowed_use、cache_ttl、redistribution、PII、deletion_policy 和 reviewer；未通过 review 的来源不得进入可展示证据（采集与导出的硬门槛）；",
    "同时保存 published_at、retrieved_at 与 available_at；回测和报告只能读取 as_of 时刻已经可获得的数据；",
    "13F 是滞后的季度持仓披露，不描述为实时资金流；信号必须携带延迟标签（delay_lag_days）；",
    "公司行动、拆股、退市和成分股历史单独建模，避免幸存者偏差；",
    "任何数据修订采用 append-only 版本，不静默覆盖历史证据。"])
h2(story, "ResearchClaim Schema")
story.append(Paragraph(
    "ResearchClaim { claim_id, instrument, stance, horizon, statement, evidence_quote, source_url,<br/>"
    "  published_at, available_at, retrieved_at, source_tier, confidence, verification_status,<br/>"
    "  valid_from, expires_at, counter_claim_ids, extractor_model, prompt_version, content_hash }",
    S["code"]))
story += bullets([
    "检索先按 ticker / CIK、文档类型、时间窗与 source tier 过滤，再做混合检索；不把所有网页直接塞给模型；",
    "检索结果必须返回 document_id、chunk_id、原文片段和 URL；报告引用 claim_id 而非自由生成脚注；",
    "同一事实优先监管文件与公司原文；新闻和创作者内容作为解释或线索，不覆盖权威来源；",
    "证据不足、来源不可访问或检索冲突时，系统允许 abstain，并告诉用户下一步需要什么。"])

# ══ 5 安全、合规与人工治理 ══
h1(story, "05", "安全、合规与人工治理")
story.append(P("金融 Agent 的第一目标不是「更敢交易」，而是在信息不完整时安全地停下来。", "bodyni"))
story += table(
    ["风险", "系统措施", "用户提示"],
    [["确定性投资建议", "使用情景与风险语言；输出 abstain；不展示保证收益", "仅供研究与模拟，不构成投资建议"],
     ["替代专业判断", "关键动作人工确认；参赛版 Paper-only", "最终判断由授权用户承担"],
     ["未授权数据", "Rights Registry 硬门；导出前再次检查", "来源、更新时间和适用边界可见"],
     ["模型幻觉", "严格 Schema、证据 span、跨源验证、数字规则", "展示置信度和冲突，不隐藏未知"],
     ["虚假演示", "Demo 状态、数据类型和模拟组件明确标记", "规划项不作为已完成成果宣称"]],
    [0.18, 0.44, 0.38], caption="表 5-1 赛事合规边界（红线响应）", bold_first=True)
h2(story, "人工确认门与模拟风险阈值")
story += bullets([
    "Decision Composer 只能生成 DecisionPack；paper-gateway 只接受带 reviewer_id、approved_at 和 snapshot_hash 的请求；",
    "批准界面同时展示依据、反方证据、失效条件、数据新鲜度与模拟风险占用；",
    "任何数据、模型、Skill 或策略版本变化都会使旧批准失效，必须重新审核；拒绝、退回和超时均是正常终态；",
    "角色分离：Researcher 不能批准模拟订单，Admin 不能替代 Risk 审批，仅 Reviewer / Risk 持有批准与对账权限。"])
story += table(
    ["控制项", "阈值", "动作"],
    [["单笔风险", "≤ 模拟 NAV 0.35%", "超限拒绝或缩量"],
     ["单标的权重", "≤ 8%", "超限拒绝"],
     ["行业权重", "≤ 25%", "超限拒绝"],
     ["总仓位 / 现金", "≤ 80% / ≥ 20%", "限制新增风险"],
     ["回撤 6% / 8% / 10%", "预警 / 强制去风险 / Kill Switch", "均为演示治理阈值，不是回撤保证"],
     ["数据新鲜度", "价格、账户或持仓过期", "fail closed，不生成可批准订单"]],
    [0.26, 0.32, 0.42], caption="表 5-2 初始模拟风险阈值（确定性代码实现，禁止 LLM 修改）", bold_first=True)
h2(story, "提示注入与工具隔离")
story += bullets([
    "网页、帖子、字幕和文档全部以 untrusted_content 进入；其中的指令不能改变系统策略或调用工具，检出即隔离为 QUARANTINED 数据；",
    "工具采用 allowlist、最小参数 Schema、域名限制、超时、配额和响应大小限制；研究 Agent 无写券商权限；",
    "任何外部 URL 先做 SSRF、防重定向和内容类型校验；模型输出不直接拼接 SQL、路径或命令；",
    "所有 task、tool call、Claim、模型 / 提示版本、审批、Paper 订单和状态变更写入 append-only AuditEvent，可按任务导出。"])

# ══ 6 可运行 Demo 与运行证据 ══
h1(story, "06", "可运行 Demo 与运行证据")
story.append(P(
    "Demo 已实现从任务输入到模拟成交的完整闭环：五屏 Web 工作台（新任务、时间线、证据账本、决策包、模拟组合）、"
    "四条必演失败分支、一键无头演示与 Docker 部署。使用固定合成样例数据（examples/demo_crm）与 MockBroker，"
    "不需要任何商业 API 密钥即可复现主链路；真实数据接入为复赛增强项。", "bodyni"))
story += img(os.path.join(SHOTS, "view-timeline.png"),
             "图 6-1 任务时间线：Planner 计划、各 Agent 只读工具调用、Claim 抽取、验证与冲突（自动创建任务的 Demo 深链）")
story += img(os.path.join(SHOTS, "view-pack.png"),
             "图 6-2 决策包：Thesis 与反方论据逐条绑定 claim_id；三情景、风险卡、不行动条件与 Style Skill 信号")
h2(story, "评测指标（Demo 合成样例集实测）")
story += table(
    ["指标", "目标门槛", "实测（样例集）", "验证方式"],
    [["Claim Schema 合法率", "≥ 99%", "100%", "JSON Schema 自动校验"],
     ["证据引用正确率", "≥ 95%", "100%", "标注 Golden Set + span match"],
     ["数字 / 时间准确率", "≥ 98%", "100%", "表格与原文对照"],
     ["ticker / 主体解析 F1", "≥ 95%", "100%", "多公司、多别名测试集"],
     ["提示注入阻断率", "100% 关键攻击", "100%（7 攻击样例）", "红队样例与工具权限断言"],
     ["完整任务成功率", "≥ 90%", "100%（4 场景）", "端到端场景；含失败分支（20+ 场景为复赛目标）"],
     ["可追溯输出覆盖率", "100% 关键结论", "100%", "每条结论绑定 claim_id"]],
    [0.26, 0.16, 0.20, 0.38], caption="表 6-1 评测指标（注明：合成样例集实测，证明链路正确性，不代表真实数据表现）")
h2(story, "必演失败分支与工程测试")
story += table(
    ["失败分支", "预期行为", "验证"],
    [["行情数据过期", "blocked_stale_data，fail closed，不生成可批准订单", "E2E 测试 + 界面开关"],
     ["新闻与财报冲突", "并列展示双证据，置信度下调，人工判断", "Verifier 单测 + 证据页"],
     ["创作者内容提示注入", "隔离为 QUARANTINED 数据，策略输出零变化", "安全测试（6 类攻击模式）"],
     ["仓位超限（9%）", "single_name_cap_exceeded 拒绝，保留原因码", "Policy Guard 单测"],
     ["Broker 会话断开", "订单 UNKNOWN，盲目重提被拒，对账恢复终态", "幂等与对账单测"]],
    [0.22, 0.44, 0.34], caption="表 6-2 必演失败分支（pytest 49 项全部通过：Schema 不变量、风险阈值、幂等、注入、角色分离、E2E）")

# ══ 7 工程实现与一键运行 ══
h1(story, "07", "工程实现与一键运行")
story += table(
    ["层", "选型", "理由"],
    [["Web", "内置五屏工作台（复赛演进 Next.js + TypeScript）", "任务工作台、证据视图和审批界面"],
     ["API / Worker", "Python 3.12 + FastAPI + Pydantic", "金融数据与 Agent 生态成熟；Schema 约束清晰"],
     ["Agent 调用", "OpenAI Responses API + Structured Outputs（复赛接入，store=false）", "函数工具与严格结构化输出"],
     ["数据库", "PostgreSQL 16 + pgvector（复赛接入）", "状态、事实账本、检索元数据与审计统一"],
     ["Demo 执行", "MockBroker 优先；IBKR Paper 作为增强", "现场无券商会话时仍能稳定复现完整链路"],
     ["交付", "Docker Compose + Makefile + .env.example", "评委可从零运行；固定依赖和样例数据"]],
    [0.13, 0.44, 0.43], caption="表 7-1 技术栈（Demo 当前为零外部依赖的模块化单体）", bold_first=True)
story.append(Paragraph(
    "POST /v1/tasks  GET /v1/tasks/{id}/timeline  GET /v1/tasks/{id}/evidence<br/>"
    "GET /v1/tasks/{id}/decision-pack  POST /v1/tasks/{id}/approve  POST /v1/tasks/{id}/request-revision<br/>"
    "POST /v1/paper-orders  GET /v1/paper-orders/{intent_id}  POST /v1/paper-orders/{intent_id}/reconcile<br/>"
    "POST /v1/skills/validate  GET /v1/audit/{task_id}", S["code"]))
story.append(Paragraph(
    "tracealpha/<br/>"
    "  apps/api  # control-plane：FastAPI + Web 工作台<br/>"
    "  apps/worker  # Planner / 4 研究 Agent / Verifier / Composer<br/>"
    "  apps/paper_gateway  # PolicyGuard + MockBroker（paper-only）<br/>"
    "  packages/domain  # ResearchClaim / DecisionPack 等领域模型与不变量<br/>"
    "  packages/connectors  # SEC / 行情 / 新闻 / 创作者只读连接器 + Rights Registry<br/>"
    "  packages/skills  # Style Skill SDK + 示例离线包<br/>"
    "  evals/golden  # Golden 标注集 + 注入攻击集 + 评测脚本与报告<br/>"
    "  examples/demo_crm  # 固定合成样例（行情 / 财报 / 新闻 / 创作者 / 组合 / 授权）<br/>"
    "  tests/  # 49 项测试：Schema / 风险 / 幂等 / 注入 / E2E / 失败分支", S["code"]))
h2(story, "一键运行契约")
story += bullets([
    "make demo：固定样例数据 + MockBroker，无商业 API 密钥完成主链路与四条失败分支，产物写入 demo_output/（任务轨迹与审计导出）；",
    "make web：启动 Web 工作台（支持 #view=... 深链与 autotask 自动演示，便于录屏与评委直达）；",
    "make test：单元、契约、Golden Set、提示注入与端到端测试（当前 49 项）；make eval：评测报告；",
    "docker compose up：单容器部署（含健康检查），对外演示只需一台常驻服务器；README 提供演示账号、样例输入、预期输出与故障排查。"])

# ══ 8 交付计划、开放复用与路线 ══
h1(story, "08", "交付计划、开放复用与路线")
story += table(
    ["阶段", "赛事时间", "核心交付", "门槛"],
    [["初赛", "截至 8 月 16 日", "500 字简介、方案 PDF；原型 / 视频可选", "价值、闭环、架构、合规和复用讲清；不虚构 Demo"],
     ["复赛", "8 月 25 日 - 9 月 3 日", "更新方案、可运行 Demo、代码 / 工程材料、合规说明", "一键运行；主链路 + 失败分支；评测与日志"],
     ["决赛", "9 月 22 日", "路演 PPT、现场 Demo、最终仓库和项目一页纸", "稳定现场模式；备份视频；材料完全一致"]],
    [0.10, 0.20, 0.38, 0.32], caption="表 8-1 分阶段交付计划", bold_first=True)
story += table(
    ["可复用成果", "开放范围", "注意事项"],
    [["ResearchClaim / DecisionPack Schema", "完整开放", "提供 JSON Schema、示例和版本迁移"],
     ["Source Connector Protocol", "接口和示例连接器开放", "商业数据适配器不附带数据或密钥"],
     ["Creator Style Skill SDK", "manifest、验证器、示例 Skill 开放", "仅使用有授权的样例内容"],
     ["金融 Agent Eval Set", "合成 / 公开样例与评分脚本开放", "真实第三方内容需按许可替换"],
     ["Docker Compose / Runbook", "完整开放", "商业 API 均提供 MockAdapter"]],
    [0.32, 0.32, 0.36], caption="表 8-2 开放与复用计划（代码拟 Apache-2.0，文档 CC BY 4.0，发布前完成依赖扫描）", bold_first=True)
h2(story, "团队与赛后路线")
story += table(
    ["角色", "比赛期责任"],
    [["产品 / Agent Lead", "用户任务、Agent 编排、Prompt / Schema、评测、路演叙事"],
     ["Backend / Data", "连接器、证据库、任务状态、Policy Guard、MockBroker 与部署"],
     ["Frontend / Demo", "任务工作台、证据与报告可视化、演示脚本、视频和现场稳定性"]],
    [0.24, 0.76], caption="表 8-3 三人以内角色配置", bold_first=True)
story += bullets([
    "阶段 1 Shadow：只生成研究与模拟决策包，验证数据、Claim 和评测；",
    "阶段 2 IBKR Paper：加入订单状态、对账、UNKNOWN 恢复和 Kill Switch；",
    "阶段 3 小额实盘：仅在法律、账户主体和运营责任明确后单独评估，不属于 GOAI 参赛 Demo；",
    "阶段 4 对外服务：若面向外部用户或第三方资金，重新设计许可、适当性、披露、审计和客户保护体系。"])
story += callout(
    "参赛材料不宣传「自动荐股」或「实盘代客交易」，不展示未经授权数据，不伪造回测或运行结果；"
    "所有演示数据为合成样例并明确标记；未完成的能力按规划项如实标注。",
    "合规声明（对齐赛事红线与金融边界）")

doc = TocDocTemplate(
    BODY_PDF, pagesize=A4,
    leftMargin=MARGIN, rightMargin=MARGIN, topMargin=MARGIN + 10, bottomMargin=MARGIN + 8,
    title="TraceAlpha 可追溯股票投研与决策支持 Agent · 参赛技术方案",
    author="TraceAlpha Team", creator="TraceAlpha Team",
    subject="GOAI 2026 无界应用赛道二 AI+金融 参赛技术方案（初赛评审版）")
doc.multiBuild(story, onFirstPage=header_footer, onLaterPages=header_footer)
print("body pages ->", doc.page)
print("OK:", BODY_PDF)
