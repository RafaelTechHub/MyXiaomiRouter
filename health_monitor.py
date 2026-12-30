"""Low-frequency, read-only samples during an authenticated router session."""
import logging
import threading

import health_history
import management as mg
import settings as s

LOG = logging.getLogger(__name__)


def sample(client, permitted):
    """Never interpret an API failure as a disconnected WAN."""
    result = {}
    for path in (s.STATUS, s.WAN, mg.MULTI, mg.WAN2):
        if not permitted():
            return None
        if path in (mg.MULTI, mg.WAN2) and not s.validated(result):
            break
        try:
            row = client.api(path)
            if isinstance(row, dict):
                if path == s.WAN and s.validated(result) and permitted():
                    row = s.primary_status(client, row)
                result[path] = row
        except (RuntimeError, ValueError, TypeError, KeyError):
            pass
        if s.STATUS not in result:
            break
    return result


def save(host, data):
    try:
        health_history.record(host, data)
    except Exception as error:
        # A locked database must not prevent sign-in. Never log router data.
        LOG.warning("Health history unavailable (%s)", type(error).__name__)


class Monitor:
    def __init__(self, client, active, interval=60):
        self.client = client
        self.active = active
        self.interval = interval
        self.stop = threading.Event()

    def start(self, initial=None):
        threading.Thread(target=self.run, args=(initial,), daemon=True,
                         name="WAN history").start()
        return self

    def allowed(self):
        return not self.stop.is_set() and self.active()

    def run(self, initial=None):
        if initial is not None and self.allowed():
            save(self.client.host, initial)
        del initial
        while not self.stop.wait(self.interval):
            try:
                if self.allowed():
                    data = sample(self.client, self.allowed)
                    if data is not None and self.allowed():
                        if s.validated(data) and mg.MULTI in data:
                            try:
                                import quality_probe
                                quality_probe.automatic(self.client, data, self.allowed)
                            except Exception as error:
                                LOG.warning("Automatic check skipped (%s)", type(error).__name__)
                        if self.allowed():
                            save(self.client.host, data)
                    del data
            except Exception as error:
                LOG.warning("Health sample skipped (%s)", type(error).__name__)
