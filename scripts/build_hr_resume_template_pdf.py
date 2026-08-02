from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas


ROOT = Path(r"D:\跌倒检测源码")
OUT_DIR = ROOT / "output" / "resume_template"
OUT_DIR.mkdir(parents=True, exist_ok=True)
OUTPUT = OUT_DIR / "HR高吸引力_视觉算法简历模板_预览.pdf"

FONT_NORMAL = r"C:\Windows\Fonts\msyh.ttc"
FONT_BOLD = r"C:\Windows\Fonts\msyhbd.ttc"
pdfmetrics.registerFont(TTFont("CN", FONT_NORMAL))
pdfmetrics.registerFont(TTFont("CN-Bold", FONT_BOLD))

W, H = A4
MX = 38
RIGHT = W - MX
CW = RIGHT - MX

NAVY = colors.HexColor("#173B57")
BLUE = colors.HexColor("#1E73BE")
CYAN = colors.HexColor("#26A6D1")
INK = colors.HexColor("#202A33")
MUTED = colors.HexColor("#657583")
LIGHT_BLUE = colors.HexColor("#EAF4FF")
LIGHT_CYAN = colors.HexColor("#E9FBFF")
LIGHT_GRAY = colors.HexColor("#F4F7FA")
MID_GRAY = colors.HexColor("#D9E2EC")
GOLD_BG = colors.HexColor("#FFF7E0")
GOLD = colors.HexColor("#7A5A00")


def tw(text, font="CN", size=9):
    return pdfmetrics.stringWidth(text, font, size)


def wrap(text, width, font="CN", size=9):
    lines, cur = [], ""
    for ch in text:
        if ch == "\n":
            lines.append(cur)
            cur = ""
            continue
        trial = cur + ch
        if not cur or tw(trial, font, size) <= width:
            cur = trial
        else:
            lines.append(cur.rstrip())
            cur = ch.lstrip()
    if cur:
        lines.append(cur.rstrip())
    return lines


def draw_text(c, text, x, y, width, font="CN", size=9, leading=12, color=INK):
    c.setFont(font, size)
    c.setFillColor(color)
    for line in wrap(text, width, font, size):
        c.drawString(x, y, line)
        y -= leading
    return y


def section(c, title, y, note=None):
    y -= 8
    c.setFillColor(BLUE)
    c.roundRect(MX, y - 9, 4, 18, 2, stroke=0, fill=1)
    c.setFillColor(NAVY)
    c.setFont("CN-Bold", 12)
    c.drawString(MX + 12, y - 4, title)
    if note:
        c.setFont("CN", 8)
        c.setFillColor(MUTED)
        c.drawString(MX + 88, y - 3, note)
    c.setStrokeColor(MID_GRAY)
    c.setLineWidth(0.6)
    c.line(MX + 210, y, RIGHT, y)
    return y - 22


def bullet(c, text, y, x=MX, width=CW, size=8.55, leading=11.5):
    c.setFillColor(BLUE)
    c.setFont("CN-Bold", size)
    c.drawString(x, y, "-")
    return draw_text(c, text, x + 12, y, width - 12, "CN", size, leading, INK) - 1


def chip(c, text, x, y, fill=LIGHT_BLUE):
    w = tw(text, "CN", 8.1) + 13
    c.setFillColor(fill)
    c.roundRect(x, y - 4, w, 15, 6, stroke=0, fill=1)
    c.setFillColor(NAVY)
    c.setFont("CN", 8.1)
    c.drawString(x + 6, y, text)
    return x + w + 6


def cards(c, y):
    gap = 8
    w = (CW - gap * 2) / 3
    data = [
        ("定位清晰", "岗位方向、技术栈、业务场景一眼可见"),
        ("项目强证据", "用算法动作 + 工程难点 + 结果闭环表达"),
        ("HR 友好", "关键词前置，版式清爽，20 秒可扫读"),
    ]
    for i, (t, b) in enumerate(data):
        x = MX + i * (w + gap)
        c.setFillColor(LIGHT_CYAN if i == 1 else LIGHT_BLUE)
        c.roundRect(x, y - 48, w, 42, 7, stroke=0, fill=1)
        c.setFillColor(NAVY)
        c.setFont("CN-Bold", 9.4)
        c.drawString(x + 10, y - 20, t)
        draw_text(c, b, x + 10, y - 34, w - 18, "CN", 7.6, 10, MUTED)
    return y - 58


def page_resume(c):
    c.setFillColor(NAVY)
    c.rect(0, H - 110, W, 110, stroke=0, fill=1)
    c.setFillColor(colors.white)
    c.setFont("CN-Bold", 24)
    c.drawString(MX, H - 48, "姓名 NAME")
    c.setFont("CN", 10.5)
    c.setFillColor(colors.HexColor("#D7ECFF"))
    c.drawString(MX, H - 72, "计算机视觉算法工程师 | 边缘 AI | 智能安防")
    c.setFont("CN", 8.4)
    c.setFillColor(colors.HexColor("#C6D7E5"))
    c.drawString(MX, H - 94, "手机：138-0000-0000    邮箱：name@email.com    GitHub：github.com/yourname    城市：南京")
    c.setFillColor(colors.white)
    c.roundRect(RIGHT - 128, H - 68, 128, 30, 8, stroke=0, fill=1)
    c.setFillColor(NAVY)
    c.setFont("CN-Bold", 10.5)
    c.drawCentredString(RIGHT - 64, H - 56, "视觉算法方向")

    y = H - 136
    y = section(c, "个人定位", y, "3 行内让 HR 知道你是谁")
    y = draw_text(c, "具备计算机视觉、视频处理与边缘端部署经验，能独立完成从摄像头采集、模型推理、状态机判断到告警联动的工程闭环。", MX, y, CW, "CN", 9.2, 12.6)
    y = cards(c, y - 2)

    y = section(c, "核心技能", y, "关键词前置，方便 ATS 和 HR 扫描")
    rows = [
        ("视觉算法", "OpenCV、人体检测、姿态估计、关键点特征提取、ROI 裁剪、NMS 后处理、OSD 可视化调试"),
        ("模型部署", "TensorFlow Lite、ONNX/ONNXRuntime、RDK X5/Hobot DNN、端侧推理、性能优化"),
        ("工程能力", "Python、C/C++、Linux、MQTT、TCP/IP、日志定位、模块化服务设计"),
    ]
    for label, value in rows:
        c.setFillColor(LIGHT_GRAY)
        c.roundRect(MX, y - 16, 64, 17, 3, stroke=0, fill=1)
        c.setFillColor(NAVY)
        c.setFont("CN-Bold", 8.7)
        c.drawCentredString(MX + 32, y - 11, label)
        y = draw_text(c, value, MX + 76, y - 3, CW - 76, "CN", 8.55, 11.2, INK) - 2
    y -= 10
    x = MX
    for tag in ["MoveNet", "FCOS", "OpenCV", "TFLite", "MQTT", "RDK X5", "姿态估计", "边缘 AI", "视频处理", "智能安防"]:
        nx = x + tw(tag, "CN", 8.1) + 19
        if nx > RIGHT:
            x, y = MX, y - 18
        x = chip(c, tag, x, y)
    y -= 26

    y = section(c, "项目经历", y, "技术动作 + 难点 + 结果，不写流水账")
    c.setFont("CN-Bold", 10.2)
    c.setFillColor(NAVY)
    c.drawString(MX, y, "项目一：基于视觉姿态估计的边缘端跌倒检测系统")
    c.setFont("CN", 8)
    c.setFillColor(MUTED)
    c.drawRightString(RIGHT, y, "Python / OpenCV / MoveNet / TFLite / MQTT / RDK X5")
    y -= 14
    y = draw_text(c, "面向居家看护与安全监测场景，构建端侧实时跌倒检测系统，以摄像头视频流为输入，通过人体检测、姿态估计、时序状态机和告警联动完成完整闭环。", MX, y, CW, "CN", 8.7, 11.5)
    for b in [
        "完成摄像头采集、图像格式转换、人体检测后处理、主目标筛选与 ROI 裁剪，搭建稳定的视频感知链路。",
        "集成 MoveNet 姿态估计模型，提取 17 个关键点并计算躯干倾角、中心下移、人体框横向变化等跌倒证据。",
        "设计“正常 - 预跌倒 - 下落 - 落地 - 跌倒确认 - 恢复站立”状态机，降低弯腰、坐下等动作误报。",
        "通过 MQTT 上报 fall_detected / standing_recovery 事件，联动语音确认、提示音和紧急告警模块。",
    ]:
        y = bullet(c, b, y)
    c.setFillColor(LIGHT_BLUE)
    c.roundRect(MX, y - 28, CW, 23, 5, stroke=0, fill=1)
    draw_text(c, "成果/价值：形成从视觉感知、模型推理、事件判断到告警处置的完整闭环，突出计算机视觉、边缘部署和智能安防落地能力。", MX + 10, y - 18, CW - 20, "CN", 8.3, 10, NAVY)
    y -= 42
    c.setFont("CN-Bold", 10)
    c.setFillColor(NAVY)
    c.drawString(MX, y, "项目二：工业安防云台监控系统")
    c.setFont("CN", 8)
    c.setFillColor(MUTED)
    c.drawRightString(RIGHT, y, "STM32 / OpenCV / RTSP / MQTT / Qt")
    y -= 14
    y = draw_text(c, "实现云台控制、视频采集传输、异常识别与远程管理，覆盖端侧设备控制和上位机平台联动。", MX, y, CW, "CN", 8.7, 11.5)
    for b in [
        "实现 Pan/Tilt/Zoom 云台控制、预置点巡航和手动控制，通过 RS485 串口与 Pelco-D/P 协议下发指令。",
        "搭建 RTSP/H.264 视频预览链路，基于 OpenCV 完成运动检测、区域入侵和越界判断。",
    ]:
        y = bullet(c, b, y)

    y = section(c, "教育 / 荣誉", y, "控制篇幅，只放和岗位有关的强信息")
    c.setFont("CN-Bold", 9)
    c.setFillColor(NAVY)
    c.drawString(MX, y, "金陵科技学院 - 信息与计算科学 - 本科")
    c.setFont("CN", 8)
    c.setFillColor(MUTED)
    c.drawRightString(RIGHT, y, "20XX.09 - 20XX.06")
    y -= 13
    y = draw_text(c, "主修课程：数字图像处理、数据结构、算法分析与设计、操作系统、计算机网络、C/C++ 程序设计、Python 程序设计等。", MX, y, CW, "CN", 8.4, 11)
    y = bullet(c, "CET-4 / CET-6 / 软件设计师 / 蓝桥杯 / 数学建模 / 奖学金等（按真实情况替换）。", y, size=8.35, leading=11)

    c.setFont("CN", 7.5)
    c.setFillColor(MUTED)
    c.drawRightString(RIGHT, 24, "Page 1 - Resume Template")
    c.showPage()


def page_guide(c):
    c.setFillColor(NAVY)
    c.setFont("CN-Bold", 20)
    c.drawString(MX, H - 56, "填写指南：让 HR 觉得你“会做事、能落地、匹配岗位”")
    c.setStrokeColor(MID_GRAY)
    c.line(MX, H - 68, RIGHT, H - 68)
    y = H - 98

    y = section(c, "1. 项目 bullet 公式", y)
    formula = "动作动词 + 技术对象 + 难点/约束 + 结果/价值。例：设计跌倒检测状态机，融合姿态关键点、人体框横向变化和落地持续时间，降低弯腰/坐下场景误报。"
    y = draw_text(c, formula, MX, y, CW, "CN", 9.2, 13)
    y -= 10

    y = section(c, "2. 推荐动词库", y)
    words = ["设计", "搭建", "集成", "优化", "封装", "联调", "部署", "定位", "重构", "实现", "抽象", "验证"]
    x = MX
    for word in words:
        x = chip(c, word, x, y, LIGHT_CYAN)
    y -= 28

    y = section(c, "3. 量化指标建议", y)
    items = [
        ("视觉类", "FPS、延迟、检测准确率、误报率、漏报率、测试视频数量、关键场景覆盖数"),
        ("工程类", "端侧内存占用、CPU 占用、模型大小、启动时间、异常恢复时间、日志定位效率"),
        ("业务类", "告警响应时间、人工确认链路、误报减少、巡检效率提升、系统稳定运行时长"),
    ]
    for label, text in items:
        c.setFillColor(LIGHT_GRAY)
        c.roundRect(MX, y - 17, 70, 18, 4, stroke=0, fill=1)
        c.setFillColor(NAVY)
        c.setFont("CN-Bold", 8.8)
        c.drawCentredString(MX + 35, y - 12, label)
        y = draw_text(c, text, MX + 82, y - 4, CW - 82, "CN", 8.7, 12, INK) - 3
    y -= 8

    y = section(c, "4. 投递前最后检查", y)
    checks = [
        "把“姓名 / 电话 / 邮箱 / GitHub / 城市 / 时间”全部替换真实信息。",
        "每个项目至少 3 条 bullet，其中 1 条写算法/技术细节，1 条写工程部署，1 条写结果价值。",
        "不要保留“待补充”“请根据实际填写”等模板文字。",
        "如果没有准确率/FPS，不要硬编数字；可以写“完成闭环”“支持实时调试”“降低误报逻辑”。",
        "同一岗位只保留最匹配的 2-3 个项目，弱项目宁可删掉。",
    ]
    for ck in checks:
        y = bullet(c, ck, y, size=8.9, leading=12)

    c.setFillColor(GOLD_BG)
    c.roundRect(MX, y - 48, CW, 40, 7, stroke=0, fill=1)
    draw_text(c, "一句话原则：HR 不会研究你的代码，所以简历要替他总结“你解决了什么问题、用了什么技术、结果为什么值得面试”。", MX + 12, y - 24, CW - 24, "CN-Bold", 9.2, 12, GOLD)

    c.setFont("CN", 7.5)
    c.setFillColor(MUTED)
    c.drawRightString(RIGHT, 24, "Page 2 - Editing Guide")
    c.showPage()


def build():
    c = canvas.Canvas(str(OUTPUT), pagesize=A4)
    c.setTitle("HR高吸引力_视觉算法简历模板_预览")
    page_resume(c)
    page_guide(c)
    c.save()
    return OUTPUT


if __name__ == "__main__":
    print(build())
