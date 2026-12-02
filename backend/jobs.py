import threading
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4


class Cancelled(Exception):
    pass


class Job:
    def __init__(self):
        self.id = uuid4().hex
        self.lock = threading.RLock()
        self.cancelled = threading.Event()
        self.process = None
        self.data = {"id": self.id, "state": "queued", "percent": 0, "stage": "Queued"}

    def snapshot(self):
        with self.lock:
            return self.data.copy()

    def report(self, percent, stage):
        self.check()
        with self.lock:
            self.data.update(percent=round(percent, 1), stage=stage)

    def progress(self, percent):
        with self.lock:
            self.data["percent"] = max(self.data["percent"], round(percent, 1))

    def attach(self, process):
        with self.lock:
            self.process = process
            if self.cancelled.is_set() and process and process.poll() is None:
                process.kill()

    def check(self):
        if self.cancelled.is_set():
            raise Cancelled()

    def cancel(self):
        with self.lock:
            if self.data["state"] in ("queued", "running"):
                self.cancelled.set()
                if self.process and self.process.poll() is None:
                    self.process.kill()
                self.data["stage"] = "Cancelling"

    def run(self, work):
        try:
            self.check()
            with self.lock:
                self.data["state"] = "running"
            value = work(self)
            with self.lock:
                self.data.update(state="done", percent=100, stage="Complete", result=value)
        except Cancelled:
            with self.lock:
                self.data.update(state="cancelled", stage="Cancelled")
        except Exception as error:
            with self.lock:
                self.data.update(state="failed", stage="Failed", error=str(error))


pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="reelcraft")
jobs = {}
lock = threading.Lock()


def submit(work):
    job = Job()
    with lock:
        for key, old in list(jobs.items())[:-80]:
            if old.snapshot()["state"] in ("done", "failed", "cancelled"):
                jobs.pop(key)
        if len(jobs) >= 100:
            raise ValueError("Render queue is full")
        jobs[job.id] = job
    pool.submit(job.run, work)
    return job.snapshot()
