"""计算层：只做几何 / 字体度量 / 排版 / 落盘，不 import tkinter。

界面（``stampgen.gui``）可以依赖这里，这里绝不依赖界面 —— 有一条测试
（``tests/test_core_isolation.py``）守着这条边界。

模块：
    result.py    求解结果 FitResult + 状态口径（单行/多行共用）
    ink.py       墨迹度量（字宽模型、墨迹高、垂直居中、逐字等距）
    single.py    单行求解 fit()
    block.py     多行求解 wrap_lines / layout_lines / fit_block
    geometry.py  可用区 + 留白 → 底座外形、总高
    config/      配置 v3 四区 schema、v2→v3 迁移、读写
    naming.py    命名清洗 / 判重 / 字数上限
    batch.py     并发调度 + 落盘 + INDEX
    render.py    OpenSCAD 渲染门面
"""
