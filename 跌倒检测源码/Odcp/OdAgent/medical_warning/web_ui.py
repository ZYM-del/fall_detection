# -*- coding: utf-8 -*-
"""
医疗提醒简易可视化界面 - 整合儿童看护（喝水、换尿不湿）
"""
import argparse
import datetime
import html
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs

try:
    from .schedule_manager import ScheduleManager
except ImportError:
    from schedule_manager import ScheduleManager


class MedicalWarningWebUIHandler(BaseHTTPRequestHandler):
    schedule_manager = None

    def do_GET(self):
        if self.path != "/":
            self.send_error(404)
            return
        self._send_html(self._render_homepage())

    def do_POST(self):
        content_length = int(self.headers.get("Content-Length", "0"))
        raw_body = self.rfile.read(content_length).decode("utf-8")
        data = parse_qs(raw_body)

        if self.path == "/medicine/add":
            self.schedule_manager.add_medicine_schedule(
                medicine_name=self._field(data, "medicine_name"),
                time=self._field(data, "time"),
                dosage=self._field(data, "dosage"),
                instructions=self._field(data, "instructions"),
            )
        elif self.path == "/drink/add":
            self.schedule_manager.add_drink_schedule(
                drink_name=self._field(data, "drink_name"),
                time=self._field(data, "time"),
                quantity=self._field(data, "quantity"),
                instructions=self._field(data, "instructions"),
            )
        elif self.path == "/drink/update":
            self._update_drink(data)
        elif self.path == "/drink/toggle":
            self._toggle_drink(data)
        elif self.path == "/drink/mark_drunk":
            self.schedule_manager.mark_drink_consumed(
                drink_name=self._field(data, "drink_name"),
                scheduled_time=self._field(data, "scheduled_time"),
                confirmed_by="web",
            )
        elif self.path == "/diaper/add":
            self.schedule_manager.add_diaper_schedule(
                diaper_type=self._field(data, "diaper_type"),
                time=self._field(data, "time"),
                description=self._field(data, "description"),
            )
        elif self.path == "/diaper/update":
            self._update_diaper(data)
        elif self.path == "/diaper/toggle":
            self._toggle_diaper(data)
        elif self.path == "/diaper/mark_done":
            self.schedule_manager.mark_diaper_changed(
                diaper_type=self._field(data, "diaper_type"),
                scheduled_time=self._field(data, "scheduled_time"),
                confirmed_by="web",
            )
        elif self.path == "/medicine/toggle":
            self._toggle_medicine(data)
        elif self.path == "/medicine/update":
            self._update_medicine(data)
        elif self.path == "/medicine/delete":
            self.schedule_manager.delete_medicine_schedule(self._int_field(data, "id"), hard_delete=True)
        elif self.path == "/drink/delete":
            self.schedule_manager.delete_drink_schedule(self._int_field(data, "id"), hard_delete=True)
        elif self.path == "/diaper/delete":
            self.schedule_manager.delete_diaper_schedule(self._int_field(data, "id"), hard_delete=True)
        else:
            self.send_error(404)
            return

        self.send_response(303)
        self.send_header("Location", "/")
        self.end_headers()

    def log_message(self, format, *args):
        return

    def _toggle_medicine(self, data):
        schedule_id = self._int_field(data, "id")
        current = self.schedule_manager.get_medicine_schedule(schedule_id)
        if current is not None:
            self.schedule_manager.update_medicine_schedule(schedule_id, is_active=not bool(current["is_active"]))

    def _toggle_drink(self, data):
        schedule_id = self._int_field(data, "id")
        current = self.schedule_manager.get_drink_schedule(schedule_id)
        if current is not None:
            self.schedule_manager.update_drink_schedule(schedule_id, is_active=not bool(current["is_active"]))

    def _toggle_diaper(self, data):
        schedule_id = self._int_field(data, "id")
        current = self.schedule_manager.get_diaper_schedule(schedule_id)
        if current is not None:
            self.schedule_manager.update_diaper_schedule(schedule_id, is_active=not bool(current["is_active"]))

    def _update_medicine(self, data):
        schedule_id = self._int_field(data, "id")
        current = self.schedule_manager.get_medicine_schedule(schedule_id)
        if current is None:
            return
        self.schedule_manager.update_medicine_schedule(
            schedule_id,
            medicine_name=self._field(data, "medicine_name") or current["medicine_name"],
            time=self._field(data, "time") or current["time"],
            dosage=self._field(data, "dosage"),
            instructions=self._field(data, "instructions"),
            is_active=bool(current["is_active"]),
        )

    def _update_drink(self, data):
        schedule_id = self._int_field(data, "id")
        current = self.schedule_manager.get_drink_schedule(schedule_id)
        if current is None:
            return
        self.schedule_manager.update_drink_schedule(
            schedule_id,
            drink_name=self._field(data, "drink_name") or current["drink_name"],
            time=self._field(data, "time") or current["time"],
            quantity=self._field(data, "quantity"),
            instructions=self._field(data, "instructions"),
            is_active=bool(current["is_active"]),
        )

    def _update_diaper(self, data):
        schedule_id = self._int_field(data, "id")
        current = self.schedule_manager.get_diaper_schedule(schedule_id)
        if current is None:
            return
        self.schedule_manager.update_diaper_schedule(
            schedule_id,
            diaper_type=self._field(data, "diaper_type") or current["diaper_type"],
            time=self._field(data, "time") or current["time"],
            description=self._field(data, "description"),
            is_active=bool(current["is_active"]),
        )

    def _field(self, data, key):
        return data.get(key, [""])[0].strip()

    def _int_field(self, data, key):
        value = self._field(data, key)
        return int(value) if value else 0

    def _send_html(self, content):
        encoded = content.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(encoded)))
        self.end_headers()
        self.wfile.write(encoded)

    def _render_rows(self, rows, columns, row_renderer):
        if not rows:
            colspan = len(columns)
            return f"<tr><td colspan='{colspan}'>暂无数据</td></tr>"
        return "".join(row_renderer(row) for row in rows)

    def _render_homepage(self):
        today = datetime.date.today().strftime("%Y-%m-%d")
        now_str = datetime.datetime.now().strftime("%H:%M")
        medicines = self.schedule_manager.list_medicine_schedules(active_only=False)
        drinks = self.schedule_manager.list_drink_schedules(active_only=False)
        diaper_schedules = self.schedule_manager.list_diaper_schedules(active_only=False)
        medicine_records = self.schedule_manager.list_medicine_records(today)
        drink_records = self.schedule_manager.list_drink_records(today)
        diaper_records = self.schedule_manager.list_diaper_records(today)
        pending_items = self._build_pending_items(now_str)

        medicine_rows = self._render_rows(
            medicines,
            ["ID", "药名", "时间", "剂量", "说明", "状态", "操作"],
            lambda row: f"""
                <tr>
                    <td>{row['id']}</td>
                    <td>{html.escape(row['medicine_name'])}</td>
                    <td>{html.escape(row['time'])}</td>
                    <td>{html.escape(row['dosage'] or '')}</td>
                    <td>{html.escape(row['instructions'] or '')}</td>
                    <td>{'启用' if row['is_active'] else '停用'}</td>
                    <td>
                        <form method='post' action='/medicine/toggle' class='inline-form'>
                            <input type='hidden' name='id' value='{row['id']}'>
                            <button type='submit'>{'停用' if row['is_active'] else '启用'}</button>
                        </form>
                        <form method='post' action='/medicine/delete' class='inline-form'>
                            <input type='hidden' name='id' value='{row['id']}'>
                            <button type='submit'>删除</button>
                        </form>
                        <form method='post' action='/medicine/mark_taken' class='inline-form'>
                            <input type='hidden' name='medicine_name' value='{html.escape(row['medicine_name'], quote=True)}'>
                            <input type='hidden' name='scheduled_time' value='{html.escape(row['time'], quote=True)}'>
                            <button type='submit'>✅ 已服药</button>
                        </form>
                    </td>
                </tr>
                <tr>
                    <td colspan='7'>
                        <form method='post' action='/medicine/update' class='edit-form'>
                            <input type='hidden' name='id' value='{row['id']}'>
                            <div class='edit-grid'>
                                <input name='medicine_name' value='{html.escape(row['medicine_name'], quote=True)}' placeholder='药品名称' required>
                                <input name='time' type='time' value='{html.escape(row['time'], quote=True)}' required>
                                <input name='dosage' value='{html.escape(row['dosage'] or '', quote=True)}' placeholder='剂量'>
                                <input name='instructions' value='{html.escape(row['instructions'] or '', quote=True)}' placeholder='说明'>
                                <button type='submit'>保存修改</button>
                            </div>
                        </form>
                    </td>
                </tr>
            """,
        )

        drink_rows = self._render_rows(
            drinks,
            ["ID", "饮品", "时间", "数量", "说明", "状态", "操作"],
            lambda row: f"""
                <tr>
                    <td>{row['id']}</td>
                    <td>{html.escape(row['drink_name'])}</td>
                    <td>{html.escape(row['time'])}</td>
                    <td>{html.escape(row['quantity'] or '')}</td>
                    <td>{html.escape(row['instructions'] or '')}</td>
                    <td>{'启用' if row['is_active'] else '停用'}</td>
                    <td>
                        <form method='post' action='/drink/toggle' class='inline-form'>
                            <input type='hidden' name='id' value='{row['id']}'>
                            <button type='submit'>{'停用' if row['is_active'] else '启用'}</button>
                        </form>
                        <form method='post' action='/drink/delete' class='inline-form'>
                            <input type='hidden' name='id' value='{row['id']}'>
                            <button type='submit'>删除</button>
                        </form>
                        <form method='post' action='/drink/mark_drunk' class='inline-form'>
                            <input type='hidden' name='drink_name' value='{html.escape(row['drink_name'], quote=True)}'>
                            <input type='hidden' name='scheduled_time' value='{html.escape(row['time'], quote=True)}'>
                            <button type='submit'>✅ 已喝水</button>
                        </form>
                    </td>
                </tr>
                <tr>
                    <td colspan='7'>
                        <form method='post' action='/drink/update' class='edit-form'>
                            <input type='hidden' name='id' value='{row['id']}'>
                            <div class='edit-grid'>
                                <input name='drink_name' value='{html.escape(row['drink_name'], quote=True)}' placeholder='饮品名称' required>
                                <input name='time' type='time' value='{html.escape(row['time'], quote=True)}' required>
                                <input name='quantity' value='{html.escape(row['quantity'] or '', quote=True)}' placeholder='数量'>
                                <input name='instructions' value='{html.escape(row['instructions'] or '', quote=True)}' placeholder='说明'>
                                <button type='submit'>保存修改</button>
                            </div>
                        </form>
                    </td>
                </tr>
            """,
        )

        diaper_rows = self._render_rows(
            diaper_schedules,
            ["ID", "类型", "时间", "描述", "状态", "操作"],
            lambda row: f"""
                <tr>
                    <td>{row['id']}</td>
                    <td>{html.escape(row['diaper_type'])}</td>
                    <td>{html.escape(row['time'])}</td>
                    <td>{html.escape(row['description'] or '')}</td>
                    <td>{'启用' if row['is_active'] else '停用'}</td>
                    <td>
                        <form method='post' action='/diaper/toggle' class='inline-form'>
                            <input type='hidden' name='id' value='{row['id']}'>
                            <button type='submit'>{'停用' if row['is_active'] else '启用'}</button>
                        </form>
                        <form method='post' action='/diaper/delete' class='inline-form'>
                            <input type='hidden' name='id' value='{row['id']}'>
                            <button type='submit'>删除</button>
                        </form>
                        <form method='post' action='/diaper/mark_done' class='inline-form'>
                            <input type='hidden' name='diaper_type' value='{html.escape(row['diaper_type'], quote=True)}'>
                            <input type='hidden' name='scheduled_time' value='{html.escape(row['time'], quote=True)}'>
                            <button type='submit'>✅ 已换</button>
                        </form>
                    </td>
                </tr>
                <tr>
                    <td colspan='6'>
                        <form method='post' action='/diaper/update' class='edit-form'>
                            <input type='hidden' name='id' value='{row['id']}'>
                            <div class='edit-grid'>
                                <select name='diaper_type' required>
                                    <option value='小便' {'selected' if row['diaper_type'] == '小便' else ''}>小便</option>
                                    <option value='大便' {'selected' if row['diaper_type'] == '大便' else ''}>大便</option>
                                    <option value='常规' {'selected' if row['diaper_type'] == '常规' else ''}>常规</option>
                                </select>
                                <input name='time' type='time' value='{html.escape(row['time'], quote=True)}' required>
                                <input name='description' value='{html.escape(row['description'] or '', quote=True)}' placeholder='描述'>
                                <button type='submit'>保存修改</button>
                            </div>
                        </form>
                    </td>
                </tr>
            """,
        )

        medicine_record_rows = self._render_rows(
            medicine_records,
            ["药名", "日期", "计划时间", "确认时间", "确认方式"],
            lambda row: f"""
                <tr>
                    <td>{html.escape(row['medicine_name'])}</td>
                    <td>{html.escape(row['date'])}</td>
                    <td>{html.escape(row['scheduled_time'])}</td>
                    <td>{html.escape(row['actual_time'] or '')}</td>
                    <td>{html.escape(row['confirmed_by'] or '')}</td>
                </tr>
            """,
        )

        drink_record_rows = self._render_rows(
            drink_records,
            ["饮品", "日期", "计划时间", "实际时间", "确认人"],
            lambda row: f"""
                <tr>
                    <td>{html.escape(row['drink_name'])}</td>
                    <td>{html.escape(row['date'])}</td>
                    <td>{html.escape(row['scheduled_time'])}</td>
                    <td>{html.escape(row['actual_time'] or '')}</td>
                    <td>{html.escape(row['confirmed_by'] or '')}</td>
                </tr>
            """,
        )

        diaper_record_rows = self._render_rows(
            diaper_records,
            ["类型", "日期", "计划时间", "完成时间", "确认人"],
            lambda row: f"""
                <tr>
                    <td>{html.escape(row['diaper_type'])}</td>
                    <td>{html.escape(row['date'])}</td>
                    <td>{html.escape(row['scheduled_time'])}</td>
                    <td>{html.escape(row['completed_time'] or '')}</td>
                    <td>{html.escape(row['confirmed_by'] or '')}</td>
                </tr>
            """,
        )

        pending_rows = self._render_rows(
            pending_items,
            ["时间", "类型", "名称", "详情"],
            lambda row: f"""
                <tr>
                    <td>{html.escape(row['time'])}</td>
                    <td>{html.escape(row['type'])}</td>
                    <td>{html.escape(row['name'])}</td>
                    <td>{html.escape(row['details'])}</td>
                </tr>
            """,
        )

        return f"""
<!doctype html>
<html lang="zh-CN">
<head>
    <meta charset="utf-8">
    <title>👶 儿童照护提醒</title>
    <style>
        * {{
            margin: 0;
            padding: 0;
            box-sizing: border-box;
        }}
        body {{
            font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;
            margin: 24px;
            background: linear-gradient(135deg, #fdfbfb 0%, #ebedee 100%);
            color: #1f2937;
        }}
        h1 {{
            text-align: center;
            font-size: 28px;
            margin-bottom: 24px;
            color: #6366f1;
        }}
        h2 {{
            font-size: 18px;
            margin-bottom: 12px;
            color: #374151;
        }}
        .grid {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(320px, 1fr));
            gap: 20px;
            margin-top: 20px;
        }}
        .card {{
            background: #fff;
            border-radius: 16px;
            padding: 20px;
            box-shadow: 0 4px 12px rgba(0, 0, 0, 0.1);
            transition: transform 0.2s;
        }}
        .card:hover {{
            transform: translateY(-2px);
        }}
        table {{
            width: 100%;
            border-collapse: collapse;
            margin-top: 12px;
        }}
        th, td {{
            border-bottom: 1px solid #e5e7eb;
            padding: 10px 8px;
            text-align: left;
            font-size: 14px;
            vertical-align: top;
        }}
        th {{
            background: #f3f4f6;
            font-weight: 600;
            color: #374151;
        }}
        tr:hover {{
            background: #f9fafb;
        }}
        form {{
            margin: 0;
        }}
        input, button, select {{
            width: 100%;
            padding: 10px 12px;
            margin-top: 8px;
            box-sizing: border-box;
            border-radius: 8px;
            border: 1px solid #d1d5db;
            font-size: 14px;
        }}
        input:focus, select:focus {{
            outline: none;
            border-color: #6366f1;
        }}
        button {{
            cursor: pointer;
            background: #6366f1;
            color: #fff;
            border: none;
            transition: background 0.2s;
        }}
        button:hover {{
            background: #4f46e5;
        }}
        .inline-form {{
            display: inline-block;
            width: auto;
            margin-right: 6px;
            margin-bottom: 6px;
        }}
        .inline-form button {{
            width: auto;
            padding: 6px 12px;
            margin-top: 0;
        }}
        .inline-form button:first-of-type {{
            background: #10b981;
        }}
        .inline-form button:nth-of-type(2) {{
            background: #f59e0b;
        }}
        .inline-form button:last-of-type {{
            background: #ef4444;
        }}
        .edit-form {{
            width: 100%;
        }}
        .edit-grid {{
            display: grid;
            grid-template-columns: 1.2fr 1fr 1.6fr auto;
            gap: 8px;
            align-items: center;
        }}
        .edit-grid input,
        .edit-grid select,
        .edit-grid button {{
            margin-top: 0;
        }}
        .meta {{
            color: #6b7280;
            font-size: 14px;
            margin-bottom: 8px;
        }}
        .pending-card {{
            background: linear-gradient(135deg, #fef3c7 0%, #fde68a 100%);
        }}
        .medicine-card {{
            border-left: 4px solid #6366f1;
        }}
        .drink-card {{
            border-left: 4px solid #3b82f6;
        }}
        .diaper-card {{
            border-left: 4px solid #10b981;
        }}
        .status-active {{
            color: #10b981;
            font-weight: 600;
        }}
        .status-inactive {{
            color: #ef4444;
            font-weight: 600;
        }}
    </style>
</head>
<body>
    <h1>👶 儿童照护提醒</h1>
    <div class="meta">📅 今天: {today} | ⏰ 当前时间: {now_str}</div>

    <section class="card pending-card">
        <h2>⏰ 待完成任务</h2>
        <table>
            <thead>
                <tr>
                    <th>时间</th><th>类型</th><th>名称</th><th>详情</th>
                </tr>
            </thead>
            <tbody>{pending_rows}</tbody>
        </table>
    </section>

    <div class="grid">
        <section class="card medicine-card">
            <h2>💊 添加药品提醒</h2>
            <form method="post" action="/medicine/add">
                <input name="medicine_name" placeholder="药品名称" required>
                <input name="time" type="time" required>
                <input name="dosage" placeholder="剂量, 例如: 1片">
                <input name="instructions" placeholder="说明, 例如: 饭后服用">
                <button type="submit">添加药品提醒</button>
            </form>
        </section>

        <section class="card drink-card">
            <h2>💧 添加喝水提醒</h2>
            <form method="post" action="/drink/add">
                <input name="drink_name" placeholder="饮品名称" required>
                <input name="time" type="time" required>
                <input name="quantity" placeholder="数量, 例如: 100ml">
                <input name="instructions" placeholder="说明, 例如: 饭后饮用">
                <button type="submit">添加喝水提醒</button>
            </form>
        </section>
    </div>

    <div class="grid">
        <section class="card diaper-card">
            <h2>💩 添加换尿不湿提醒</h2>
            <form method="post" action="/diaper/add">
                <select name="diaper_type" required>
                    <option value="小便">小便</option>
                    <option value="大便">大便</option>
                    <option value="常规">常规</option>
                </select>
                <input name="time" type="time" required>
                <input name="description" placeholder="描述, 例如: 醒来后">
                <button type="submit">添加换尿不湿提醒</button>
            </form>
        </section>
    </div>

    <section class="card medicine-card">
        <h2>💊 药品日程</h2>
        <table>
            <thead>
                <tr>
                    <th>ID</th><th>药名</th><th>时间</th><th>剂量</th><th>说明</th><th>状态</th><th>操作</th>
                </tr>
            </thead>
            <tbody>{medicine_rows}</tbody>
        </table>
    </section>

    <section class="card drink-card">
        <h2>💧 喝水日程</h2>
        <table>
            <thead>
                <tr>
                    <th>ID</th><th>饮品</th><th>时间</th><th>数量</th><th>说明</th><th>状态</th><th>操作</th>
                </tr>
            </thead>
            <tbody>{drink_rows}</tbody>
        </table>
    </section>

    <section class="card diaper-card">
        <h2>💩 换尿不湿日程</h2>
        <table>
            <thead>
                <tr>
                    <th>ID</th><th>类型</th><th>时间</th><th>描述</th><th>状态</th><th>操作</th>
                </tr>
            </thead>
            <tbody>{diaper_rows}</tbody>
        </table>
    </section>

    <div class="grid">
        <section class="card">
            <h2>💊 今日服药记录</h2>
            <table>
                <thead>
                    <tr>
                        <th>药名</th><th>日期</th><th>计划时间</th><th>确认时间</th><th>确认方式</th>
                    </tr>
                </thead>
                <tbody>{medicine_record_rows}</tbody>
            </table>
        </section>

        <section class="card">
            <h2>💧 今日喝水记录</h2>
            <table>
                <thead>
                    <tr>
                        <th>饮品</th><th>日期</th><th>计划时间</th><th>实际时间</th><th>确认人</th>
                    </tr>
                </thead>
                <tbody>{drink_record_rows}</tbody>
            </table>
        </section>

        <section class="card">
            <h2>💩 今日换尿不湿记录</h2>
            <table>
                <thead>
                    <tr>
                        <th>类型</th><th>日期</th><th>计划时间</th><th>完成时间</th><th>确认人</th>
                    </tr>
                </thead>
                <tbody>{diaper_record_rows}</tbody>
            </table>
        </section>
    </div>
</body>
</html>
        """

    def _build_pending_items(self, now_str):
        pending_items = []
        
        # 获取待完成的喝水任务
        pending_drink_slots = {
            (item["drink_name"], item["time"]): item
            for item in self.schedule_manager.get_pending_drink_tasks()
        }

        for row in self.schedule_manager.list_drink_schedules(active_only=True):
            key = (row["drink_name"], row["time"])
            if key in pending_drink_slots:
                pending_items.append({
                    "time": row["time"],
                    "type": "💧 喝水",
                    "name": row["drink_name"],
                    "details": f"{row['quantity'] or ''} {row['instructions'] or ''}".strip(),
                })

        # 获取待完成的换尿不湿任务
        for row in self.schedule_manager.list_diaper_schedules(active_only=True):
            if row["time"] <= now_str and not self.schedule_manager.is_diaper_completed(row["diaper_type"], row["time"]):
                pending_items.append({
                    "time": row["time"],
                    "type": "💩 换尿不湿",
                    "name": row["diaper_type"],
                    "details": row["description"] or "",
                })

        # 获取待完成的药品任务
        for row in self.schedule_manager.list_medicine_schedules(active_only=True):
            if row["time"] <= now_str and not self.schedule_manager.is_drink_completed(row["medicine_name"], row["time"]):
                pending_items.append({
                    "time": row["time"],
                    "type": "💊 药品",
                    "name": row["medicine_name"],
                    "details": f"{row['dosage'] or ''} {row['instructions'] or ''}".strip(),
                })

        pending_items.sort(key=lambda item: (item["time"], item["type"], item["name"]))
        return pending_items


def create_server(host: str, port: int, db_path: str = None):
    schedule_manager = ScheduleManager(db_path=db_path)
    MedicalWarningWebUIHandler.schedule_manager = schedule_manager
    return ThreadingHTTPServer((host, port), MedicalWarningWebUIHandler)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--db-path", default=None)
    args = parser.parse_args()

    server = create_server(args.host, args.port, args.db_path)
    print(f"儿童照护提醒界面运行在 http://{args.host}:{args.port}/")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
