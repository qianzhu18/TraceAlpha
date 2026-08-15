#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""合并封面 + 正文 → 最终初赛方案 PDF（单一输出，尺寸归一 A4）。"""

import os
from pypdf import PdfReader, PdfWriter, Transformation

HERE = os.path.dirname(os.path.abspath(__file__))
COVER = os.path.join(HERE, "preliminary", "cover.pdf")
BODY = os.path.join(HERE, "preliminary", "body.pdf")
FINAL = os.path.join(HERE, "preliminary", "TraceAlpha_初赛方案.pdf")

A4_W, A4_H = 595.28, 841.89


def normalize(page):
    w, h = float(page.mediabox.width), float(page.mediabox.height)
    if abs(w - A4_W) > 0.5 or abs(h - A4_H) > 0.5:
        page.add_transformation(Transformation().scale(sx=A4_W / w, sy=A4_H / h))
        page.mediabox.lower_left = (0, 0)
        page.mediabox.upper_right = (A4_W, A4_H)
    return page


writer = PdfWriter()
writer.add_page(normalize(PdfReader(COVER).pages[0]))
for p in PdfReader(BODY).pages:
    writer.add_page(normalize(p))
writer.add_metadata({
    "/Title": "TraceAlpha 可追溯股票投研与决策支持 Agent · 参赛技术方案（初赛评审版）",
    "/Author": "偷后场不队",
    "/Creator": "偷后场不队",
    "/Subject": "GOAI 2026 无界应用赛道二 AI+金融 · Paper-only · 不构成投资建议",
})
with open(FINAL, "wb") as f:
    writer.write(f)
print("pages:", len(writer.pages), "->", FINAL)
