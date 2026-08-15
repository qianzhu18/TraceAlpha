"""Creator Style Skill SDK（方案 §8）。

Skill 不模仿博主语气，而是把其可观察的选股偏好、触发条件、期限和
风险观念编译为可回测、可停用、不可直接执行交易的信号模块。
安全契约（§8.2）：只读 Claim/Feature，输出带 expiry 的 Signal；
禁止任意网络访问、文件写入、动态执行、读取券商凭据、调用下单工具。
"""

from .skill import (
    SkillManifest,
    SkillError,
    SkillValidator,
    load_example_skills,
    compute_signal,
)

__all__ = [
    "SkillManifest",
    "SkillError",
    "SkillValidator",
    "load_example_skills",
    "compute_signal",
]
