# -*- coding: utf-8 -*-
"""
ÈÕ³Ì¹ÜÀíÆ÷ - ¹ÜÀí¶ùÍ¯¿´»¤£¨ºÈË®¡¢»»Äò²»Êª£©ºÍÒ½ÁÆÌáÐÑ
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
    """ÈÕ³Ì¹ÜÀíºËÐÄÀà"""
    
    def __init__(self, db_path: str = None):
        if db_path is None:
            db_path = os.path.join(os.path.dirname(__file__), 'schedules.db')
        
        self.db_path = db_path
        self.scheduler = BackgroundScheduler() if BackgroundScheduler else None
        self.logger = logging.getLogger(__name__)
        self._init_database()
        
    def _init_database(self):
        """³õÊ¼»¯Êý¾Ý¿â"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            
            # Ò©Æ·ÈÕ³Ì±í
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
            
            # Ò©Æ··þÓÃ¼ÇÂ¼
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
            
            # ºÈË®ÈÕ³Ì±í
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
            
            # ºÈË®¼ÇÂ¼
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
            
            # »»Äò²»ÊªÈÕ³Ì±í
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
            
            # »»Äò²»Êª¼ÇÂ¼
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
        """Ìí¼ÓÒ©Æ·ÈÕ³Ì"""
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
            self.logger.error(f"Ìí¼ÓÒ©Æ·ÈÕ³ÌÊ§°Ü: {e}")
            return False
    
    def add_drink_schedule(self, drink_name: str, time: str, quantity: str = "", instructions: str = "") -> bool:
        """Ìí¼ÓºÈË®ÈÕ³Ì"""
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
            self.logger.error(f"Ìí¼ÓºÈË®ÈÕ³ÌÊ§°Ü: {e}")
            return False
    
    def add_diaper_schedule(self, diaper_type: str, time: str, description: str = "") -> bool:
        """Ìí¼Ó»»Äò²»ÊªÈÕ³Ì"""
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
            self.logger.error(f"Ìí¼Ó»»Äò²»ÊªÈÕ³ÌÊ§°Ü: {e}")
            return False
    
    def list_medicine_schedules(self, active_only: bool = True) -> List[Dict]:
        """ÁÐ³öÒ©Æ·ÈÕ³Ì"""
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
    
    def list_drink_schedules(self, active_only: bool = True) -> List[Dict]:
        """ÁÐ³öºÈË®ÈÕ³Ì"""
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
    
    def list_diaper_schedules(self, active_only: bool = True) -> List[Dict]:
        """ÁÐ³ö»»Äò²»ÊªÈÕ³Ì"""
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
    
    def get_medicine_schedule(self, schedule_id: int) -> Optional[Dict]:
        """»ñÈ¡Ò©Æ·ÈÕ³ÌÏêÇé"""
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
    
    def get_drink_schedule(self, schedule_id: int) -> Optional[Dict]:
        """»ñÈ¡ºÈË®ÈÕ³ÌÏêÇé"""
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
    
    def get_diaper_schedule(self, schedule_id: int) -> Optional[Dict]:
        """»ñÈ¡»»Äò²»ÊªÈÕ³ÌÏêÇé"""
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
    
    def update_medicine_schedule(self, schedule_id: int, medicine_name: str = None, time: str = None,
                                 dosage: str = None, instructions: str = None, is_active: bool = None) -> bool:
        """¸üÐÂÒ©Æ·ÈÕ³Ì"""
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
            self.logger.error(f"¸üÐÂÒ©Æ·ÈÕ³ÌÊ§°Ü: {e}")
            return False
    
    def update_drink_schedule(self, schedule_id: int, drink_name: str = None, time: str = None,
                              quantity: str = None, instructions: str = None, is_active: bool = None) -> bool:
        """¸üÐÂºÈË®ÈÕ³Ì"""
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
            self.logger.error(f"¸üÐÂºÈË®ÈÕ³ÌÊ§°Ü: {e}")
            return False
    
    def update_diaper_schedule(self, schedule_id: int, diaper_type: str = None, time: str = None,
                               description: str = None, is_active: bool = None) -> bool:
        """¸üÐÂ»»Äò²»ÊªÈÕ³Ì"""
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
            self.logger.error(f"¸üÐÂ»»Äò²»ÊªÈÕ³ÌÊ§°Ü: {e}")
            return False
    
    def delete_medicine_schedule(self, schedule_id: int, hard_delete: bool = True) -> bool:
        """É¾³ýÒ©Æ·ÈÕ³Ì"""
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
            self.logger.error(f"É¾³ýÒ©Æ·ÈÕ³ÌÊ§°Ü: {e}")
            return False
    
    def delete_drink_schedule(self, schedule_id: int, hard_delete: bool = True) -> bool:
        """É¾³ýºÈË®ÈÕ³Ì"""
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
            self.logger.error(f"É¾³ýºÈË®ÈÕ³ÌÊ§°Ü: {e}")
            return False
    
    def delete_diaper_schedule(self, schedule_id: int, hard_delete: bool = True) -> bool:
        """É¾³ý»»Äò²»ÊªÈÕ³Ì"""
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
            self.logger.error(f"É¾³ý»»Äò²»ÊªÈÕ³ÌÊ§°Ü: {e}")
            return False
    
    def mark_medicine_taken(self, medicine_name: str, scheduled_time: str, confirmed_by: str = "voice") -> bool:
        """±ê¼ÇÒ©Æ·ÒÑ·þÓÃ"""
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
            self.logger.error(f"±ê¼ÇÒ©Æ·ÒÑ·þÓÃÊ§°Ü: {e}")
            return False
    
    def mark_drink_consumed(self, drink_name: str, scheduled_time: str, confirmed_by: str = "voice") -> bool:
        """±ê¼ÇºÈË®ÒÑÍê³É"""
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
            self.logger.error(f"±ê¼ÇºÈË®Íê³ÉÊ§°Ü: {e}")
            return False
    
    def mark_diaper_changed(self, diaper_type: str, scheduled_time: str, confirmed_by: str = "voice") -> bool:
        """±ê¼Ç»»Äò²»ÊªÒÑÍê³É"""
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
            self.logger.error(f"±ê¼Ç»»Äò²»ÊªÍê³ÉÊ§°Ü: {e}")
            return False
    
    def list_medicine_records(self, date: str) -> List[Dict]:
        """ÁÐ³öÒ©Æ··þÓÃ¼ÇÂ¼"""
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
    
    def list_drink_records(self, date: str) -> List[Dict]:
        """ÁÐ³öºÈË®¼ÇÂ¼"""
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
    
    def list_diaper_records(self, date: str) -> List[Dict]:
        """ÁÐ³ö»»Äò²»Êª¼ÇÂ¼"""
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
    
    def get_pending_medicine_tasks(self) -> List[Dict]:
        """»ñÈ¡´ýÍê³ÉµÄÒ©Æ·ÈÎÎñ"""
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
    
    def get_pending_drink_tasks(self) -> List[Dict]:
        """»ñÈ¡´ýÍê³ÉµÄºÈË®ÈÎÎñ"""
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
    
    def get_pending_diaper_tasks(self) -> List[Dict]:
        """»ñÈ¡´ýÍê³ÉµÄ»»Äò²»ÊªÈÎÎñ"""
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
    
    def get_all_pending_tasks(self) -> List[Dict]:
        """»ñÈ¡ËùÓÐ´ýÍê³ÉÈÎÎñ£¨Ò©Æ·¡¢ºÈË®¡¢»»Äò²»Êª£©"""
        now = datetime.datetime.now().strftime("%H:%M")
        today = datetime.date.today().strftime("%Y-%m-%d")
        
        pending = []
        
        # »ñÈ¡Ò©Æ·ÈÎÎñ
        for item in self.get_pending_medicine_tasks():
            pending.append({
                'type': 'Ò©Æ·',
                'name': item['medicine_name'],
                'time': item['time'],
                'details': f"{item['dosage'] or ''} {item['instructions'] or ''}".strip()
            })
        
        # »ñÈ¡ºÈË®ÈÎÎñ
        for item in self.get_pending_drink_tasks():
            pending.append({
                'type': 'ºÈË®',
                'name': item['drink_name'],
                'time': item['time'],
                'details': f"{item['quantity'] or ''} {item['instructions'] or ''}".strip()
            })
        
        # »ñÈ¡»»Äò²»ÊªÈÎÎñ
        for item in self.get_pending_diaper_tasks():
            pending.append({
                'type': '»»Äò²»Êª',
                'name': item['diaper_type'],
                'time': item['time'],
                'details': item['description'] or ''
            })
        
        pending.sort(key=lambda x: x['time'])
        return pending
    
    def is_drink_completed(self, drink_name: str, scheduled_time: str) -> bool:
        """¼ì²éºÈË®ÊÇ·ñÒÑÍê³É"""
        today = datetime.date.today().strftime("%Y-%m-%d")
        
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute('''
                SELECT COUNT(*) FROM drink_records
                WHERE drink_name = ?
                AND scheduled_time = ?
                AND date = ?
            ''', (drink_name, scheduled_time, today))
            
            return cursor.fetchone()[0] > 0
    
    def is_diaper_completed(self, diaper_type: str, scheduled_time: str) -> bool:
        """¼ì²é»»Äò²»ÊªÊÇ·ñÒÑÍê³É"""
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
    
    def get_today_tasks(self) -> List[Dict]:
        """»ñÈ¡½ñÈÕËùÓÐÈÎÎñ£¨Ò©Æ·¡¢ºÈË®¡¢»»Äò²»Êª£©"""
        today = datetime.date.today().strftime("%Y-%m-%d")
        
        tasks = []
        
        # »ñÈ¡Ò©Æ·ÈÎÎñ
        for item in self.list_medicine_schedules(active_only=True):
            tasks.append({
                'type': 'medicine',
                'name': f"³Ô{item['medicine_name']}",
                'time': item['time'],
            })
        
        # »ñÈ¡ºÈË®ÈÎÎñ
        for item in self.list_drink_schedules(active_only=True):
            tasks.append({
                'type': 'drink',
                'name': f"ºÈ{item['drink_name']}",
                'time': item['time'],
            })
        
        # »ñÈ¡»»Äò²»ÊªÈÎÎñ
        for item in self.list_diaper_schedules(active_only=True):
            tasks.append({
                'type': 'diaper',
                'name': item['diaper_type'],
                'time': item['time'],
            })
        
        tasks.sort(key=lambda x: x['time'])
        return tasks
    
    def start_scheduler(self):
        """Æô¶¯µ÷¶ÈÆ÷"""
        if self.scheduler is None:
            self.logger.warning("apscheduler Î´°²×°£¬Ìø¹ýÆô¶¯ÈÕ³Ìµ÷¶ÈÆ÷")
            return
        if not self.scheduler.running:
            self.scheduler.start()
            self.logger.info("ÈÕ³Ìµ÷¶ÈÆ÷ÒÑÆô¶¯")
    
    def stop_scheduler(self):
        """Í£Ö¹µ÷¶ÈÆ÷"""
        if self.scheduler and self.scheduler.running:
            self.scheduler.shutdown()
            self.logger.info("ÈÕ³Ìµ÷¶ÈÆ÷ÒÑÍ£Ö¹")

    def get_today_medicines(self) -> List[Dict]:
        """获取今日药品列表"""
        today = datetime.date.today().strftime("%Y-%m-%d")
        return self.list_medicine_schedules(active_only=True)
    
    def get_today_drinks(self) -> List[Dict]:
        """获取今日喝水列表"""
        today = datetime.date.today().strftime("%Y-%m-%d")
        return self.list_drink_schedules(active_only=True)
    
    def get_today_diapers(self) -> List[Dict]:
        """获取今日换尿不湿列表"""
        today = datetime.date.today().strftime("%Y-%m-%d")
        return self.list_diaper_schedules(active_only=True)
    
    def check_medicine_status(self, medicine_name: str) -> Dict:
        """检查药品状态"""
        today = datetime.date.today().strftime("%Y-%m-%d")
        
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT scheduled_time FROM medicine_records
                WHERE medicine_name = ?
                AND date = ?
                ORDER BY scheduled_time
            """, (medicine_name, today))
            
            completed_times = [row[0] for row in cursor.fetchall()]
            
            cursor.execute("""
                SELECT time FROM medicine_schedules
                WHERE medicine_name = ?
                AND is_active = 1
            """, (medicine_name,))
            
            scheduled_times = [row[0] for row in cursor.fetchall()]
            
            return {
                'completed': len(completed_times) > 0 and len(completed_times) >= len(scheduled_times),
                'completed_times': completed_times,
                'pending_times': [t for t in scheduled_times if t not in completed_times],
                'next_times': [t for t in scheduled_times if t not in completed_times],
                'time': completed_times[-1] if completed_times else scheduled_times[0] if scheduled_times else None,
            }
    
    def check_drink_status(self, drink_name: str) -> Dict:
        """检查喝水状态"""
        today = datetime.date.today().strftime("%Y-%m-%d")
        
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT scheduled_time FROM drink_records
                WHERE drink_name = ?
                AND date = ?
                ORDER BY scheduled_time
            """, (drink_name, today))
            
            completed_times = [row[0] for row in cursor.fetchall()]
            
            cursor.execute("""
                SELECT time FROM drink_schedules
                WHERE drink_name = ?
                AND is_active = 1
            """, (drink_name,))
            
            scheduled_times = [row[0] for row in cursor.fetchall()]
            
            return {
                'completed': len(completed_times) > 0 and len(completed_times) >= len(scheduled_times),
                'completed_times': completed_times,
                'pending_times': [t for t in scheduled_times if t not in completed_times],
                'next_times': [t for t in scheduled_times if t not in completed_times],
                'time': completed_times[-1] if completed_times else scheduled_times[0] if scheduled_times else None,
            }
    
    def check_diaper_status(self, diaper_type: str) -> Dict:
        """检查换尿不湿状态"""
        today = datetime.date.today().strftime("%Y-%m-%d")
        
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT scheduled_time FROM diaper_records
                WHERE diaper_type = ?
                AND date = ?
                ORDER BY scheduled_time
            """, (diaper_type, today))
            
            completed_times = [row[0] for row in cursor.fetchall()]
            
            cursor.execute("""
                SELECT time FROM diaper_schedules
                WHERE diaper_type = ?
                AND is_active = 1
            """, (diaper_type,))
            
            scheduled_times = [row[0] for row in cursor.fetchall()]
            
            return {
                'completed': len(completed_times) > 0 and len(completed_times) >= len(scheduled_times),
                'completed_times': completed_times,
                'pending_times': [t for t in scheduled_times if t not in completed_times],
                'next_times': [t for t in scheduled_times if t not in completed_times],
                'time': completed_times[-1] if completed_times else scheduled_times[0] if scheduled_times else None,
            }
    
    def is_task_completed(self, task_name: str, task_type: str, scheduled_time: str) -> bool:
        """检查任务是否已完成"""
        today = datetime.date.today().strftime("%Y-%m-%d")
        
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            
            if task_type == 'medicine':
                cursor.execute("""
                    SELECT COUNT(*) FROM medicine_records
                    WHERE medicine_name = ?
                    AND scheduled_time = ?
                    AND date = ?
                """, (task_name[1:], scheduled_time, today))
            elif task_type == 'drink':
                cursor.execute("""
                    SELECT COUNT(*) FROM drink_records
                    WHERE drink_name = ?
                    AND scheduled_time = ?
                    AND date = ?
                """, (task_name[1:], scheduled_time, today))
            elif task_type == 'diaper':
                cursor.execute("""
                    SELECT COUNT(*) FROM diaper_records
                    WHERE diaper_type = ?
                    AND scheduled_time = ?
                    AND date = ?
                """, (task_name, scheduled_time, today))
            else:
                return False
            
            return cursor.fetchone()[0] > 0

