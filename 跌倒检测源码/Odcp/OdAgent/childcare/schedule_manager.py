# -*- coding: utf-8 -*-
"""
儿童喝水换尿不湿日程管理器
"""
import sqlite3
import datetime
import os
from typing import List, Dict, Optional
import logging

try:
    from apscheduler.schedulers.background import BackgroundScheduler
except ImportError:
    BackgroundScheduler = None


class ScheduleManager:
    """日程管理核心类"""
    
    def __init__(self, db_path: str = None):
        if db_path is None:
            db_path = os.path.join(os.path.dirname(__file__), 'childcare_schedules.db')
        
        self.db_path = db_path
        self.scheduler = BackgroundScheduler() if BackgroundScheduler else None
        self.logger = logging.getLogger(__name__)
        self._init_database()
        
    def _init_database(self):
        """初始化数据库"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            
            # 药品日程表
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS medicine_schedules (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    medicine_name TEXT NOT NULL,
                    time TEXT NOT NULL,
                    dosage TEXT,
                    instructions TEXT,
                    is_active BOOLEAN DEFAULT 1,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            ''')
            
            # 药品服用记录
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS medicine_records (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    medicine_name TEXT NOT NULL,
                    date TEXT NOT NULL,
                    scheduled_time TEXT NOT NULL,
                    actual_time TEXT,
                    confirmed_by TEXT DEFAULT 'voice',
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            ''')
            
            # 喝水日程表
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS drink_schedules (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    drink_name TEXT NOT NULL,
                    time TEXT NOT NULL,
                    quantity TEXT,
                    instructions TEXT,
                    is_active BOOLEAN DEFAULT 1,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            ''')
            
            # 喝水记录
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS drink_records (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    drink_name TEXT NOT NULL,
                    date TEXT NOT NULL,
                    scheduled_time TEXT NOT NULL,
                    actual_time TEXT,
                    confirmed_by TEXT DEFAULT 'voice',
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            ''')
            
            # 换尿不湿日程表
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS diaper_schedules (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    diaper_type TEXT NOT NULL,
                    time TEXT NOT NULL,
                    description TEXT,
                    is_active BOOLEAN DEFAULT 1,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            ''')
            
            # 换尿不湿记录
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS diaper_records (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    diaper_type TEXT NOT NULL,
                    date TEXT NOT NULL,
                    scheduled_time TEXT NOT NULL,
                    completed_time TEXT,
                    confirmed_by TEXT DEFAULT 'voice',
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            ''')
            
            conn.commit()
    
    def add_medicine_schedule(self, medicine_name: str, time: str, dosage: str = "", instructions: str = "") -> bool:
        """添加药品日程"""
        try:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.cursor()
                cursor.execute('''
                    INSERT INTO medicine_schedules (medicine_name, time, dosage, instructions)
                    VALUES (?, ?, ?, ?)
                ''', (medicine_name, time, dosage, instructions))
                conn.commit()
                return True
        except Exception as e:
            self.logger.error(f"添加药品日程失败: {e}")
            return False
    
    def add_diaper_schedule(self, diaper_type: str, time: str, description: str = "") -> bool:
        """添加换尿不湿日程"""
        try:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.cursor()
                cursor.execute('''
                    INSERT INTO diaper_schedules (diaper_type, time, description)
                    VALUES (?, ?, ?)
                ''', (diaper_type, time, description))
                conn.commit()
                return True
        except Exception as e:
            self.logger.error(f"添加换尿不湿日程失败: {e}")
            return False
    
    def add_drink_schedule(self, drink_name: str, time: str, quantity: str = "", instructions: str = "") -> bool:
        """添加喝水日程"""
        try:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.cursor()
                cursor.execute('''
                    INSERT INTO drink_schedules (drink_name, time, quantity, instructions)
                    VALUES (?, ?, ?, ?)
                ''', (drink_name, time, quantity, instructions))
                conn.commit()
                return True
        except Exception as e:
            self.logger.error(f"添加喝水日程失败: {e}")
            return False
    
    def list_medicine_schedules(self, active_only: bool = True) -> List[Dict]:
        """列出药品日程"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            if active_only:
                cursor.execute('''
                    SELECT id, medicine_name, time, dosage, instructions, is_active
                    FROM medicine_schedules
                    WHERE is_active = 1
                    ORDER BY time
                ''')
            else:
                cursor.execute('''
                    SELECT id, medicine_name, time, dosage, instructions, is_active
                    FROM medicine_schedules
                    ORDER BY time
                ''')
            
            columns = ['id', 'medicine_name', 'time', 'dosage', 'instructions', 'is_active']
            return [dict(zip(columns, row)) for row in cursor.fetchall()]
    
    def list_diaper_schedules(self, active_only: bool = True) -> List[Dict]:
        """列出换尿不湿日程"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            if active_only:
                cursor.execute('''
                    SELECT id, diaper_type, time, description, is_active
                    FROM diaper_schedules
                    WHERE is_active = 1
                    ORDER BY time
                ''')
            else:
                cursor.execute('''
                    SELECT id, diaper_type, time, description, is_active
                    FROM diaper_schedules
                    ORDER BY time
                ''')
            
            columns = ['id', 'diaper_type', 'time', 'description', 'is_active']
            return [dict(zip(columns, row)) for row in cursor.fetchall()]
    
    def list_drink_schedules(self, active_only: bool = True) -> List[Dict]:
        """列出喝水日程"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            if active_only:
                cursor.execute('''
                    SELECT id, drink_name, time, quantity, instructions, is_active
                    FROM drink_schedules
                    WHERE is_active = 1
                    ORDER BY time
                ''')
            else:
                cursor.execute('''
                    SELECT id, drink_name, time, quantity, instructions, is_active
                    FROM drink_schedules
                    ORDER BY time
                ''')
            
            columns = ['id', 'drink_name', 'time', 'quantity', 'instructions', 'is_active']
            return [dict(zip(columns, row)) for row in cursor.fetchall()]
    
    def get_medicine_schedule(self, schedule_id: int) -> Optional[Dict]:
        """获取药品日程详情"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute('''
                SELECT id, medicine_name, time, dosage, instructions, is_active
                FROM medicine_schedules WHERE id = ?
            ''', (schedule_id,))
            row = cursor.fetchone()
            if row:
                return {
                    'id': row[0],
                    'medicine_name': row[1],
                    'time': row[2],
                    'dosage': row[3],
                    'instructions': row[4],
                    'is_active': row[5]
                }
            return None
    
    def get_diaper_schedule(self, schedule_id: int) -> Optional[Dict]:
        """获取换尿不湿日程详情"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute('''
                SELECT id, diaper_type, time, description, is_active
                FROM diaper_schedules WHERE id = ?
            ''', (schedule_id,))
            row = cursor.fetchone()
            if row:
                return {
                    'id': row[0],
                    'diaper_type': row[1],
                    'time': row[2],
                    'description': row[3],
                    'is_active': row[4]
                }
            return None
    
    def get_drink_schedule(self, schedule_id: int) -> Optional[Dict]:
        """获取喝水日程详情"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute('''
                SELECT id, drink_name, time, quantity, instructions, is_active
                FROM drink_schedules WHERE id = ?
            ''', (schedule_id,))
            row = cursor.fetchone()
            if row:
                return {
                    'id': row[0],
                    'drink_name': row[1],
                    'time': row[2],
                    'quantity': row[3],
                    'instructions': row[4],
                    'is_active': row[5]
                }
            return None
    
    def update_medicine_schedule(self, schedule_id: int, medicine_name: str = None, time: str = None,
                                 dosage: str = None, instructions: str = None, is_active: bool = None) -> bool:
        """更新药品日程"""
        try:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.cursor()
                updates = []
                values = []
                if medicine_name is not None:
                    updates.append('medicine_name = ?')
                    values.append(medicine_name)
                if time is not None:
                    updates.append('time = ?')
                    values.append(time)
                if dosage is not None:
                    updates.append('dosage = ?')
                    values.append(dosage)
                if instructions is not None:
                    updates.append('instructions = ?')
                    values.append(instructions)
                if is_active is not None:
                    updates.append('is_active = ?')
                    values.append(is_active)
                
                if updates:
                    values.append(schedule_id)
                    cursor.execute(f'''
                        UPDATE medicine_schedules SET {', '.join(updates)} WHERE id = ?
                    ''', values)
                    conn.commit()
                return True
        except Exception as e:
            self.logger.error(f"更新药品日程失败: {e}")
            return False
    
    def update_diaper_schedule(self, schedule_id: int, diaper_type: str = None, time: str = None,
                               description: str = None, is_active: bool = None) -> bool:
        """更新换尿不湿日程"""
        try:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.cursor()
                updates = []
                values = []
                if diaper_type is not None:
                    updates.append('diaper_type = ?')
                    values.append(diaper_type)
                if time is not None:
                    updates.append('time = ?')
                    values.append(time)
                if description is not None:
                    updates.append('description = ?')
                    values.append(description)
                if is_active is not None:
                    updates.append('is_active = ?')
                    values.append(is_active)
                
                if updates:
                    values.append(schedule_id)
                    cursor.execute(f'''
                        UPDATE diaper_schedules SET {', '.join(updates)} WHERE id = ?
                    ''', values)
                    conn.commit()
                return True
        except Exception as e:
            self.logger.error(f"更新换尿不湿日程失败: {e}")
            return False
    
    def update_drink_schedule(self, schedule_id: int, drink_name: str = None, time: str = None,
                              quantity: str = None, instructions: str = None, is_active: bool = None) -> bool:
        """更新喝水日程"""
        try:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.cursor()
                updates = []
                values = []
                if drink_name is not None:
                    updates.append('drink_name = ?')
                    values.append(drink_name)
                if time is not None:
                    updates.append('time = ?')
                    values.append(time)
                if quantity is not None:
                    updates.append('quantity = ?')
                    values.append(quantity)
                if instructions is not None:
                    updates.append('instructions = ?')
                    values.append(instructions)
                if is_active is not None:
                    updates.append('is_active = ?')
                    values.append(is_active)
                
                if updates:
                    values.append(schedule_id)
                    cursor.execute(f'''
                        UPDATE drink_schedules SET {', '.join(updates)} WHERE id = ?
                    ''', values)
                    conn.commit()
                return True
        except Exception as e:
            self.logger.error(f"更新喝水日程失败: {e}")
            return False
    
    def delete_medicine_schedule(self, schedule_id: int, hard_delete: bool = True) -> bool:
        """删除药品日程"""
        try:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.cursor()
                if hard_delete:
                    cursor.execute('DELETE FROM medicine_schedules WHERE id = ?', (schedule_id,))
                else:
                    cursor.execute('UPDATE medicine_schedules SET is_active = 0 WHERE id = ?', (schedule_id,))
                conn.commit()
                return True
        except Exception as e:
            self.logger.error(f"删除药品日程失败: {e}")
            return False
    
    def delete_diaper_schedule(self, schedule_id: int, hard_delete: bool = True) -> bool:
        """删除换尿不湿日程"""
        try:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.cursor()
                if hard_delete:
                    cursor.execute('DELETE FROM diaper_schedules WHERE id = ?', (schedule_id,))
                else:
                    cursor.execute('UPDATE diaper_schedules SET is_active = 0 WHERE id = ?', (schedule_id,))
                conn.commit()
                return True
        except Exception as e:
            self.logger.error(f"删除换尿不湿日程失败: {e}")
            return False
    
    def delete_drink_schedule(self, schedule_id: int, hard_delete: bool = True) -> bool:
        """删除喝水日程"""
        try:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.cursor()
                if hard_delete:
                    cursor.execute('DELETE FROM drink_schedules WHERE id = ?', (schedule_id,))
                else:
                    cursor.execute('UPDATE drink_schedules SET is_active = 0 WHERE id = ?', (schedule_id,))
                conn.commit()
                return True
        except Exception as e:
            self.logger.error(f"删除喝水日程失败: {e}")
            return False
    
    def mark_medicine_taken(self, medicine_name: str, scheduled_time: str, confirmed_by: str = "voice") -> bool:
        """标记药品已服用"""
        try:
            today = datetime.date.today().strftime("%Y-%m-%d")
            actual_time = datetime.datetime.now().strftime("%H:%M:%S")
            
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.cursor()
                cursor.execute('''
                    INSERT INTO medicine_records (medicine_name, date, scheduled_time, actual_time, confirmed_by)
                    VALUES (?, ?, ?, ?, ?)
                ''', (medicine_name, today, scheduled_time, actual_time, confirmed_by))
                conn.commit()
                return True
        except Exception as e:
            self.logger.error(f"标记药品已服用失败: {e}")
            return False
    
    def mark_diaper_changed(self, diaper_type: str, scheduled_time: str, confirmed_by: str = "voice") -> bool:
        """标记换尿不湿已完成"""
        try:
            today = datetime.date.today().strftime("%Y-%m-%d")
            completed_time = datetime.datetime.now().strftime("%H:%M:%S")
            
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.cursor()
                cursor.execute('''
                    INSERT INTO diaper_records (diaper_type, date, scheduled_time, completed_time, confirmed_by)
                    VALUES (?, ?, ?, ?, ?)
                ''', (diaper_type, today, scheduled_time, completed_time, confirmed_by))
                conn.commit()
                return True
        except Exception as e:
            self.logger.error(f"标记换尿不湿完成失败: {e}")
            return False
    
    def mark_drink_consumed(self, drink_name: str, scheduled_time: str, confirmed_by: str = "voice") -> bool:
        """标记喝水已完成"""
        try:
            today = datetime.date.today().strftime("%Y-%m-%d")
            actual_time = datetime.datetime.now().strftime("%H:%M:%S")
            
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.cursor()
                cursor.execute('''
                    INSERT INTO drink_records (drink_name, date, scheduled_time, actual_time, confirmed_by)
                    VALUES (?, ?, ?, ?, ?)
                ''', (drink_name, today, scheduled_time, actual_time, confirmed_by))
                conn.commit()
                return True
        except Exception as e:
            self.logger.error(f"标记喝水完成失败: {e}")
            return False
    
    def list_medicine_records(self, date: str) -> List[Dict]:
        """列出药品服用记录"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute('''
                SELECT medicine_name, date, scheduled_time, actual_time, confirmed_by
                FROM medicine_records
                WHERE date = ?
                ORDER BY scheduled_time
            ''', (date,))
            
            columns = ['medicine_name', 'date', 'scheduled_time', 'actual_time', 'confirmed_by']
            return [dict(zip(columns, row)) for row in cursor.fetchall()]
    
    def list_diaper_records(self, date: str) -> List[Dict]:
        """列出换尿不湿记录"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute('''
                SELECT diaper_type, date, scheduled_time, completed_time, confirmed_by
                FROM diaper_records
                WHERE date = ?
                ORDER BY scheduled_time
            ''', (date,))
            
            columns = ['diaper_type', 'date', 'scheduled_time', 'completed_time', 'confirmed_by']
            return [dict(zip(columns, row)) for row in cursor.fetchall()]
    
    def list_drink_records(self, date: str) -> List[Dict]:
        """列出喝水记录"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute('''
                SELECT drink_name, date, scheduled_time, actual_time, confirmed_by
                FROM drink_records
                WHERE date = ?
                ORDER BY scheduled_time
            ''', (date,))
            
            columns = ['drink_name', 'date', 'scheduled_time', 'actual_time', 'confirmed_by']
            return [dict(zip(columns, row)) for row in cursor.fetchall()]
    
    def get_pending_medicine_tasks(self) -> List[Dict]:
        """获取待完成的药品任务"""
        now = datetime.datetime.now().strftime("%H:%M")
        today = datetime.date.today().strftime("%Y-%m-%d")
        
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute('''
                SELECT ms.medicine_name, ms.time, ms.dosage, ms.instructions
                FROM medicine_schedules ms
                WHERE ms.is_active = 1
                AND ms.time <= ?
                AND NOT EXISTS (
                    SELECT 1 FROM medicine_records mr
                    WHERE mr.medicine_name = ms.medicine_name
                    AND mr.scheduled_time = ms.time
                    AND mr.date = ?
                )
                ORDER BY ms.time
            ''', (now, today))
            
            columns = ['medicine_name', 'time', 'dosage', 'instructions']
            return [dict(zip(columns, row)) for row in cursor.fetchall()]
    
    def get_pending_diaper_tasks(self) -> List[Dict]:
        """获取待完成的换尿不湿任务"""
        now = datetime.datetime.now().strftime("%H:%M")
        today = datetime.date.today().strftime("%Y-%m-%d")
        
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute('''
                SELECT ds.diaper_type, ds.time, ds.description
                FROM diaper_schedules ds
                WHERE ds.is_active = 1
                AND ds.time <= ?
                AND NOT EXISTS (
                    SELECT 1 FROM diaper_records dr
                    WHERE dr.diaper_type = ds.diaper_type
                    AND dr.scheduled_time = ds.time
                    AND dr.date = ?
                )
                ORDER BY ds.time
            ''', (now, today))
            
            columns = ['diaper_type', 'time', 'description']
            return [dict(zip(columns, row)) for row in cursor.fetchall()]
    
    def get_pending_drink_tasks(self) -> List[Dict]:
        """获取待完成的喝水任务"""
        now = datetime.datetime.now().strftime("%H:%M")
        today = datetime.date.today().strftime("%Y-%m-%d")
        
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute('''
                SELECT ds.drink_name, ds.time, ds.quantity, ds.instructions
                FROM drink_schedules ds
                WHERE ds.is_active = 1
                AND ds.time <= ?
                AND NOT EXISTS (
                    SELECT 1 FROM drink_records dr
                    WHERE dr.drink_name = ds.drink_name
                    AND dr.scheduled_time = ds.time
                    AND dr.date = ?
                )
                ORDER BY ds.time
            ''', (now, today))
            
            columns = ['drink_name', 'time', 'quantity', 'instructions']
            return [dict(zip(columns, row)) for row in cursor.fetchall()]
    
    def is_task_completed(self, task_name: str, task_type: str, scheduled_time: str) -> bool:
        """检查任务是否已完成"""
        today = datetime.date.today().strftime("%Y-%m-%d")
        
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute('''
                SELECT COUNT(*) FROM task_records
                WHERE task_name = ?
                AND task_type = ?
                AND scheduled_time = ?
                AND date = ?
            ''', (task_name, task_type, scheduled_time, today))
            
            return cursor.fetchone()[0] > 0
    
    def is_diaper_completed(self, diaper_type: str, scheduled_time: str) -> bool:
        """检查换尿不湿是否已完成"""
        today = datetime.date.today().strftime("%Y-%m-%d")
        
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute('''
                SELECT COUNT(*) FROM diaper_records
                WHERE diaper_type = ?
                AND scheduled_time = ?
                AND date = ?
            ''', (diaper_type, scheduled_time, today))
            
            return cursor.fetchone()[0] > 0
