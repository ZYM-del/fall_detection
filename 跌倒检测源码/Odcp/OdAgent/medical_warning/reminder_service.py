# -*- coding: utf-8 -*-
"""
提醒服务 - 处理定时提醒和语音交互
"""
import datetime
import os
import time
import threading
from typing import Optional, Callable
import logging

try:
    from .schedule_manager import ScheduleManager
    from .voice_schedule_interface import ScheduleVoiceInterface
except ImportError:
    from schedule_manager import ScheduleManager
    from voice_schedule_interface import ScheduleVoiceInterface

class ReminderService:
    """提醒服务类"""
    
    def __init__(self, schedule_manager: ScheduleManager, 
                 tts_callback: Callable[[str], None] = None,
                 stt_callback: Callable[[], str] = None):
        self.schedule_manager = schedule_manager
        self.voice_interface = ScheduleVoiceInterface(schedule_manager)
        self.tts_callback = tts_callback  # 文字转语音回调
        self.stt_callback = stt_callback  # 语音转文字回调
        self.logger = logging.getLogger(__name__)
        self.is_running = False
        self.reminder_thread = None
        self.poll_interval_sec = int(os.getenv("MEDICAL_REMINDER_POLL_INTERVAL_SEC", "2"))  #轮询： 2s
        self.reminder_window_sec = int(os.getenv("MEDICAL_REMINDER_WINDOW_SEC", "300")) 
        self.initial_followup_delay_sec = int(os.getenv("MEDICAL_INITIAL_FOLLOWUP_DELAY_SEC", "10")) # 首次后确认延时： 10s
        self.repeat_reminder_interval_sec = int(os.getenv("MEDICAL_REPEAT_REMINDER_INTERVAL_SEC", "30")) # 后续重复提醒： 30s
        self.reminder_interval_sec = self.repeat_reminder_interval_sec  
        self.confirmation_timeout_sec = int(os.getenv("MEDICAL_CONFIRMATION_TIMEOUT_SEC", "8"))# 确认等待超时
        self.max_confirmation_attempts = int(os.getenv("MEDICAL_MAX_CONFIRMATION_ATTEMPTS", "5")) # 最大自动提醒次数
        self.reminder_states = {}
        self.pending_initial_reminder_sessions = {}
        self.pending_confirmation_sessions = {}
        
    def set_tts_callback(self, callback: Callable[[str], None]):
        """设置语音合成回调"""
        self.tts_callback = callback
    
    def set_stt_callback(self, callback: Callable[[], str]):
        """设置语音识别回调"""
        self.stt_callback = callback
    
    def start(self):
        """启动提醒服务"""
        if self.is_running:
            return
        
        self.is_running = True
        self.reminder_thread = threading.Thread(target=self._reminder_loop, daemon=True)
        self.reminder_thread.start()
        self.logger.info("提醒服务已启动")
    
    def stop(self):
        """停止提醒服务"""
        self.is_running = False
        if self.reminder_thread:
            self.reminder_thread.join(timeout=5)
        self.logger.info("提醒服务已停止")
    
    def _reminder_loop(self):
        """提醒循环"""
        while self.is_running:
            try:
                current_time = datetime.datetime.now()
                due_tasks = self.voice_interface.get_due_reminders(
                    now=current_time,
                    window_seconds=self.reminder_window_sec,
                )
                due_task_keys = set()
                for task in due_tasks:
                    task_key = self._build_task_key(task)
                    due_task_keys.add(task_key)
                    self._process_due_task(task, task_key, current_time)
                self._cleanup_old_reminders(due_task_keys)
                time.sleep(self.poll_interval_sec)
            except Exception as e:
                self.logger.error(f"提醒循环出错: {e}")
                time.sleep(self.poll_interval_sec)

    def _process_due_task(self, task: dict, task_key: str, current_time: datetime.datetime):
        task_type = task.get("type", "medicine")
        
        if task_type == "medicine":
            self._process_medicine_task(task, task_key, current_time)
        elif task_type in ["drink", "diaper"]:
            self._process_childcare_task(task, task_key, current_time)
        else:
            self._process_general_task(task, task_key, current_time)

    def _process_medicine_task(self, task: dict, task_key: str, current_time: datetime.datetime):
        state = self.reminder_states.get(task_key)
        if state is None:
            state = {
                "task": dict(task),
                "initial_sent": False,
                "initial_session_id": None,
                "confirmation_attempts": 0,
                "awaiting_session_id": None,
                "awaiting_deadline": None,
                "next_action_at": current_time,
                "stopped": False,
            }
            self.reminder_states[task_key] = state
        else:
            state["task"] = dict(task)

        if state["stopped"]:
            return

        if task["time"] in self.schedule_manager.check_medicine_status(task["name"][1:]).get("completed_times", []):
            self._clear_task_state(task_key)
            return

        if state.get("initial_session_id"):
            return
        awaiting_session_id = state.get("awaiting_session_id")
        awaiting_deadline = state.get("awaiting_deadline")
        if awaiting_session_id and awaiting_deadline is None:
            return
        if awaiting_deadline and current_time < awaiting_deadline:
            return
        if awaiting_deadline and current_time >= awaiting_deadline:
            state["awaiting_session_id"] = None
            state["awaiting_deadline"] = None
            if state["confirmation_attempts"] >= self.max_confirmation_attempts:
                state["stopped"] = True
                return
            state["next_action_at"] = current_time + datetime.timedelta(seconds=self.reminder_interval_sec)
            return

        next_action_at = state.get("next_action_at")
        if next_action_at and current_time < next_action_at:
            return

        if not state["initial_sent"]:
            self.send_first_medicine_reminder(task_key)
            return

        if state["confirmation_attempts"] >= self.max_confirmation_attempts:
            state["stopped"] = True
            return

        self.send_followup_medicine_reminder(task_key)

    def _process_childcare_task(self, task: dict, task_key: str, current_time: datetime.datetime):
        """处理儿童看护任务（喝水、换尿不湿）"""
        state = self.reminder_states.get(task_key)
        if state is None:
            state = {
                "task": dict(task),
                "initial_sent": False,
                "initial_session_id": None,
                "confirmation_attempts": 0,
                "awaiting_session_id": None,
                "awaiting_deadline": None,
                "next_action_at": current_time,
                "stopped": False,
            }
            self.reminder_states[task_key] = state
        else:
            state["task"] = dict(task)

        if state["stopped"]:
            return

        # 检查是否已完成
        task_type = task.get("type", "")
        task_name = task.get("name", "")
        task_time = task.get("time", "")
        
        if task_type == "drink":
            if task_time in self.schedule_manager.check_drink_status(task_name[1:]).get("completed_times", []):
                self._clear_task_state(task_key)
                return
        elif task_type == "diaper":
            if self.schedule_manager.is_diaper_completed(task_name, task_time):
                self._clear_task_state(task_key)
                return

        if state.get("initial_session_id"):
            return
        awaiting_session_id = state.get("awaiting_session_id")
        awaiting_deadline = state.get("awaiting_deadline")
        if awaiting_session_id and awaiting_deadline is None:
            return
        if awaiting_deadline and current_time < awaiting_deadline:
            return
        if awaiting_deadline and current_time >= awaiting_deadline:
            state["awaiting_session_id"] = None
            state["awaiting_deadline"] = None
            if state["confirmation_attempts"] >= self.max_confirmation_attempts:
                state["stopped"] = True
                return
            state["next_action_at"] = current_time + datetime.timedelta(seconds=self.reminder_interval_sec)
            return

        next_action_at = state.get("next_action_at")
        if next_action_at and current_time < next_action_at:
            return

        if not state["initial_sent"]:
            self.send_first_childcare_reminder(task_key)
            return

        if state["confirmation_attempts"] >= self.max_confirmation_attempts:
            state["stopped"] = True
            return

        self.send_followup_childcare_reminder(task_key)

    def _process_general_task(self, task: dict, task_key: str, current_time: datetime.datetime):
        state = self.reminder_states.get(task_key)
        if state is None:
            state = {
                "task": dict(task),
                "next_action_at": current_time,
            }
            self.reminder_states[task_key] = state
        else:
            state["task"] = dict(task)

        next_action_at = state.get("next_action_at")
        if next_action_at and current_time < next_action_at:
            return
        if self._emit_tts(
            self.voice_interface.format_reminder_message(task),
            {
                "kind": "general_reminder",
                "task_key": task_key,
                "task": dict(task),
            },
        ):
            state["next_action_at"] = current_time + datetime.timedelta(seconds=self.reminder_interval_sec)

    def _emit_tts(self, text: str, metadata: Optional[dict] = None) -> bool:
        try:
            if self.tts_callback:
                try:
                    result = self.tts_callback(text, metadata or {})
                except TypeError:
                    result = self.tts_callback(text)
                return result is not False
            self.logger.info(f"提醒: {text}")
            return True
        except Exception as e:
            self.logger.error(f"语音播报失败: {e}")
            return False

    def send_first_medicine_reminder(self, task_key: str) -> bool:
        state = self.reminder_states.get(task_key)
        if state is None:
            return False
        task = state["task"]
        session_id = f"medical-initial-{abs(hash(task_key))}-{int(time.time() * 1000)}"
        if self._emit_tts(
            self.voice_interface.format_reminder_message(task),
            {
                "kind": "medicine_initial",
                "task_key": task_key,
                "task": dict(task),
                "session_id": session_id,
                "trace_id": session_id,
            },
        ):
            state["initial_sent"] = True
            state["initial_session_id"] = session_id
            state["next_action_at"] = None
            self.pending_initial_reminder_sessions[session_id] = task_key
            return True
        return False

    def send_first_childcare_reminder(self, task_key: str) -> bool:
        """发送首次儿童看护提醒"""
        state = self.reminder_states.get(task_key)
        if state is None:
            return False
        task = state["task"]
        session_id = f"childcare-initial-{abs(hash(task_key))}-{int(time.time() * 1000)}"
        if self._emit_tts(
            self.voice_interface.format_reminder_message(task),
            {
                "kind": "childcare_initial",
                "task_key": task_key,
                "task": dict(task),
                "session_id": session_id,
                "trace_id": session_id,
            },
        ):
            state["initial_sent"] = True
            state["initial_session_id"] = session_id
            state["next_action_at"] = None
            self.pending_initial_reminder_sessions[session_id] = task_key
            return True
        return False

    def send_followup_medicine_reminder(self, task_key: str) -> Optional[str]:
        state = self.reminder_states.get(task_key)
        if state is None:
            return None
        task = state["task"]
        session_id = self._build_confirmation_session_id(task_key)
        metadata = {
            "kind": "medicine_confirmation",
            "task_key": task_key,
            "task": dict(task),
            "session_id": session_id,
            "trace_id": session_id,
        }
        if self._emit_tts(self.voice_interface.format_confirmation_message(task), metadata):
            state["confirmation_attempts"] += 1
            state["awaiting_session_id"] = session_id
            state["awaiting_deadline"] = None
            state["confirmation_stt_started"] = False
            self.pending_confirmation_sessions[session_id] = task_key
            return session_id
        return None

    def send_followup_childcare_reminder(self, task_key: str) -> Optional[str]:
        """发送后续儿童看护提醒"""
        state = self.reminder_states.get(task_key)
        if state is None:
            return None
        task = state["task"]
        session_id = self._build_confirmation_session_id(task_key)
        metadata = {
            "kind": "childcare_confirmation",
            "task_key": task_key,
            "task": dict(task),
            "session_id": session_id,
            "trace_id": session_id,
        }
        if self._emit_tts(self.voice_interface.format_confirmation_message(task), metadata):
            state["confirmation_attempts"] += 1
            state["awaiting_session_id"] = session_id
            state["awaiting_deadline"] = None
            state["confirmation_stt_started"] = False
            self.pending_confirmation_sessions[session_id] = task_key
            return session_id
        return None

    def _build_task_key(self, task: dict) -> str:
        return f"{task['type']}::{task['name']}::{task['time']}"

    def _build_confirmation_session_id(self, task_key: str) -> str:
        return f"medical-confirm-{abs(hash(task_key))}-{int(time.time() * 1000)}"

    def is_confirmation_session(self, session_id: Optional[str]) -> bool:
        return bool(session_id and session_id in self.pending_confirmation_sessions)

    def mark_initial_reminder_played(self, session_id: Optional[str]) -> bool:
        if not session_id or session_id not in self.pending_initial_reminder_sessions:
            return False
        task_key = self.pending_initial_reminder_sessions.pop(session_id, None)
        state = self.reminder_states.get(task_key)
        if state is None or state.get("initial_session_id") != session_id:
            return False
        state["initial_session_id"] = None
        state["next_action_at"] = datetime.datetime.now() + datetime.timedelta(seconds=self.initial_followup_delay_sec)
        return True

    def mark_confirmation_prompt_played(self, session_id: Optional[str]) -> bool:
        if not session_id or session_id not in self.pending_confirmation_sessions:
            return False
        task_key = self.pending_confirmation_sessions[session_id]
        state = self.reminder_states.get(task_key)
        if state is None or state.get("awaiting_session_id") != session_id:
            return False
        state["awaiting_deadline"] = datetime.datetime.now() + datetime.timedelta(seconds=self.confirmation_timeout_sec)
        return True

    def claim_confirmation_stt_start(self, session_id: Optional[str]) -> bool:
        if not session_id or session_id not in self.pending_confirmation_sessions:
            return False
        task_key = self.pending_confirmation_sessions[session_id]
        state = self.reminder_states.get(task_key)
        if state is None or state.get("awaiting_session_id") != session_id:
            return False
        if state.get("confirmation_stt_started"):
            return False
        state["confirmation_stt_started"] = True
        return True

    def handle_confirmation_session_result(self, session_id: Optional[str], text: str) -> Optional[dict]:
        if not session_id or session_id not in self.pending_confirmation_sessions:
            return None
        task_key = self.pending_confirmation_sessions.pop(session_id, None)
        state = self.reminder_states.get(task_key)
        if state is None:
            return {"handled": True, "reply": None}

        task = state["task"]
        state["awaiting_session_id"] = None
        state["awaiting_deadline"] = None
        state["confirmation_stt_started"] = False
        normalized_text = (text or "").strip()

        task_type = task.get("type", "medicine")
        
        if task_type == "medicine":
            if normalized_text and self.voice_interface.is_positive_confirmation(normalized_text):
                success = self.schedule_manager.mark_medicine_taken(task["name"][1:], task["time"], "voice")
                if success:
                    self._clear_task_state(task_key)
                    return {
                        "handled": True,
                        "reply": f"好的，已记录{task['name'][1:]}{task['time']}已服用。",
                    }
                return {
                    "handled": True,
                    "reply": "抱歉，记录失败，请稍后再试。",
                }
        elif task_type == "drink":
            if normalized_text and self.voice_interface.is_positive_confirmation(normalized_text):
                success = self.schedule_manager.mark_drink_consumed(task["name"][1:], task["time"], "voice")
                if success:
                    self._clear_task_state(task_key)
                    return {
                        "handled": True,
                        "reply": f"好的，已记录{task['name'][1:]}{task['time']}已喝。",
                    }
                return {
                    "handled": True,
                    "reply": "抱歉，记录失败，请稍后再试。",
                }
        elif task_type == "diaper":
            if normalized_text and self.voice_interface.is_positive_confirmation(normalized_text):
                success = self.schedule_manager.mark_diaper_changed(task["name"], task["time"], "voice")
                if success:
                    self._clear_task_state(task_key)
                    return {
                        "handled": True,
                        "reply": f"好的，已记录{task['name']}{task['time']}已换尿不湿。",
                    }
                return {
                    "handled": True,
                    "reply": "抱歉，记录失败，请稍后再试。",
                }

        if state["confirmation_attempts"] >= self.max_confirmation_attempts:
            state["stopped"] = True
        else:
            state["next_action_at"] = datetime.datetime.now() + datetime.timedelta(seconds=self.reminder_interval_sec)
        return {"handled": True, "reply": None}

    def handle_confirmation_session_error(self, session_id: Optional[str]) -> bool:
        if not session_id or session_id not in self.pending_confirmation_sessions:
            return False
        task_key = self.pending_confirmation_sessions.pop(session_id, None)
        state = self.reminder_states.get(task_key)
        if state is None:
            return True
        state["awaiting_session_id"] = None
        state["awaiting_deadline"] = None
        state["confirmation_stt_started"] = False
        if state["confirmation_attempts"] >= self.max_confirmation_attempts:
            state["stopped"] = True
        else:
            state["next_action_at"] = datetime.datetime.now() + datetime.timedelta(seconds=self.reminder_interval_sec)
        return True

    def _clear_task_state(self, task_key: str):
        state = self.reminder_states.pop(task_key, None)
        if not state:
            return
        initial_session_id = state.get("initial_session_id")
        if initial_session_id:
            self.pending_initial_reminder_sessions.pop(initial_session_id, None)
        awaiting_session_id = state.get("awaiting_session_id")
        if awaiting_session_id:
            self.pending_confirmation_sessions.pop(awaiting_session_id, None)

    def _cleanup_old_reminders(self, active_task_keys: set):
        expired_keys = [task_key for task_key in self.reminder_states if task_key not in active_task_keys]
        for task_key in expired_keys:
            self._clear_task_state(task_key)
    
    def handle_voice_command(self, command: str) -> str:
        """处理语音命令"""
        try:
            confirmation_reply = self.handle_voice_confirmation(command)
            if confirmation_reply:
                return confirmation_reply
            return self.voice_interface.handle_voice_query(command)
        except Exception as e:
            self.logger.error(f"处理语音命令失败: {e}")
            return "抱歉，处理命令时出现错误，请再试一次。"

    def handle_voice_confirmation(self, command: str) -> Optional[str]:
        """处理语音确认"""
        return self.voice_interface.handle_voice_confirmation(command)

    def can_handle_voice_command(self, command: str) -> bool:
        """判断是否由提醒模块处理"""
        return self.voice_interface.can_handle_voice_command(command)
    
    def check_pending_tasks(self) -> str:
        """检查待完成的任务"""
        try:
            tasks = self.schedule_manager.get_today_tasks()
            current_time = datetime.datetime.now().strftime('%H:%M')
            
            pending_tasks = []
            for task in tasks:
                if task['time'] <= current_time:
                    # 检查是否已完成
                    task_type = task.get('type', 'medicine')
                    task_name = task.get('name', '')
                    task_time = task.get('time', '')
                    
                    if task_type == 'medicine':
                        status = self.schedule_manager.check_medicine_status(task_name[1:])
                        if task_time not in status.get('completed_times', []):
                            pending_tasks.append(task)
                    elif task_type == 'drink':
                        status = self.schedule_manager.check_drink_status(task_name[1:])
                        if task_time not in status.get('completed_times', []):
                            pending_tasks.append(task)
                    elif task_type == 'diaper':
                        if not self.schedule_manager.is_diaper_completed(task_name, task_time):
                            pending_tasks.append(task)
                    else:
                        if not self.schedule_manager.is_task_completed(task_name, task_type, task_time):
                            pending_tasks.append(task)
            
            if pending_tasks:
                response = "您还有以下任务未完成："
                for task in pending_tasks[:3]:  # 最多说3个
                    task_type = task.get('type', '')
                    task_name = task.get('name', '')
                    if task_type == 'medicine':
                        response += f"{task['time']}的{task_name[1:]}药；"
                    elif task_type == 'drink':
                        response += f"{task['time']}的{task_name[1:]}水；"
                    elif task_type == 'diaper':
                        response += f"{task['time']}换{task_name}尿不湿；"
                    else:
                        response += f"{task['time']}的{task_name}；"
                return response.rstrip('；') + "。"
            else:
                return "您今天的任务都完成了"
                
        except Exception as e:
            self.logger.error(f"检查待完成任务失败: {e}")
            return "检查任务状态时出现错误。"
