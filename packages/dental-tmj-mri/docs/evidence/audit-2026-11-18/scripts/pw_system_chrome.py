"""Audit-only pytest plugin: make playwright's chromium.launch() use the system Chrome
(no browser download is possible here). Nothing in the module is changed."""
import playwright.sync_api as _api
from playwright.sync_api import BrowserType

_orig = BrowserType.launch

def _launch(self, **kw):
    kw.setdefault("executable_path", "/usr/bin/google-chrome")
    kw.setdefault("args", ["--no-sandbox"])
    return _orig(self, **kw)

BrowserType.launch = _launch
