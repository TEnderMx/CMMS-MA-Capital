from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol

import customtkinter as ctk

from app.repositories import ToolkitRepository
from app.services import ToolkitService


class Refreshable(Protocol):
    def refresh(self) -> None: ...


@dataclass
class AppContext:
    root: ctk.CTk
    repo: ToolkitRepository
    service: ToolkitService
    branch: str = ""
    tabs: list[Refreshable] = field(default_factory=list)

    def refresh_all(self) -> None:
        for tab in self.tabs:
            tab.refresh()
