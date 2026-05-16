from datetime import datetime

from PySide6.QtCore import QObject

from app.storage import database as db


class TimerController(QObject):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._current_record_id = None
        self._current_task_id = None
        self._start_time = None

    @property
    def is_running(self):
        return self._current_record_id is not None

    @property
    def current_task_id(self):
        return self._current_task_id

    def start(self, task_id):
        if self._current_record_id:
            self.stop()
        self._current_record_id = db.start_timer(task_id)
        self._current_task_id = task_id
        self._start_time = datetime.now()
        return self._current_record_id

    def stop(self):
        if self._current_record_id:
            db.stop_timer(self._current_record_id)
            rid = self._current_record_id
            self._current_record_id = None
            self._current_task_id = None
            self._start_time = None
            return rid
        return None

    def get_elapsed_seconds(self):
        if not self._start_time:
            return 0
        return (datetime.now() - self._start_time).total_seconds()

    def get_running_timer(self):
        return db.get_running_timer()

    def get_daily_stats(self):
        return db.get_daily_stats()

    def get_weekly_stats(self):
        return db.get_weekly_stats()

    def get_total_stats(self):
        return db.get_total_stats()

    def get_records(self, task_id, limit=50):
        return db.get_records_for_task(task_id, limit)
