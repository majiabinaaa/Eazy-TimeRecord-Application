from PySide6.QtCore import QObject

from app.storage import database as db


class TaskController(QObject):
    def __init__(self, parent=None):
        super().__init__(parent)

    def get_all_tasks(self):
        tasks = db.get_all_tasks()
        for task in tasks:
            task["total_duration"] = db.get_task_total_duration(task["id"])
        return tasks

    def create_task(self, name, color="#4A90D9", icon="●"):
        return db.create_task(name, color, icon)

    def update_task(self, task_id, **kwargs):
        db.update_task(task_id, **kwargs)

    def delete_task(self, task_id):
        db.delete_task(task_id)

    def get_task(self, task_id):
        return db.get_task(task_id)

    def get_task_duration(self, task_id):
        return db.get_task_total_duration(task_id)
