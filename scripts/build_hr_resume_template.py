from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Inches, Pt, RGBColor


ROOT = Path(r"D:\跌倒检测源码")
OUT_DIR = ROOT / "output" / "resume_template"
OUT_DIR.mkdir(parents=True, exist_ok=True)
DOCX_OUT = OUT_DIR / "HR高吸引力_视觉算法简历模板.docx"

FONT_CN = "微软雅黑"
FONT_EN = "Aptos"

NAVY = "173B57"
BLUE = "1E73BE"
CYAN = "26A6D1"
INK = "202A33"
MUTED = "657583"
LIGHT_BLUE = "EAF4FF"
LIGHT_CYAN = "E9FBFF"
LIGHT_GRAY = "F4F7FA"
MID_GRAY = "D9E2EC"
WHITE = "FFFFFF"
RED = "C0392B"
GREEN = "1F8A5B"
GOLD = "B88900"


def set_run_font(run, name=FONT_CN, size=None, color=None, bold=None, italic=None):
    run.font.name = name
    run._element.rPr.rFonts.set(qn("w:ascii"), FONT_EN if name == FONT_CN else name)
    run._element.rPr.rFonts.set(qn("w:hAnsi"), FONT_EN if name == FONT_CN else name)
    run._element.rPr.rFonts.set(qn("w:eastAsia"), name)
    if size is not None:
        run.font.size = Pt(size)
    if color is not None:
        run.font.color.rgb = RGBColor.from_string(color)
    if bold is not None:
        run.bold = bold
    if italic is not None:
        run.italic = italic


def set_paragraph_spacing(p, before=0, after=0, line=1.05):
    pf = p.paragraph_format
    pf.space_before = Pt(before)
    pf.space_after = Pt(after)
    pf.line_spacing = line


def shade_cell(cell, fill):
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = tc_pr.find(qn("w:shd"))
    if shd is None:
        shd = OxmlElement("w:shd")
        tc_pr.append(shd)
    shd.set(qn("w:fill"), fill)


def set_cell_margins(cell, top=80, start=120, bottom=80, end=120):
    tc = cell._tc
    tc_pr = tc.get_or_add_tcPr()
    tc_mar = tc_pr.first_child_found_in("w:tcMar")
    if tc_mar is None:
        tc_mar = OxmlElement("w:tcMar")
        tc_pr.append(tc_mar)
    for m, v in [("top", top), ("start", start), ("bottom", bottom), ("end", end)]:
        node = tc_mar.find(qn(f"w:{m}"))
        if node is None:
            node = OxmlElement(f"w:{m}")
            tc_mar.append(node)
        node.set(qn("w:w"), str(v))
        node.set(qn("w:type"), "dxa")


def set_cell_border(cell, color="FFFFFF", size="0", val="nil"):
    tc_pr = cell._tc.get_or_add_tcPr()
    borders = tc_pr.first_child_found_in("w:tcBorders")
    if borders is None:
        borders = OxmlElement("w:tcBorders")
        tc_pr.append(borders)
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        tag = f"w:{edge}"
        element = borders.find(qn(tag))
        if element is None:
            element = OxmlElement(tag)
            borders.append(element)
        element.set(qn("w:val"), val)
        element.set(qn("w:sz"), size)
        element.set(qn("w:color"), color)


def set_table_width(table, pct=None):
    tbl_pr = table._tbl.tblPr
    tbl_w = tbl_pr.find(qn("w:tblW"))
    if tbl_w is None:
        tbl_w = OxmlElement("w:tblW")
        tbl_pr.append(tbl_w)
    if pct is None:
        tbl_w.set(qn("w:type"), "auto")
        tbl_w.set(qn("w:w"), "0")
    else:
        tbl_w.set(qn("w:type"), "pct")
        tbl_w.set(qn("w:w"), str(int(pct * 50)))


def clear_cell(cell):
    for p in cell.paragraphs:
        p._element.getparent().remove(p._element)
    return cell.add_paragraph()


def add_cell_text(cell, text, size=9.5, color=INK, bold=False, align=WD_ALIGN_PARAGRAPH.LEFT, after=0, before=0):
    p = clear_cell(cell)
    p.alignment = align
    set_paragraph_spacing(p, before=before, after=after, line=1.05)
    run = p.add_run(text)
    set_run_font(run, size=size, color=color, bold=bold)
    cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
    return p


def add_para(doc, text="", size=9.5, color=INK, bold=False, italic=False, align=WD_ALIGN_PARAGRAPH.LEFT, before=0, after=3, line=1.08):
    p = doc.add_paragraph()
    p.alignment = align
    set_paragraph_spacing(p, before=before, after=after, line=line)
    if text:
        r = p.add_run(text)
        set_run_font(r, size=size, color=color, bold=bold, italic=italic)
    return p


def add_mixed_para(doc, parts, before=0, after=3, line=1.08, align=WD_ALIGN_PARAGRAPH.LEFT):
    p = doc.add_paragraph()
    p.alignment = align
    set_paragraph_spacing(p, before=before, after=after, line=line)
    for part in parts:
        text = part.get("text", "")
        r = p.add_run(text)
        set_run_font(
            r,
            size=part.get("size", 9.5),
            color=part.get("color", INK),
            bold=part.get("bold", False),
            italic=part.get("italic", False),
        )
    return p


def add_section_title(doc, title, subtitle=None):
    table = doc.add_table(rows=1, cols=2)
    table.autofit = False
    set_table_width(table, 100)
    table.columns[0].width = Cm(0.22)
    table.columns[1].width = Cm(17.0)
    for cell in table.row_cells(0):
        set_cell_border(cell)
        set_cell_margins(cell, top=25, bottom=35, start=0, end=0)
    shade_cell(table.cell(0, 0), BLUE)
    p = clear_cell(table.cell(0, 1))
    set_paragraph_spacing(p, before=0, after=1, line=1.0)
    r = p.add_run(title)
    set_run_font(r, size=12.2, color=NAVY, bold=True)
    if subtitle:
        r2 = p.add_run(f"  /  {subtitle}")
        set_run_font(r2, size=8.5, color=MUTED, bold=False)


def add_real_bullet(doc, text, size=9.1, color=INK, after=2):
    p = doc.add_paragraph(style="List Bullet")
    set_paragraph_spacing(p, before=0, after=after, line=1.08)
    p.paragraph_format.left_indent = Cm(0.42)
    p.paragraph_format.first_line_indent = Cm(-0.2)
    r = p.add_run(text)
    set_run_font(r, size=size, color=color)
    return p


def add_tag_table(doc, tags):
    table = doc.add_table(rows=0, cols=5)
    table.autofit = False
    set_table_width(table, 100)
    idx = 0
    rows = (len(tags) + 4) // 5
    for _ in range(rows):
        row = table.add_row()
        for c in row.cells:
            set_cell_border(c)
            set_cell_margins(c, top=45, bottom=45, start=70, end=70)
            shade_cell(c, LIGHT_BLUE)
            c.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
    for r in range(rows):
        for c in range(5):
            cell = table.cell(r, c)
            if idx < len(tags):
                add_cell_text(cell, tags[idx], size=8.4, color=NAVY, bold=False, align=WD_ALIGN_PARAGRAPH.CENTER)
                idx += 1
            else:
                shade_cell(cell, WHITE)
                add_cell_text(cell, "", size=1)
    add_para(doc, "", size=2, after=2)


def add_highlight_cards(doc):
    table = doc.add_table(rows=1, cols=3)
    table.autofit = False
    set_table_width(table, 100)
    cards = [
        ("定位清晰", "一句话写清岗位方向\n如：视觉算法 / 边缘 AI"),
        ("项目强证据", "每段项目都有技术动作\n算法、部署、结果都能看见"),
        ("HR 快速扫读", "关键词前置 + 结果量化\n20 秒抓住亮点"),
    ]
    for i, (title, body) in enumerate(cards):
        cell = table.cell(0, i)
        set_cell_border(cell, color="D6E4F0", size="8", val="single")
        set_cell_margins(cell, top=110, bottom=110, start=140, end=140)
        shade_cell(cell, LIGHT_CYAN if i == 1 else LIGHT_BLUE)
        p = clear_cell(cell)
        set_paragraph_spacing(p, before=0, after=3, line=1.0)
        r = p.add_run(title)
        set_run_font(r, size=10.5, color=NAVY, bold=True)
        p2 = cell.add_paragraph()
        set_paragraph_spacing(p2, before=0, after=0, line=1.08)
        r2 = p2.add_run(body)
        set_run_font(r2, size=8.5, color=MUTED)
    add_para(doc, "", size=2, after=2)


def add_project_block(doc, title, meta, intro, bullets, result, accent=BLUE):
    p = add_mixed_para(
        doc,
        [
            {"text": title, "size": 10.5, "color": NAVY, "bold": True},
            {"text": "    " + meta, "size": 8.8, "color": MUTED},
        ],
        before=4,
        after=2,
        line=1.0,
    )
    # Add a subtle bottom rule to project title.
    p_pr = p._p.get_or_add_pPr()
    p_bdr = OxmlElement("w:pBdr")
    bottom = OxmlElement("w:bottom")
    bottom.set(qn("w:val"), "single")
    bottom.set(qn("w:sz"), "4")
    bottom.set(qn("w:space"), "2")
    bottom.set(qn("w:color"), "E4ECF4")
    p_bdr.append(bottom)
    p_pr.append(p_bdr)
    add_para(doc, intro, size=9.0, color=INK, after=2, line=1.08)
    for b in bullets:
        add_real_bullet(doc, b, size=8.9, after=1.5)
    add_mixed_para(
        doc,
        [
            {"text": "成果/价值：", "size": 9.0, "color": NAVY, "bold": True},
            {"text": result, "size": 9.0, "color": INK},
        ],
        after=5,
        line=1.08,
    )


def setup_styles(doc):
    styles = doc.styles
    normal = styles["Normal"]
    normal.font.name = FONT_CN
    normal._element.rPr.rFonts.set(qn("w:eastAsia"), FONT_CN)
    normal.font.size = Pt(9.5)
    normal.paragraph_format.space_after = Pt(3)
    normal.paragraph_format.line_spacing = 1.08

    for style_name, size, color in [
        ("Heading 1", 13, NAVY),
        ("Heading 2", 11, BLUE),
        ("Heading 3", 10, NAVY),
    ]:
        style = styles[style_name]
        style.font.name = FONT_CN
        style._element.rPr.rFonts.set(qn("w:eastAsia"), FONT_CN)
        style.font.size = Pt(size)
        style.font.color.rgb = RGBColor.from_string(color)
        style.font.bold = True
        style.paragraph_format.space_before = Pt(7)
        style.paragraph_format.space_after = Pt(3)
        style.paragraph_format.line_spacing = 1.05


def set_page(doc):
    section = doc.sections[0]
    section.page_width = Cm(21.0)
    section.page_height = Cm(29.7)
    section.top_margin = Cm(1.15)
    section.bottom_margin = Cm(1.0)
    section.left_margin = Cm(1.25)
    section.right_margin = Cm(1.25)
    section.header_distance = Cm(0.5)
    section.footer_distance = Cm(0.45)
    return section


def add_header(doc):
    table = doc.add_table(rows=1, cols=2)
    table.autofit = False
    set_table_width(table, 100)
    table.columns[0].width = Cm(12.7)
    table.columns[1].width = Cm(5.6)
    for cell in table.row_cells(0):
        set_cell_border(cell)
        set_cell_margins(cell, top=200, bottom=200, start=220, end=220)
        shade_cell(cell, NAVY)

    left = table.cell(0, 0)
    p = clear_cell(left)
    set_paragraph_spacing(p, before=0, after=4, line=1.0)
    r = p.add_run("姓名 NAME")
    set_run_font(r, size=24, color=WHITE, bold=True)
    p2 = left.add_paragraph()
    set_paragraph_spacing(p2, before=0, after=3, line=1.0)
    r2 = p2.add_run("计算机视觉算法工程师 | 边缘 AI | 智能安防")
    set_run_font(r2, size=10.5, color="D7ECFF", bold=True)
    p3 = left.add_paragraph()
    set_paragraph_spacing(p3, before=2, after=0, line=1.0)
    r3 = p3.add_run("手机：138-0000-0000    邮箱：name@email.com    GitHub：github.com/yourname")
    set_run_font(r3, size=8.5, color="C6D7E5")

    right = table.cell(0, 1)
    p = clear_cell(right)
    p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    set_paragraph_spacing(p, before=0, after=5, line=1.0)
    r = p.add_run("目标岗位")
    set_run_font(r, size=9, color="C6D7E5")
    p2 = right.add_paragraph()
    p2.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    set_paragraph_spacing(p2, before=0, after=5, line=1.0)
    r2 = p2.add_run("视觉算法 / 图像算法")
    set_run_font(r2, size=13, color=WHITE, bold=True)
    p3 = right.add_paragraph()
    p3.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    set_paragraph_spacing(p3, before=0, after=0, line=1.0)
    r3 = p3.add_run("所在地：城市  |  到岗：可面议")
    set_run_font(r3, size=8.5, color="C6D7E5")
    add_para(doc, "", size=2, after=3)


def add_footer(section):
    footer = section.footer
    p = footer.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    set_paragraph_spacing(p, after=0, line=1.0)
    r = p.add_run("Resume Template - Replace placeholders before sending")
    set_run_font(r, size=7.5, color="98A5B3")


def build_doc():
    doc = Document()
    section = set_page(doc)
    setup_styles(doc)
    add_footer(section)

    add_header(doc)

    add_section_title(doc, "个人定位", "3 行内让 HR 判断你匹配什么岗位")
    add_mixed_para(
        doc,
        [
            {"text": "一句话定位：", "bold": True, "size": 9.4, "color": NAVY},
            {"text": "具备计算机视觉、视频处理与边缘端部署经验，能独立完成从摄像头采集、模型推理、状态机判断到告警联动的工程闭环。", "size": 9.4, "color": INK},
        ],
        after=3,
        line=1.08,
    )
    add_highlight_cards(doc)

    add_section_title(doc, "核心技能", "关键词前置，方便 ATS 和 HR 快速扫描")
    skill_table = doc.add_table(rows=4, cols=2)
    skill_table.autofit = False
    set_table_width(skill_table, 100)
    skill_rows = [
        ("视觉算法", "OpenCV、人体检测、姿态估计、关键点特征提取、ROI 裁剪、NMS 后处理、OSD 可视化调试"),
        ("模型部署", "TensorFlow Lite、ONNX/ONNXRuntime、RDK X5/Hobot DNN、端侧推理、性能优化"),
        ("工程能力", "Python、C/C++、Linux、MQTT、TCP/IP、日志定位、模块化服务设计"),
        ("加分方向", "视频流处理、智能安防、边缘 AI、嵌入式开发、实时系统调参"),
    ]
    for i, (label, value) in enumerate(skill_rows):
        cells = skill_table.rows[i].cells
        for c in cells:
            set_cell_border(c, color="E3EBF2", size="6", val="single")
            set_cell_margins(c, top=75, bottom=75, start=110, end=110)
            shade_cell(c, LIGHT_GRAY if i % 2 == 0 else WHITE)
        add_cell_text(cells[0], label, size=9.1, color=NAVY, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER)
        add_cell_text(cells[1], value, size=8.9, color=INK)
    add_para(doc, "", size=2, after=2)
    add_tag_table(doc, ["MoveNet", "FCOS", "OpenCV", "TFLite", "MQTT", "RDK X5", "姿态估计", "边缘 AI", "视频处理", "智能安防"])

    add_section_title(doc, "项目经历", "用 技术动作 + 难点 + 结果 写，不写流水账")
    add_project_block(
        doc,
        "项目一：基于视觉姿态估计的边缘端跌倒检测系统",
        "视觉算法 / 边缘端开发 | Python / OpenCV / MoveNet / TFLite / MQTT / RDK X5",
        "面向居家看护与安全监测场景，构建端侧实时跌倒检测系统，以摄像头视频流为输入，通过人体检测、姿态估计、时序状态机和告警联动完成完整闭环。",
        [
            "完成摄像头采集、图像格式转换、人体检测后处理、主目标筛选与 ROI 裁剪，搭建稳定的视频感知链路。",
            "集成 MoveNet 姿态估计模型，提取 17 个关键点并计算躯干倾角、中心下移、人体框横向变化等跌倒证据。",
            "设计“正常 - 预跌倒 - 下落 - 落地 - 跌倒确认 - 恢复站立”状态机，降低弯腰、坐下等动作误报。",
            "通过 MQTT 上报 fall_detected / standing_recovery 事件，联动语音确认、提示音和紧急告警模块。",
        ],
        "形成从视觉感知、模型推理、事件判断到告警处置的完整闭环，可突出计算机视觉、边缘部署和智能安防落地能力。",
    )
    add_project_block(
        doc,
        "项目二：工业安防云台监控系统",
        "开发工程师 | STM32 / Python / OpenCV / RTSP / MQTT / Qt",
        "面向工业监控场景，实现云台控制、视频采集传输、异常识别与远程管理，覆盖端侧设备控制和上位机平台联动。",
        [
            "实现 Pan/Tilt/Zoom 云台控制、预置点巡航和手动控制，通过 RS485 串口与 Pelco-D/P 协议下发指令。",
            "搭建 RTSP/H.264 视频预览链路，为实时监控、异常识别和事件回放提供视频基础。",
            "基于 OpenCV 完成运动检测、区域入侵和越界判断，并通过 MQTT 上报状态与报警事件。",
        ],
        "体现嵌入式控制、视频处理、图像分析和系统集成能力；建议补充延迟、帧率、误报率等实测指标。",
    )

    add_section_title(doc, "教育背景", "简洁即可，技术岗重点仍是技能与项目")
    add_mixed_para(
        doc,
        [
            {"text": "金陵科技学院 - 信息与计算科学 - 本科", "bold": True, "size": 9.5, "color": NAVY},
            {"text": "    20XX.09 - 20XX.06", "size": 8.8, "color": MUTED},
        ],
        after=1,
    )
    add_para(doc, "主修课程：数字图像处理、数据结构、算法分析与设计、操作系统、计算机网络、数据库原理、C/C++ 程序设计、Python 程序设计等。", size=8.9, after=3)

    add_section_title(doc, "证书 / 竞赛 / 荣誉", "没有就保留 1-2 项最强内容")
    add_real_bullet(doc, "CET-4 / CET-6 / 计算机等级考试 / 软件设计师 / 蓝桥杯 / 数学建模等（按真实情况替换）。", size=8.8, after=1)
    add_real_bullet(doc, "奖学金、优秀学生、创新创业项目、课程设计优秀作品等（只保留和岗位相关或含金量高的）。", size=8.8, after=3)

    add_section_title(doc, "填写提示", "投递前删除本栏也可以")
    tips = doc.add_table(rows=1, cols=1)
    set_table_width(tips, 100)
    cell = tips.cell(0, 0)
    set_cell_border(cell, color="DCE7F2", size="8", val="single")
    set_cell_margins(cell, top=120, bottom=120, start=160, end=160)
    shade_cell(cell, "FFF9E8")
    p = clear_cell(cell)
    set_paragraph_spacing(p, after=3, line=1.08)
    r = p.add_run("HR 最吃这一套：岗位关键词前置；项目用“我做了什么技术动作 + 解决了什么问题 + 产生什么结果”；能量化就写数字，不能量化就写闭环、稳定性、实时性、误报控制。")
    set_run_font(r, size=8.8, color="5C4800")

    doc.save(DOCX_OUT)
    return DOCX_OUT


if __name__ == "__main__":
    print(build_doc())
