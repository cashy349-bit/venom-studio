"""Separate owner lane. No owner job is placed in a waiting queue."""
from concurrent.futures import ThreadPoolExecutor
from threading import BoundedSemaphore, Lock

class Jobs:
    def __init__(self, owner, owner_workers=4, user_workers=4):
        self.owner=owner
        self.owner_pool=ThreadPoolExecutor(max_workers=owner_workers,thread_name_prefix='owner')
        self.user_pool=ThreadPoolExecutor(max_workers=user_workers,thread_name_prefix='user')
        self.owner_slots=BoundedSemaphore(owner_workers)
        self.user_slots=BoundedSemaphore(user_workers)
        self.active=set(); self.guard=Lock()
    def submit(self,u,fn):
        owner=u==self.owner
        slots=self.owner_slots if owner else self.user_slots
        if not slots.acquire(False): return False
        with self.guard:
            if u in self.active:
                slots.release(); return False
            self.active.add(u)
        def run():
            try: fn()
            finally:
                with self.guard: self.active.discard(u)
                slots.release()
        try: (self.owner_pool if owner else self.user_pool).submit(run)
        except Exception:
            with self.guard: self.active.discard(u)
            slots.release(); raise
        return True
    def close(self):
        self.owner_pool.shutdown(); self.user_pool.shutdown()
