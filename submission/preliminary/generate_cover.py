#!/usr/bin/env python3
"""Generate the self-contained A4 cover for the preliminary proposal."""

from pathlib import Path

from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas


HERE = Path(__file__).resolve().parent
OUTPUT = HERE / "cover.pdf"

PAGE_W, PAGE_H = A4
PAPER = HexColor("#f1f0ef")
INK = HexColor("#1c1c1a")
MUTED = HexColor("#77746d")
RULE = HexColor("#d5d2ca")
ACCENT = HexColor("#934039")
HEADER = HexColor("#504933")

FONT_HEI = "/System/Library/Fonts/STHeiti Medium.ttc"
FONT_SONG = "/System/Library/Fonts/Supplemental/Songti.ttc"


def register_fonts() -> None:
    pdfmetrics.registerFont(TTFont("CoverHei", FONT_HEI, subfontIndex=0))
    pdfmetrics.registerFont(TTFont("CoverSong", FONT_SONG, subfontIndex=0))


def draw_text(c: canvas.Canvas, x: float, y: float, lines: list[str], font: str, size: float,
              leading: float, color=INK) -> None:
    text = c.beginText(x, y)
    text.setFont(font, size)
    text.setLeading(leading)
    text.setFillColor(color)
    for line in lines:
        text.textLine(line)
    c.drawText(text)


def main() -> None:
    register_fonts()
    c = canvas.Canvas(str(OUTPUT), pagesize=A4, pageCompression=1)
    c.setTitle("TraceAlpha 可追溯股票投研与决策支持 Agent · 参赛技术方案")
    c.setAuthor("偷后场不队")
    c.setSubject("GOAI 2026 无界应用赛道二 AI+金融 · Paper-only")

    c.setFillColor(PAPER)
    c.rect(0, 0, PAGE_W, PAGE_H, fill=1, stroke=0)

    left, right = 72, PAGE_W - 72
    c.setStrokeColor(INK)
    c.setLineWidth(1.4)
    c.line(left, PAGE_H - 52, right, PAGE_H - 52)
    c.setStrokeColor(RULE)
    c.setLineWidth(0.5)
    c.line(left, PAGE_H - 57, right, PAGE_H - 57)

    c.setFillColor(ACCENT)
    c.rect(left, PAGE_H - 153, 16, 16, fill=1, stroke=0)
    draw_text(c, left + 28, PAGE_H - 151, ["GOAI 2026  ·  无界应用  ·  赛题三：AI+金融"],
              "CoverSong", 9.5, 12, MUTED)

    draw_text(c, left + 28, PAGE_H - 225, ["TraceAlpha"], "Times-Bold", 50, 55)
    draw_text(c, left + 28, PAGE_H - 285, ["可追溯股票投研", "与决策支持 Agent"],
              "CoverHei", 28, 39)
    c.setFillColor(ACCENT)
    c.rect(left + 28, PAGE_H - 450, 2.5, 72, fill=1, stroke=0)
    draw_text(
        c,
        left + 44,
        PAGE_H - 388,
        [
            "面向小型投研团队：将分散、时效不一且可能冲突的金融信息，",
            "转化为有原文证据、有时间边界、有反方观点、可人工复核的研究决策包。",
            "交易执行仅限 Paper 模拟；全过程可追溯、可审计、可复盘。",
        ],
        "CoverSong",
        10.5,
        18,
        HEADER,
    )

    rule_y = 235
    c.setStrokeColor(INK)
    c.setLineWidth(1.2)
    c.line(left, rule_y, right, rule_y)
    draw_text(
        c,
        left,
        rule_y - 27,
        [
            "版本  V2.0 评审版  ·  2026 年 8 月 15 日",
            "赛道  无界应用  ·  赛题三：AI+金融",
            "团队  偷后场不队  ·  2 人",
            "队长  叶茂  ·  新加坡国立大学  ·  学生",
            "成员  张锦鸿  ·  长沙理工大学  ·  学生",
        ],
        "CoverSong",
        10.5,
        19,
        INK,
    )

    c.setStrokeColor(RULE)
    c.setLineWidth(0.5)
    c.line(left, 47, right, 47)
    draw_text(c, left, 28, ["PAPER-ONLY  ·  NOT INVESTMENT ADVICE"], "Helvetica", 7.5, 9, MUTED)
    text = "EVIDENCE-FIRST RESEARCH AGENT"
    c.setFillColor(MUTED)
    c.setFont("Helvetica", 7.5)
    c.drawRightString(right, 28, text)
    c.save()


if __name__ == "__main__":
    main()
