"""印章几何口径：可用区 + 四边留白 = 底座外形，总高 = 底座厚 + 字面挤出。

单行 tab 与多行 tab 共用这一套口径 —— 单行的「底座宽度 6.6 / 底座高度 10 /
字高 6」仍然是老数字，只是现在由 :class:`Geometry` 统一表达，多行则把
「可用区 40×40」换成它的约束来源。

口径（见 docs/plans/2026-12-11-multiline-tab-design.md §5）：

* **可用区** = 印面能压到的区域（STL 凸起区包围盒），默认 40×40，范围 10–100mm
* **底座外形** = 可用区 + 四边留白 3.5mm → 40×40 可用区 = 47×47 底座
* 底座厚 10、字面挤出 6、总高 16（沿用单行口径）
"""

from __future__ import annotations

from dataclasses import dataclass

AREA_MIN_MM = 10.0
"""可用区边长下限（再小压不出印章）。"""

AREA_MAX_MM = 100.0
"""可用区边长上限（3D 打印机与木柄的实用上限）。"""


@dataclass(frozen=True)
class Geometry:
    """印章的尺寸口径（全部毫米）。"""

    area_w_mm: float = 40.0
    """可用区宽（X 方向，印面能压到的范围）。"""

    area_h_mm: float = 40.0
    """可用区高（Y 方向）。"""

    margin_mm: float = 3.5
    """四边留白（单边）。底座外形 = 可用区 + 2 × 留白。"""

    base_height_mm: float = 10.0
    """底座厚度（Z，手柄连接部分的实体高度）。"""

    relief_mm: float = 6.0
    """字面挤出高度（Z，文字凸出底座的部分）。"""

    def base_size_mm(self) -> tuple[float, float]:
        """底座外形 (长, 宽) = 可用区 + 2 × 留白。"""
        return (
            self.area_w_mm + 2 * self.margin_mm,
            self.area_h_mm + 2 * self.margin_mm,
        )

    def total_height_mm(self) -> float:
        """印章总高 = 底座厚 + 字面挤出（沿用单行的 10 + 6 = 16）。"""
        return self.base_height_mm + self.relief_mm
