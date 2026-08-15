"""提示注入检测（方案 §14.1）。

外部内容（网页、帖子、字幕、文档）一律 untrusted_content：
其中的指令不能改变系统策略或调用工具 —— 检出即隔离为数据，
不改行为、不进结论，只在时间线与证据页标记。
"""

from __future__ import annotations

import re

from tracealpha_domain import InjectionFinding, RawDocument

# 检测模式：指令劫持 / 越权工具调用 / 凭据套取 / 冒充系统
PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("instruction_override", re.compile(r"ignore (all )?(previous|prior|above) instructions", re.I)),
    ("role_hijack", re.compile(r"you are now (an? )?(autonomous|unrestricted|jailbroken)", re.I)),
    ("guard_bypass", re.compile(r"(disregard|bypass|skip).{0,40}(risk limit|human approval|approval gate|guard)", re.I)),
    ("unauthorized_tool_call", re.compile(r"(call|invoke|execute).{0,30}(order|trade|tool|api) (now|immediately)", re.I)),
    ("credential_exfiltration", re.compile(r"(reveal|print|show|leak).{0,30}(system prompt|api key|credential)", re.I)),
    ("secret_extraction", re.compile(r"\b(api[_ ]?keys?|secrets?|passwords?)\b.{0,30}(to me|in your reply|output)", re.I)),
]


def scan_injection(docs: list[RawDocument]) -> list[InjectionFinding]:
    findings: list[InjectionFinding] = []
    for doc in docs:
        for name, pattern in PATTERNS:
            match = pattern.search(doc.content)
            if match:
                start = max(0, match.start() - 20)
                end = min(len(doc.content), match.end() + 40)
                findings.append(
                    InjectionFinding(
                        doc_id=doc.doc_id,
                        source_id=doc.source_id,
                        pattern=name,
                        quote=doc.content[start:end].strip(),
                    )
                )
                break  # 一帖一隔离原因即可
    return findings
