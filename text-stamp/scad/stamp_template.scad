// stamp_template.scad — 参数化名字印章模板
//
// 设计要点：
//   1. 所有参数用 is_undef 三元式声明，既可被命令行 -D 覆盖，
//      也可直接在 OpenSCAD 中打开预览（此时取默认值）。
//   2. 文字与底座留 0.05mm 重叠，避免共面产生非流形边。
//   3. 整体沿 YZ 平面镜像，压印后文字为正读。
//   4. $fa/$fs 取代 $fn，按弦高控制曲面精度，避免字母曲面过度细分。

name           = is_undef(name)           ? "BELLA"   : name;
base_len       = is_undef(base_len)       ? 30        : base_len;
base_width     = is_undef(base_width)     ? 6         : base_width;
base_height    = is_undef(base_height)    ? 10        : base_height;
letter_size    = is_undef(letter_size)    ? 5.5       : letter_size;
letter_spacing = is_undef(letter_spacing) ? 1.0       : letter_spacing;
letter_height  = is_undef(letter_height)  ? 6         : letter_height;
font_family    = is_undef(font_family)    ? "Arial"   : font_family;
font_style     = is_undef(font_style)     ? "Regular" : font_style;
weight_offset  = is_undef(weight_offset)  ? 0         : weight_offset;
// outline_fix > 0 时先对字形做一次极小的圆角外扩，用来修复自交轮廓。
// 某些字母（如 Daziji 系列的小写 y）轮廓有重复点或自交，单独挤出看不出问题，
// 但和底座做 union 时 CGAL 会报 "mesh is not closed" 并退化成只有底座。
// offset(r=0.001) 会重建多边形，0.001mm 的尺寸影响可以忽略。
outline_fix    = is_undef(outline_fix)    ? 0         : outline_fix;
text_offset_y  = is_undef(text_offset_y)  ? 0         : text_offset_y;
// letter_x 非空时逐字定位（视觉等距）：等宽字体的「占位」相同，但「墨迹间隙」
// 不同（M 几乎占满格子、A 偏左），拼起来疏密不匀。逐字定位把间隙重新平均分配，
// 总宽不变，只是每个字母的落点由 letter_x 决定。
letter_x       = is_undef(letter_x)       ? []        : letter_x;
// 多行排版：lines 每行文字、line_y 每行基线（Y 偏移，已含整体居中）、
// line_letter_x 每行的逐字位置（与 lines 等长，内层为空则用字体原字距）。
// lines 为空时退回旧口径：整个 name 画一行、位置由 text_offset_y 定。
lines          = is_undef(lines)          ? []        : lines;
line_y         = is_undef(line_y)         ? []        : line_y;
line_letter_x  = is_undef(line_letter_x)  ? []        : line_letter_x;
curve_fa       = is_undef(curve_fa)       ? 4         : curve_fa;
curve_fs       = is_undef(curve_fs)       ? 0.4       : curve_fs;

$fa = curve_fa;
$fs = curve_fs;

overlap = 0.05;

module run_line(str, xs, dy) {
    // xs 长度等于该行字符数时逐字落位（视觉等距），否则交给 text 自己排
    translate([0, text_offset_y + dy, 0])
        if (len(xs) > 0 && len(xs) == len(str))
            for (i = [0 : len(str) - 1])
                translate([xs[i], 0, 0])
                    text(str[i],
                         size   = letter_size,
                         font   = str(font_family, ":style=", font_style),
                         halign = "left",
                         valign = "baseline");
        else
            text(str,
                 size    = letter_size,
                 font    = str(font_family, ":style=", font_style),
                 spacing = letter_spacing,
                 halign  = "center",
                 valign  = "baseline");
}

module glyphs_2d() {
    // valign="baseline" 让文字基线落在 y=0，
    // 单行时由 text_offset_y 把「大写字高带」的中心移到原点，
    // 这样换任何字体都能保持光学居中；多行时 line_y 已经把整体居中算好。
    if (len(lines) > 0) {
        for (i = [0 : len(lines) - 1]) {
            xs = (i < len(line_letter_x)) ? line_letter_x[i] : [];
            dy = (i < len(line_y)) ? line_y[i] : 0;
            run_line(lines[i], xs, dy);
        }
    } else if (len(letter_x) > 0 && len(letter_x) == len(name)) {
        // 视觉等距：每个字母按 letter_x 落位，间隙由 Python 端平均分配
        for (i = [0 : len(name) - 1])
            translate([letter_x[i], text_offset_y, 0])
                text(name[i],
                     size   = letter_size,
                     font   = str(font_family, ":style=", font_style),
                     halign = "left",
                     valign = "baseline");
    } else {
        translate([0, text_offset_y, 0])
            text(name,
                 size    = letter_size,
                 font    = str(font_family, ":style=", font_style),
                 spacing = letter_spacing,
                 halign  = "center",
                 valign  = "baseline");
    }
}

module glyphs_fixed_2d() {
    if (outline_fix > 0)
        offset(r = outline_fix) glyphs_2d();
    else
        glyphs_2d();
}

module glyphs_weighted_2d() {
    if (weight_offset > 0.001)
        offset(delta = weight_offset) glyphs_fixed_2d();
    else
        glyphs_fixed_2d();
}

module stamp_body() {
    union() {
        cube([base_len, base_width, base_height], center = true);
        translate([0, 0, base_height / 2 - overlap])
            linear_extrude(height = letter_height + overlap)
                glyphs_weighted_2d();
    }
}

// show_body=false 时只交出各 module 的定义、不画成品，
// 供印面俯视预览（只画 glyphs_2d）复用同一份排版代码。
// 注意这里**不能**写 show_body = ... 的赋值：OpenSCAD 同作用域内
// 变量是「最后赋值生效」，赋值会把预览文件里提前设好的 false 顶回 true。
if (is_undef(show_body) || show_body) mirror([1, 0, 0]) stamp_body();
