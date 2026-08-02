# -*- coding: utf-8 -*-
"""
语音日程接口 - 处理语音查询和确认
"""
import datetime
import re
from typing import Dict, List, Optional
import logging

try:
    from .schedule_manager import ScheduleManager
except ImportError:
    from schedule_manager import ScheduleManager

class ScheduleVoiceInterface:
    """语音交互接口"""
    
    def __init__(self, schedule_manager: ScheduleManager):
        self.schedule_manager = schedule_manager
        self.logger = logging.getLogger(__name__)
        
    def handle_voice_query(self, query: str) -> str:
        """处理语音查询"""
        query = query.lower().strip()
        confirmation_reply = self.handle_voice_confirmation(query)
        if confirmation_reply is not None:
            return confirmation_reply
        
        # 检查药品服用状态
        if self._is_medicine_status_query(query):
            return self._handle_medicine_status_query(query)
        
        # 检查喝水状态
        elif self._is_drink_status_query(query):
            return self._handle_drink_status_query(query)
        
        # 查询吃药时间
        elif self._is_medicine_time_query(query):
            return self._handle_medicine_time_query(query)
        
        # 查询喝水时间
        elif self._is_drink_time_query(query):
            return self._handle_drink_time_query(query)
        
        # 查询换尿不湿状态
        elif self._is_diaper_status_query(query):
            return self._handle_diaper_status_query(query)
        
        # 查询今日任务
        elif self._is_today_tasks_query(query):
            return self._handle_today_tasks_query()
        
        # 查询特定任务
        elif self._is_specific_task_query(query):
            return self._handle_specific_task_query(query)
        
        else:
            return "抱歉，我没有理解您的问题，请再试一次。"

    def can_handle_voice_command(self, query: str) -> bool:
        """判断是否由日程模块处理"""
        normalized_query = query.lower().strip()
        return any([
            self.handle_voice_confirmation(normalized_query) is not None,
            self._is_medicine_status_query(normalized_query),
            self._is_drink_status_query(normalized_query),
            self._is_medicine_time_query(normalized_query),
            self._is_drink_time_query(normalized_query),
            self._is_diaper_status_query(normalized_query),
            self._is_today_tasks_query(normalized_query),
            self._is_specific_task_query(normalized_query),
        ])

    def handle_voice_confirmation(self, query: str) -> Optional[str]:
        """处理语音确认"""
        normalized_query = query.lower().strip()
        if any(token in normalized_query for token in ["吗", "?", "？"]):
            return None
        if self._is_medicine_confirmation(normalized_query):
            return self._handle_medicine_confirmation(normalized_query)
        if self._is_drink_confirmation(normalized_query):
            return self._handle_drink_confirmation(normalized_query)
        if self._is_diaper_confirmation(normalized_query):
            return self._handle_diaper_confirmation(normalized_query)
        return None
    
    def _is_medicine_status_query(self, query: str) -> bool:
        """判断是否为药品状态查询"""
        normalized_query = self._normalize_query_text(query)
        patterns = [
            r'.*吃过了吗',
            r'.*吃了吗',
            r'.*服用.*了吗',
            r'.*有没有吃',
            r'.*(吃|服用).+了吗',
            r'.*今天.+(吃|服用).*(吗|没|没有)',
            r'.*(有没有|是否).*(吃|服用)',
            r'.*(吃|服用).*(过|了).*(吗|没|没有)',
        ]
        if any(re.search(pattern, normalized_query) for pattern in patterns):
            return True
        if any(token in normalized_query for token in ["吗", "？", "?"]):
            return self._extract_medicine_name(query) is not None and any(
                token in normalized_query for token in ["吃", "服用", "有没有", "是否"]
            )
        return False
    
    def _is_drink_status_query(self, query: str) -> bool:
        """判断是否为喝水状态查询"""
        normalized_query = self._normalize_query_text(query)
        patterns = [
            r'.*喝过水了吗',
            r'.*喝过水了吗',
            r'.*喝水.*了吗',
            r'.*有没有喝水',
            r'.*喝(水|水喝).*了吗',
            r'.*今天.*喝水.*(吗|没|没有)',
            r'.*(有没有|是否).*(喝|喝水)',
            r'.*(喝|喝水).*(过|了).*(吗|没|没有)',
        ]
        if any(re.search(pattern, normalized_query) for pattern in patterns):
            return True
        if any(token in normalized_query for token in ["吗", "？", "?"]):
            return self._extract_drink_name(query) is not None and any(
                token in normalized_query for token in ["喝", "喝水", "有没有", "是否"]
            )
        return False
    
    def _is_medicine_time_query(self, query: str) -> bool:
        """判断是否为吃药时间查询"""
        normalized_query = self._normalize_query_text(query)
        patterns = [
            r'.*什么时候.*药',
            r'.*几点.*药',
            r'.*吃药时间',
            r'.*服药时间',
            r'.*(什么时候|几点|时间).*(吃|服用)',
        ]
        if any(re.search(pattern, normalized_query) for pattern in patterns):
            return True
        return self._extract_medicine_name(query) is not None and any(
            token in normalized_query for token in ["什么时候", "几点", "时间"]
        )
    
    def _is_drink_time_query(self, query: str) -> bool:
        """判断是否为喝水时间查询"""
        normalized_query = self._normalize_query_text(query)
        patterns = [
            r'.*什么时候.*喝水',
            r'.*几点.*喝水',
            r'.*喝水时间',
            r'.*(什么时候|几点|时间).*(喝|喝水)',
        ]
        if any(re.search(pattern, normalized_query) for pattern in patterns):
            return True
        return self._extract_drink_name(query) is not None and any(
            token in normalized_query for token in ["什么时候", "几点", "时间"]
        )
    
    def _is_diaper_status_query(self, query: str) -> bool:
        """判断是否为换尿不湿状态查询"""
        normalized_query = self._normalize_query_text(query)
        patterns = [
            r'.*换过尿不湿了吗',
            r'.*换过尿不湿了吗',
            r'.*尿不湿.*了吗',
            r'.*有没有换尿不湿',
            r'.*换.*尿不湿.*了吗',
            r'.*今天.*尿不湿.*(吗|没|没有)',
            r'.*(有没有|是否).*(换|尿不湿)',
            r'.*(换|尿不湿).*(过|了).*(吗|没|没有)',
        ]
        if any(re.search(pattern, normalized_query) for pattern in patterns):
            return True
        if any(token in normalized_query for token in ["吗", "？", "?"]):
            return self._extract_diaper_type(query) is not None and any(
                token in normalized_query for token in ["换", "尿不湿", "有没有", "是否"]
            )
        return False
    
    def _is_today_tasks_query(self, query: str) -> bool:
        """判断是否为今日任务查询"""
        patterns = [
            r'.*今天.*任务',
            r'.*今天.*安排',
            r'.*今天.*做什么',
            r'.*今天.*活动'
        ]
        return any(re.search(pattern, query) for pattern in patterns)
    
    def _is_specific_task_query(self, query: str) -> bool:
        """判断是否为特定任务查询"""
        patterns = [
            r'.*健身操',
            r'.*运动',
            r'.*锻炼',
            r'.*活动'
        ]
        return any(re.search(pattern, query) for pattern in patterns)
    
    def _is_medicine_confirmation(self, query: str) -> bool:
        """判断是否为服药确认"""
        normalized_query = self._normalize_query_text(query)
        patterns = [
            r'.*吃了',
            r'.*已经吃',
            r'.*确认吃',
            r'.*服用了',
            r'.*吃过了'
        ]
        return any(re.search(pattern, normalized_query) for pattern in patterns)

    def _is_drink_confirmation(self, query: str) -> bool:
        """判断是否为喝水确认"""
        normalized_query = self._normalize_query_text(query)
        patterns = [
            r'.*喝过水了',
            r'.*喝过水',
            r'.*喝水了',
            r'.*已经喝',
            r'.*喝完了',
            r'.*喝过了'
        ]
        return any(re.search(pattern, normalized_query) for pattern in patterns)

    def _is_diaper_confirmation(self, query: str) -> bool:
        """判断是否为换尿不湿确认"""
        normalized_query = self._normalize_query_text(query)
        patterns = [
            r'.*换过尿不湿了',
            r'.*换过尿不湿',
            r'.*尿不湿换了',
            r'.*已经换',
            r'.*换完了',
            r'.*换过了'
        ]
        return any(re.search(pattern, normalized_query) for pattern in patterns)

    def is_positive_confirmation(self, query: str) -> bool:
        """判断是否为肯定服药答复"""
        normalized_query = self._normalize_query_text(query)
        patterns = [
            r'(^|.*)(吃过了|吃了|吃完了|吃完|已经吃了|已经吃过了|服用了|服用过了)(.*|$)',
        ]
        return any(re.search(pattern, normalized_query) for pattern in patterns)

    def _normalize_query_text(self, text: str) -> str:
        return re.sub(r'[\\s，。！？、,.!?：:；;"\'()]+', '', (text or "").lower())

    def _get_known_medicine_names(self) -> List[str]:
        medicine_names = []
        seen = set()
        fallback_medicines = ['降压药', '血糖药', '心脏病药', '钙片', '维生素']
        for medicine in fallback_medicines:
            normalized_name = self._normalize_query_text(medicine)
            if normalized_name and normalized_name not in seen:
                seen.add(normalized_name)
                medicine_names.append(medicine)
        try:
            for medicine in self.schedule_manager.get_today_medicines():
                medicine_name = (medicine.get("medicine_name") or "").strip()
                normalized_name = self._normalize_query_text(medicine_name)
                if normalized_name and normalized_name not in seen:
                    seen.add(normalized_name)
                    medicine_names.append(medicine_name)
        except Exception as e:
            self.logger.error(f"读取药品名称失败: {e}")
        medicine_names.sort(key=lambda item: len(self._normalize_query_text(item)), reverse=True)
        return medicine_names

    def _get_known_drink_names(self) -> List[str]:
        drink_names = []
        seen = set()
        fallback_drinks = ['水', '牛奶', '果汁', '豆浆']
        for drink in fallback_drinks:
            normalized_name = self._normalize_query_text(drink)
            if normalized_name and normalized_name not in seen:
                seen.add(normalized_name)
                drink_names.append(drink)
        try:
            for drink in self.schedule_manager.get_today_drinks():
                drink_name = (drink.get("drink_name") or "").strip()
                normalized_name = self._normalize_query_text(drink_name)
                if normalized_name and normalized_name not in seen:
                    seen.add(normalized_name)
                    drink_names.append(drink_name)
        except Exception as e:
            self.logger.error(f"读取饮品名称失败: {e}")
        drink_names.sort(key=lambda item: len(self._normalize_query_text(item)), reverse=True)
        return drink_names

    def _get_known_diaper_types(self) -> List[str]:
        diaper_types = []
        seen = set()
        fallback_types = ['小便', '大便', '常规']
        for diaper_type in fallback_types:
            normalized_type = self._normalize_query_text(diaper_type)
            if normalized_type and normalized_type not in seen:
                seen.add(normalized_type)
                diaper_types.append(diaper_type)
        try:
            for diaper in self.schedule_manager.get_today_diapers():
                diaper_type = (diaper.get("diaper_type") or "").strip()
                normalized_type = self._normalize_query_text(diaper_type)
                if normalized_type and normalized_type not in seen:
                    seen.add(normalized_type)
                    diaper_types.append(diaper_type)
        except Exception as e:
            self.logger.error(f"读取尿不湿类型失败: {e}")
        diaper_types.sort(key=lambda item: len(self._normalize_query_text(item)), reverse=True)
        return diaper_types

    def _extract_medicine_name(self, query: str) -> Optional[str]:
        """从查询中提取药品名称"""
        normalized_query = self._normalize_query_text(query)
        for medicine in self._get_known_medicine_names():
            if self._normalize_query_text(medicine) in normalized_query:
                return medicine
        match = re.search(r'([^，。！？\s]+药)', query)
        if match:
            return match.group(1)
        return None

    def _extract_drink_name(self, query: str) -> Optional[str]:
        """从查询中提取饮品名称"""
        normalized_query = self._normalize_query_text(query)
        for drink in self._get_known_drink_names():
            if self._normalize_query_text(drink) in normalized_query:
                return drink
        match = re.search(r'([^，。！？\s]+)', query)
        if match:
            return match.group(1)
        return None

    def _extract_diaper_type(self, query: str) -> Optional[str]:
        """从查询中提取尿不湿类型"""
        normalized_query = self._normalize_query_text(query)
        for diaper_type in self._get_known_diaper_types():
            if self._normalize_query_text(diaper_type) in normalized_query:
                return diaper_type
        match = re.search(r'(小便|大便|常规)', query)
        if match:
            return match.group(1)
        return None

    def _format_name_for_tts(self, text: str) -> str:
        letter_map = {
            "A": "诶",
            "B": "比",
            "C": "西",
            "D": "迪",
            "E": "伊",
            "F": "艾弗",
            "G": "鸡",
            "H": "艾尺",
            "I": "爱",
            "J": "杰",
            "K": "开",
            "L": "艾勒",
            "M": "艾姆",
            "N": "艾恩",
            "O": "欧",
            "P": "披",
            "Q": "丘",
            "R": "阿尔",
            "S": "艾丝",
            "T": "提",
            "U": "优",
            "V": "维",
            "W": "达布留",
            "X": "艾克斯",
            "Y": "吾艾",
            "Z": "贼德",
        }
        formatted = []
        for char in text:
            upper_char = char.upper()
            formatted.append(letter_map.get(upper_char, char))
        return "".join(formatted)
    
    def _handle_medicine_status_query(self, query: str) -> str:
        """处理药品状态查询"""
        medicine_name = self._extract_medicine_name(query)
        
        if not medicine_name:
            return "请问您想查询哪种药呢？"
        
        status = self.schedule_manager.check_medicine_status(medicine_name)
        
        if status['completed']:
            completed_times = '、'.join(status.get('completed_times', []))
            if completed_times:
                return f"{medicine_name}今天安排的剂次都已经吃过了，已完成时间点是{completed_times}。"
            return f"{medicine_name}今天已经吃过了，服用时间是{status['time']}。"
        else:
            pending_times = status.get('pending_times') or status.get('next_times') or []
            if pending_times:
                next_times = '、'.join(pending_times)
                completed_times = status.get('completed_times') or []
                if completed_times:
                    completed_text = '、'.join(completed_times)
                    return f"{medicine_name}今天还有{next_times}还没吃，已经完成的是{completed_text}。"
                return f"{medicine_name}今天还没吃，服用时间是{next_times}。"
            else:
                return f"{medicine_name}今天没有安排服用。"
    
    def _handle_drink_status_query(self, query: str) -> str:
        """处理喝水状态查询"""
        drink_name = self._extract_drink_name(query)
        
        if not drink_name:
            return "请问您想查询哪种饮品呢？"
        
        status = self.schedule_manager.check_drink_status(drink_name)
        
        if status['completed']:
            completed_times = '、'.join(status.get('completed_times', []))
            if completed_times:
                return f"{drink_name}今天安排的喝水时间都已经完成了，已完成时间点是{completed_times}。"
            return f"{drink_name}今天已经喝过了，喝水时间是{status['time']}。"
        else:
            pending_times = status.get('pending_times') or status.get('next_times') or []
            if pending_times:
                next_times = '、'.join(pending_times)
                completed_times = status.get('completed_times') or []
                if completed_times:
                    completed_text = '、'.join(completed_times)
                    return f"{drink_name}今天还有{next_times}还没喝，已经完成的是{completed_text}。"
                return f"{drink_name}今天还没喝，喝水时间是{next_times}。"
            else:
                return f"{drink_name}今天没有安排喝水。"
    
    def _handle_diaper_status_query(self, query: str) -> str:
        """处理换尿不湿状态查询"""
        diaper_type = self._extract_diaper_type(query)
        
        if not diaper_type:
            return "请问您想查询哪种尿不湿情况呢？"
        
        status = self.schedule_manager.check_diaper_status(diaper_type)
        
        if status['completed']:
            completed_times = '、'.join(status.get('completed_times', []))
            if completed_times:
                return f"{diaper_type}已经换过尿不湿了，已完成时间点是{completed_times}。"
            return f"{diaper_type}已经换过尿不湿了，换尿不湿时间是{status['time']}。"
        else:
            pending_times = status.get('pending_times') or status.get('next_times') or []
            if pending_times:
                next_times = '、'.join(pending_times)
                completed_times = status.get('completed_times') or []
                if completed_times:
                    completed_text = '、'.join(completed_times)
                    return f"{diaper_type}今天还有{next_times}还没换，已经完成的是{completed_text}。"
                return f"{diaper_type}今天还没换，换尿不湿时间是{next_times}。"
            else:
                return f"今天没有安排{diaper_type}的尿不湿更换。"
    
    def _handle_medicine_time_query(self, query: str = "") -> str:
        """处理吃药时间查询"""
        medicines = self.schedule_manager.get_today_medicines()
        if not medicines:
            return "今天没有安排吃药。"
        medicine_name = self._extract_medicine_name(query)
        if medicine_name:
            matched_medicines = [med for med in medicines if med['medicine_name'] == medicine_name]
            if not matched_medicines:
                return f"今天没有安排{medicine_name}。"
            time_parts = []
            for med in matched_medicines:
                dosage_info = f"({med['dosage']})" if med['dosage'] else ""
                instruction_info = f"，{med['instructions']}" if med['instructions'] else ""
                time_parts.append(f"{med['time']}{dosage_info}{instruction_info}")
            return f"{medicine_name}今天的服用时间是" + "、".join(time_parts) + "。"
        response = "今天的吃药时间安排是："
        for med in medicines:
            dosage_info = f"({med['dosage']})" if med['dosage'] else ""
            instruction_info = f"，{med['instructions']}" if med['instructions'] else ""
            response += f"{med['time']}吃{med['medicine_name']}{dosage_info}{instruction_info}；"
        
        return response.rstrip('；') + "。"
    
    def _handle_drink_time_query(self, query: str = "") -> str:
        """处理喝水时间查询"""
        drinks = self.schedule_manager.get_today_drinks()
        if not drinks:
            return "今天没有安排喝水。"
        drink_name = self._extract_drink_name(query)
        if drink_name:
            matched_drinks = [drink for drink in drinks if drink['drink_name'] == drink_name]
            if not matched_drinks:
                return f"今天没有安排{drink_name}。"
            time_parts = []
            for drink in matched_drinks:
                quantity_info = f"({drink['quantity']})" if drink['quantity'] else ""
                instruction_info = f"，{drink['instructions']}" if drink['instructions'] else ""
                time_parts.append(f"{drink['time']}{quantity_info}{instruction_info}")
            return f"{drink_name}今天的喝水时间是" + "、".join(time_parts) + "。"
        response = "今天的喝水时间安排是："
        for drink in drinks:
            quantity_info = f"({drink['quantity']})" if drink['quantity'] else ""
            instruction_info = f"，{drink['instructions']}" if drink['instructions'] else ""
            response += f"{drink['time']}喝{drink['drink_name']}{quantity_info}{instruction_info}；"
        
        return response.rstrip('；') + "。"
    
    def _handle_today_tasks_query(self) -> str:
        """处理今日任务查询"""
        tasks = self.schedule_manager.get_today_tasks()
        
        if not tasks:
            return "今天没有安排任务。"
        
        response = "今天的安排是："
        for task in tasks:
            if task['type'] == 'medicine':
                response += f"{task['time']}吃{task['name'][1:]}；"  # 去掉"吃"字
            elif task['type'] == 'drink':
                response += f"{task['time']}喝{task['name'][1:]}；"  # 去掉"喝"字
            elif task['type'] == 'diaper':
                response += f"{task['time']}换{task['name']}尿不湿；"
            else:
                response += f"{task['time']}{task['name']}；"
        
        return response.rstrip('；') + "。"
    
    def _handle_specific_task_query(self, query: str) -> str:
        """处理特定任务查询"""
        tasks = self.schedule_manager.get_today_tasks()
        
        if '健身操' in query or '运动' in query:
            exercise_tasks = [t for t in tasks if '健身' in t['name'] or '运动' in t['name']]
            if exercise_tasks:
                return f"今天的健身安排是{exercise_tasks[0]['time']}。"
            else:
                return "今天没有安排健身活动。"
        
        return "抱歉，我没有找到相关的任务安排。"
    
    def _handle_medicine_confirmation(self, query: str) -> str:
        """处理服药确认"""
        medicine_name = self._extract_medicine_name(query)
        pending_tasks = self.schedule_manager.get_pending_medicine_tasks()
        
        if not medicine_name:
            if pending_tasks:
                medicine_name = pending_tasks[0]['medicine_name']
            else:
                return "现在没有需要确认的药品。"
        
        scheduled_time = None
        for med in pending_tasks:
            if med['medicine_name'] == medicine_name:
                scheduled_time = med['time']
                break
        if scheduled_time is None:
            medicines = self.schedule_manager.get_today_medicines()
            for med in medicines:
                if med['medicine_name'] == medicine_name:
                    scheduled_time = med['time']
                    break
        
        if not scheduled_time:
            return f"今天没有安排{medicine_name}。"
        
        # 标记为已服用
        success = self.schedule_manager.mark_medicine_taken(medicine_name, scheduled_time, 'voice')
        
        if success:
            return f"好的，已记录{medicine_name}{scheduled_time}已服用。"
        else:
            return "抱歉，记录失败，请稍后再试。"
    
    def _handle_drink_confirmation(self, query: str) -> str:
        """处理喝水确认"""
        drink_name = self._extract_drink_name(query)
        pending_tasks = self.schedule_manager.get_pending_drink_tasks()
        
        if not drink_name:
            if pending_tasks:
                drink_name = pending_tasks[0]['drink_name']
            else:
                return "现在没有需要确认的喝水任务。"
        
        scheduled_time = None
        for drink in pending_tasks:
            if drink['drink_name'] == drink_name:
                scheduled_time = drink['time']
                break
        if scheduled_time is None:
            drinks = self.schedule_manager.get_today_drinks()
            for drink in drinks:
                if drink['drink_name'] == drink_name:
                    scheduled_time = drink['time']
                    break
        
        if not scheduled_time:
            return f"今天没有安排{drink_name}。"
        
        # 标记为已喝
        success = self.schedule_manager.mark_drink_consumed(drink_name, scheduled_time, 'voice')
        
        if success:
            return f"好的，已记录{drink_name}{scheduled_time}已喝。"
        else:
            return "抱歉，记录失败，请稍后再试。"
    
    def _handle_diaper_confirmation(self, query: str) -> str:
        """处理换尿不湿确认"""
        diaper_type = self._extract_diaper_type(query)
        pending_tasks = self.schedule_manager.get_pending_diaper_tasks()
        
        if not diaper_type:
            if pending_tasks:
                diaper_type = pending_tasks[0]['diaper_type']
            else:
                return "现在没有需要确认的换尿不湿任务。"
        
        scheduled_time = None
        for diaper in pending_tasks:
            if diaper['diaper_type'] == diaper_type:
                scheduled_time = diaper['time']
                break
        if scheduled_time is None:
            diapers = self.schedule_manager.get_today_diapers()
            for diaper in diapers:
                if diaper['diaper_type'] == diaper_type:
                    scheduled_time = diaper['time']
                    break
        
        if not scheduled_time:
            return f"今天没有安排{diaper_type}的换尿不湿。"
        
        # 标记为已换
        success = self.schedule_manager.mark_diaper_changed(diaper_type, scheduled_time, 'voice')
        
        if success:
            return f"好的，已记录{diaper_type}{scheduled_time}已换尿不湿。"
        else:
            return "抱歉，记录失败，请稍后再试。"
    
    def get_current_reminder(self) -> Optional[Dict]:
        """获取当前应该提醒的任务"""
        reminders = self.get_due_reminders()
        if reminders:
            return reminders[0]
        return None

    def get_due_reminders(
        self,
        now: Optional[datetime.datetime] = None,
        window_seconds: int = 300,
    ) -> List[Dict]:
        """获取当前时间窗口内应提醒的任务"""
        if now is None:
            now = datetime.datetime.now()
        tasks = self.schedule_manager.get_today_tasks()
        reminders = []
        for task in tasks:
            task_time = datetime.datetime.strptime(task['time'], '%H:%M')
            scheduled_at = now.replace(hour=task_time.hour, minute=task_time.minute, second=0, microsecond=0)
            time_diff = (now - scheduled_at).total_seconds()
            
            if time_diff < 0 or time_diff > window_seconds:
                continue
            if task['type'] == 'medicine':
                status = self.schedule_manager.check_medicine_status(task['name'][1:])
                if task['time'] in status.get('completed_times', []):
                    continue
            elif task['type'] == 'drink':
                status = self.schedule_manager.check_drink_status(task['name'][1:])
                if task['time'] in status.get('completed_times', []):
                    continue
            elif task['type'] == 'diaper':
                if self.schedule_manager.is_diaper_completed(task['name'], task['time']):
                    continue
            elif self.schedule_manager.is_task_completed(task['name'], task['type'], task['time']):
                continue
            reminders.append(task)
        return reminders
    
    def format_reminder_message(self, task: Dict) -> str:
        """格式化提醒消息"""
        if task['type'] == 'medicine':
            return f"你好呀,小安提醒您该吃药了,请服用{self._format_name_for_tts(task['name'][1:])}。"
        elif task['type'] == 'drink':
            return f"你好呀,小安提醒您该喝水了,请喝{self._format_name_for_tts(task['name'][1:])}。"
        elif task['type'] == 'diaper':
            return f"你好呀,小安提醒您该换{task['name']}尿不湿了。"
        elif task['type'] == 'exercise':
            return f"现在开始{task['name']}，请到摄像头前进行活动。"
        else:
            return f"现在开始{task['name']}。"

    def format_confirmation_message(self, task: Dict) -> str:
        """格式化二次确认消息"""
        if task['type'] == 'medicine':
            return f"你好呀，小安想确认一下{self._format_name_for_tts(task['name'][1:])}吃过了吗？"
        elif task['type'] == 'drink':
            return f"你好呀，小安想确认一下{self._format_name_for_tts(task['name'][1:])}喝过了吗？"
        elif task['type'] == 'diaper':
            return f"你好呀，小安想确认一下{task['name']}尿不湿换过了吗？"
        return f"{task['name']}完成了吗？"
