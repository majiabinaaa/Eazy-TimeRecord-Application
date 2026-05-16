from dataclasses import dataclass, field
from datetime import datetime


@dataclass
class Task:
    id: int = 0
    name: str = ""
    color: str = "#4A90D9"
    icon: str = "●"
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())
    is_archived: bool = False
    total_duration: int = 0

    @classmethod
    def from_dict(cls, d):
        return cls(
            id=d.get("id", 0),
            name=d.get("name", ""),
            color=d.get("color", "#4A90D9"),
            icon=d.get("icon", "●"),
            created_at=d.get("created_at", ""),
            is_archived=bool(d.get("is_archived", 0)),
            total_duration=d.get("total", d.get("total_duration", 0)),
        )

    def to_dict(self):
        return {
            "id": self.id,
            "name": self.name,
            "color": self.color,
            "icon": self.icon,
            "created_at": self.created_at,
            "is_archived": int(self.is_archived),
            "total_duration": self.total_duration,
        }


# Predefined task colors for quick selection
PRESET_COLORS = [
    "#4A90D9",  # Blue
    "#50C878",  # Green
    "#FF6B6B",  # Red
    "#FFA500",  # Orange
    "#9B59B6",  # Purple
    "#1ABC9C",  # Teal
    "#F39C12",  # Amber
    "#E91E63",  # Pink
    "#00BCD4",  # Cyan
    "#8BC34A",  # Lime
]
