from __future__ import annotations

import json
import threading
from datetime import datetime, timezone
from typing import Callable, Optional

from crewai.tools import BaseTool
from pydantic import BaseModel, Field

from app.config import BASE_DIR, get_settings

_file_lock = threading.Lock()


class LogInput(BaseModel):
    run_id: str = Field(..., description="Run id")
    question: str
    assistant_answer: str = ""
    search_answer: str = ""
    final_answer: str = ""
    status: str = "ok"


def write_text_log(rec: LogInput) -> bool:
    s = get_settings()
    ts = datetime.now(timezone.utc).isoformat()
    block = (
        f"=== {ts} | run {rec.run_id} | status: {rec.status} ===\n"
        f"Question: {rec.question}\n"
        f"Assistant answer: {rec.assistant_answer or '(none)'}\n"
        f"Search answer: {rec.search_answer or '(none)'}\n"
        f"Final answer: {rec.final_answer or '(none)'}\n\n"
    )
    try:
        with _file_lock, open(s.log_file, "a", encoding="utf-8") as f:
            f.write(block)
        return True
    except OSError:
        return False


def write_sheet_row(rec: LogInput) -> tuple[bool, Optional[int], str]:
    """Returns (saved, row_number, note). Never raises."""
    s = get_settings()
    if not s.google_service_account_json or not s.google_sheet_id:
        return False, None, "Google Sheets not configured"
    try:
        import gspread

        path = s.google_service_account_json
        from pathlib import Path

        p = Path(path)
        if not p.is_absolute():
            p = BASE_DIR / p
        if not p.exists():
            return False, None, "Service account file not found"
        gc = gspread.service_account(filename=str(p))
        sh = gc.open_by_key(s.google_sheet_id)
        try:
            ws = sh.worksheet(s.google_sheet_tab)
        except gspread.WorksheetNotFound:
            ws = sh.add_worksheet(title=s.google_sheet_tab, rows=1000, cols=7)
            ws.append_row(
                ["timestamp", "run_id", "question", "assistant_answer", "search_answer", "final_answer", "status"]
            )
        ts = datetime.now(timezone.utc).isoformat()
        ws.append_row(
            [ts, rec.run_id, rec.question, rec.assistant_answer, rec.search_answer, rec.final_answer, rec.status],
            value_input_option="USER_ENTERED",
        )
        return True, len(ws.col_values(1)), "ok"
    except Exception as e:
        return False, None, f"Sheets error: {str(e)[:200]}"


class SaveSupportRecordTool(BaseTool):
    """Single entry point so the Entry Agent saves to both sinks deterministically."""

    name: str = "save_support_record"
    description: str = (
        "Save one support record to the local text log AND Google Sheets. "
        "Returns JSON {saved_text, saved_sheet, row_number}."
    )
    args_schema: type[BaseModel] = LogInput
    on_event: Optional[Callable] = None

    def _run(self, **kwargs) -> str:
        rec = LogInput(**kwargs)
        if self.on_event:
            self.on_event("tool_called", "entry", "Saving record…", None)
        saved_text = write_text_log(rec)
        saved_sheet, row, note = write_sheet_row(rec)
        if self.on_event:
            parts = []
            parts.append("Saved to text log" if saved_text else "Text log failed")
            parts.append("Saved to Google Sheets" if saved_sheet else f"Sheets skipped ({note})")
            self.on_event("tool_result", "entry", " · ".join(parts), {"saved_text": saved_text, "saved_sheet": saved_sheet})
        return json.dumps({"saved_text": saved_text, "saved_sheet": saved_sheet, "row_number": row, "note": note})
