from dataclasses import dataclass, field
from datetime import datetime


@dataclass
class TimeRecord:
    id: int = 0
    task_id: int = 0
    start_time: str = ""
    end_time: str = ""
    duration: int = 0

    @classmethod
    def from_dict(cls, d):
        return cls(
            id=d.get("id", 0),
            task_id=d.get("task_id", 0),
            start_time=d.get("start_time", ""),
            end_time=d.get("end_time", ""),
            duration=d.get("duration", 0),
        )

    @property
    def is_running(self):
        return not self.end_time

    @property
    def duration_formatted(self):
        h = self.duration // 3600
        m = (self.duration % 3600) // 60
        s = self.duration % 60
        return f"{h:02d}:{m:02d}:{s:02d}"
