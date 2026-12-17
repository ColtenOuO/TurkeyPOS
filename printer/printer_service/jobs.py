# printer/printer_service/jobs.py
"""
列印佇列：單一 worker thread 依序送出，保證同一時間只有一張單寫入印表機
(兩張同時寫會讓資料交錯，印出亂碼)。
失敗的工作保留在清單中，可以透過 API 重印，不會默默丟掉。
"""
import logging
import queue
import threading
import time
import uuid
from collections import OrderedDict
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional

logger = logging.getLogger(__name__)

KEEP_JOBS = 200


@dataclass
class Job:
    kind: str
    label: str
    data: bytes = field(repr=False)
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    status: str = "queued"
    attempts: int = 0
    error: Optional[str] = None
    created_at: datetime = field(default_factory=datetime.now)
    finished_at: Optional[datetime] = None
    duration_ms: Optional[int] = None


class PrintQueue:
    def __init__(self, transport):
        self.transport = transport
        self._queue: "queue.Queue[Optional[Job]]" = queue.Queue()
        self._jobs: "OrderedDict[str, Job]" = OrderedDict()
        self._lock = threading.Lock()
        self._thread: Optional[threading.Thread] = None

    def start(self):
        self._thread = threading.Thread(target=self._run, name="print-worker", daemon=True)
        self._thread.start()

    def stop(self):
        self._queue.put(None)
        if self._thread:
            self._thread.join(timeout=10)

    def submit(self, kind: str, label: str, data: bytes) -> Job:
        job = Job(kind=kind, label=label, data=data)
        with self._lock:
            self._jobs[job.id] = job
            while len(self._jobs) > KEEP_JOBS:
                self._jobs.popitem(last=False)
        self._queue.put(job)
        return job

    def retry(self, job_id: str) -> Optional[Job]:
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None or job.status in ("queued", "printing"):
                return job
            job.status, job.error, job.finished_at = "queued", None, None
        self._queue.put(job)
        return job

    def get(self, job_id: str) -> Optional[Job]:
        with self._lock:
            return self._jobs.get(job_id)

    def recent(self, limit: int = 50, status: Optional[str] = None) -> list[Job]:
        with self._lock:
            jobs = [j for j in reversed(self._jobs.values()) if status is None or j.status == status]
        return jobs[:limit]

    def _run(self):
        while True:
            job = self._queue.get()
            if job is None:
                return
            job.status = "printing"
            job.attempts += 1
            t0 = time.monotonic()
            try:
                self.transport.send(job.data)
                job.status = "done"
            except Exception as e:  # 任何錯誤都不能讓 worker 掛掉
                job.status, job.error = "failed", str(e)
                logger.error("列印失敗 %s (%s)：%s", job.id, job.label, e)
            job.duration_ms = int((time.monotonic() - t0) * 1000)
            job.finished_at = datetime.now()
