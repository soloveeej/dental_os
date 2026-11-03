"""Downloader for ditto.ing.unimore.it, tested against a local stand-in of the portal."""
import io
import os
import subprocess
import sys
import urllib.parse
import zipfile
from pathlib import Path

import pytest

from dentalct import fetch
from fake_ditto import FakeDitto

FAST = dict(min_parallel=1 << 20, segment=256 << 10, chunk=64 << 10,
            backoff=lambda n: 0.01, every=1e9, login_tries=1)
NAME = "ToothFairy2_Dataset.zip"
FETCH_PY = Path(fetch.__file__)


def make_zip(size=3_000_000):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_STORED) as z:
        z.writestr("ToothFairy2_Dataset/dataset.json", "{}")
        z.writestr("ToothFairy2_Dataset/imagesTr/F001_0000.mha", os.urandom(size))
    return buf.getvalue()


def quiet(*_):
    pass


def test_parallel_download_survives_dropped_connections(tmp_path):
    payload = make_zip()
    logs = []
    with FakeDitto(payload, drop_first=5) as site:
        path = fetch.fetch_ditto(site.page_url, str(tmp_path), "ivan", "secret", name=NAME,
                                 connections=3, log=logs.append, **FAST)
    assert Path(path).read_bytes() == payload
    assert not Path(path + ".part").exists() and not Path(path + ".part.json").exists()
    assert any("знайшов архів" in m and "/download/" in m for m in logs)
    pieces = [r for r in site.file_requests if r and r != "bytes=0-0"]
    assert len(pieces) >= 12            # 3 MB in 256 KB pieces, plus the retried ones
    assert not any("secret" in m for m in logs)


def test_wrong_password_is_reported(tmp_path):
    with FakeDitto(make_zip(1000)) as site:
        with pytest.raises(fetch.LoginError, match="Please enter a correct username"):
            fetch.fetch_ditto(site.page_url, str(tmp_path), "ivan", "wrong", name=NAME, log=quiet, **FAST)
    assert site.logins == 0


def test_resume_after_an_outage(tmp_path):
    payload = make_zip(4_000_000)
    with FakeDitto(payload, die_after=len(payload) // 2) as site:
        with pytest.raises(fetch.FetchError, match="продовжиться"):
            fetch.fetch_ditto(site.page_url, str(tmp_path), "ivan", "secret", name=NAME,
                              connections=2, log=quiet, max_fails=2, **FAST)
        assert (tmp_path / (NAME + ".part.json")).exists()
        before = site.served
        site.die_after = None
        path = fetch.fetch_ditto(site.page_url, str(tmp_path), "ivan", "secret", name=NAME,
                                 connections=2, log=quiet, **FAST)
    assert Path(path).read_bytes() == payload
    assert site.served - before < 0.75 * len(payload)     # resumed, not started over


def test_server_without_ranges_uses_one_connection(tmp_path):
    payload = make_zip(2_000_000)
    with FakeDitto(payload, ranges=False, drop_first=1) as site:
        path = fetch.fetch_ditto(site.page_url, str(tmp_path), "ivan", "secret", name=NAME,
                                 connections=4, log=quiet, **FAST)
    assert Path(path).read_bytes() == payload
    assert site.transfers == 2          # the dropped transfer, then a complete one from the start


def test_expired_session_signs_in_again(tmp_path):
    payload = make_zip()
    with FakeDitto(payload, expire_after=4) as site:
        path = fetch.fetch_ditto(site.page_url, str(tmp_path), "ivan", "secret", name=NAME,
                                 connections=2, log=quiet, **FAST)
    assert Path(path).read_bytes() == payload
    assert site.logins >= 2


def test_link_choice_skips_checkpoints_code_and_pdfs(tmp_path):
    payload = make_zip(1_500_000)
    links = ('<a href="/toothfairy2/paper.pdf">Download the paper</a> '
             '<a href="/toothfairy2/get/">Download</a>')
    logs = []
    with FakeDitto(payload, link_html=links, file_path="/toothfairy2/get/") as site:
        path = fetch.fetch_ditto(site.page_url, str(tmp_path), "ivan", "secret", log=logs.append, **FAST)
    assert Path(path).name == NAME                 # name from Content-Disposition
    assert Path(path).read_bytes() == payload
    assert any("не zip" in m and "paper" in m for m in logs)
    page = fetch._Page("https://ditto.example/toothfairy2/")
    page.raw = ('<a href="/login/?next=%2Ftoothfairy2%2F">sign in</a><a href="#download">Get</a>'
                '<a href="https://github.com/x/y">Code</a><a href="/toothfairy2/checkpoints/">Checkpoints</a>'
                '<a href="/toothfairy2/download/ToothFairy2_Dataset.zip">Download</a>')
    page.feed(page.raw)
    cands = fetch._candidates(page, NAME, "toothfairy2")
    assert [c[0] for c in cands] == ["https://ditto.example/toothfairy2/download/ToothFairy2_Dataset.zip"]
    assert not fetch._zip_like({"filename": "paper.pdf", "ctype": "application/octet-stream"})
    assert fetch._zip_like({"filename": "get.php", "ctype": "application/zip"})
    assert fetch._zip_like({"filename": None, "ctype": "application/octet-stream"})


def test_explicit_address_and_missing_link(tmp_path):
    payload = make_zip(1_200_000)
    with FakeDitto(payload, link_html="<p>Downloads are paused</p>") as site:
        with pytest.raises(fetch.NotFound, match="DITTO_FILE_URL"):
            fetch.fetch_ditto(site.page_url, str(tmp_path), "ivan", "secret", name=NAME, log=quiet, **FAST)
        path = fetch.fetch_ditto(site.page_url, str(tmp_path), "ivan", "secret", name=NAME,
                                 url=site.url + site.file_path, log=quiet, **FAST)
    assert Path(path).read_bytes() == payload


def test_a_file_that_is_not_a_zip_is_refused(tmp_path):
    with FakeDitto(os.urandom(1_500_000), content_type="application/octet-stream") as site:
        with pytest.raises(fetch.FetchError, match="не є цілим zip"):
            fetch.fetch_ditto(site.page_url, str(tmp_path), "ivan", "secret", name=NAME, log=quiet, **FAST)
    assert list(tmp_path.iterdir()) == []


def test_command_line_runs_isolated_without_the_package(tmp_path):
    """The pod runs fetch.py with `python3 -I` before installing anything."""
    payload = make_zip(800_000)
    with FakeDitto(payload) as site:
        env = dict(os.environ, DITTO_USER="ivan", DITTO_PASSWORD="secret")
        ok = subprocess.run([sys.executable, "-I", str(FETCH_PY), "ditto-check", "--page", site.page_url],
                            env=env, capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL)
        assert ok.returncode == 0, ok.stdout + ok.stderr
        assert "успішний" in ok.stdout
        bad = subprocess.run([sys.executable, "-I", str(FETCH_PY), "ditto-check", "--page", site.page_url],
                             env=dict(env, DITTO_PASSWORD="nope"), capture_output=True, text=True,
                             timeout=60, stdin=subprocess.DEVNULL)
        assert bad.returncode == 2 and "вхід не вдався" in bad.stdout
        assert "nope" not in bad.stdout + bad.stderr
        got = subprocess.run([sys.executable, "-I", str(FETCH_PY), "ditto", "--page", site.page_url,
                              "--out", str(tmp_path), "--name", NAME], env=env, capture_output=True,
                             text=True, timeout=120, stdin=subprocess.DEVNULL)
        assert got.returncode == 0, got.stdout + got.stderr
    assert (tmp_path / NAME).read_bytes() == payload


def test_short_ranges_from_the_server_are_not_failures(tmp_path):
    payload = make_zip(2_000_000)
    waits = []
    opts = dict(FAST, backoff=lambda n: waits.append(n) or 0.01)
    with FakeDitto(payload, max_range=100_000) as site:
        path = fetch.fetch_ditto(site.page_url, str(tmp_path), "ivan", "secret", name=NAME,
                                 connections=2, log=quiet, **opts)
    assert Path(path).read_bytes() == payload
    assert waits == []                  # every short answer simply continued, no retry pauses


def test_whole_file_range_answered_with_200(tmp_path):
    payload = make_zip(1_500_000)
    logs = []
    opts = dict(FAST, segment=8 << 20)  # one piece = the whole file
    with FakeDitto(payload, full_range_200=True) as site:
        path = fetch.fetch_ditto(site.page_url, str(tmp_path), "ivan", "secret", name=NAME,
                                 log=logs.append, **opts)
    assert Path(path).read_bytes() == payload
    assert not any("одним з'єднанням" in m for m in logs)


def test_download_through_a_form_with_a_consent_box(tmp_path):
    payload = make_zip(1_200_000)
    logs = []
    with FakeDitto(payload, form_download=True) as site:
        path = fetch.fetch_ditto(site.page_url, str(tmp_path), "ivan", "secret", name=NAME,
                                 log=logs.append, **FAST)
    assert Path(path).read_bytes() == payload
    assert any("галочка згоди" in m for m in logs)


def test_site_that_limits_connections(tmp_path):
    payload = make_zip(3_000_000)
    logs = []
    with FakeDitto(payload, max_conn=2, chunk_delay=0.02) as site:
        path = fetch.fetch_ditto(site.page_url, str(tmp_path), "ivan", "secret", name=NAME,
                                 connections=4, log=logs.append, max_fails=3, **FAST)
    assert Path(path).read_bytes() == payload
    assert any("меншою кількістю" in m for m in logs)


def test_dataset_in_parts_gets_every_part(tmp_path):
    part1, part2 = make_zip(1_100_000), make_zip(900_000)
    links = ('<a href="/toothfairy3/download/ToothFairy3_part1.zip">Part 1</a> '
             '<a href="/toothfairy3/download/ToothFairy3_part2.zip">Part 2</a>')
    logs = []
    with FakeDitto(part1, slug="toothfairy3", file_name="ToothFairy3_part1.zip", link_html=links,
                   extra_files={"/toothfairy3/download/ToothFairy3_part2.zip": ("ToothFairy3_part2.zip", part2)}) as site:
        first = fetch.fetch_ditto(site.page_url, str(tmp_path), "ivan", "secret", log=logs.append, **FAST)
    assert Path(first).name == "ToothFairy3_part1.zip"
    assert (tmp_path / "ToothFairy3_part1.zip").read_bytes() == part1
    assert (tmp_path / "ToothFairy3_part2.zip").read_bytes() == part2
    assert any("2 архіви" in m for m in logs)


# ---- the real portal: the archive is not linked, the download button e-mails a link -------------
TF3 = dict(slug="toothfairy3", file_name="ToothFairy3_Dataset.zip")


def test_portal_that_emails_the_link(tmp_path):
    logs = []
    with FakeDitto(make_zip(1000), email_link=True, **TF3) as site:
        with pytest.raises(fetch.LinkSent) as err:
            fetch.fetch_ditto(site.page_url, str(tmp_path / "zips"), "ivan", "secret", log=logs.append,
                              debug_dir=str(tmp_path / "ditto"), **FAST)
    assert err.value.code == 6 and err.value.confident
    assert "sent to ivan@example.org" in err.value.said
    assert site.generate_requests == 1 and len(site.emails) == 1
    assert not site.unsubscribed
    assert any("прошу сайт надіслати" in m and "/toothfairy3/generate/link/dataset" in m for m in logs)
    assert not any(site.unsubscribe in m for m in logs)
    assert list((tmp_path / "zips").iterdir()) == []
    saved = sorted((tmp_path / "ditto").iterdir())
    text = "".join(p.read_text() for p in saved)
    assert any(p.name == "links.txt" for p in saved) and len(saved) >= 3
    assert site.unsubscribe not in text and "secret" not in text
    assert not any(t in text for t in site.tokens)              # CSRF values masked
    assert "generate/link/dataset" in text and "unsubscribe_email/…/" in text


def test_link_request_without_a_literal_address(tmp_path):
    """The button's script builds the address at run time: the portal's usual address is asked."""
    with FakeDitto(make_zip(1000), email_link=True, link_in_script=False, **TF3) as site:
        with pytest.raises(fetch.LinkSent):
            fetch.fetch_ditto(site.page_url, str(tmp_path), "ivan", "secret", log=quiet, **FAST)
    assert site.generate_requests == 1 and len(site.emails) == 1


def test_link_request_posted_with_csrf_and_a_json_answer(tmp_path):
    with FakeDitto(make_zip(1000), email_link=True, generate_method="post", **TF3) as site:
        with pytest.raises(fetch.LinkSent) as err:
            fetch.fetch_ditto(site.page_url, str(tmp_path), "ivan", "secret", log=quiet, **FAST)
    assert err.value.confident and len(site.emails) == 1


def test_emailed_link_downloads_through_one_connection(tmp_path):
    payload = make_zip(3_000_000)
    logs = []
    with FakeDitto(payload, email_link=True, **TF3) as site:
        link = site.make_link()
        path = fetch.fetch_ditto(site.page_url, str(tmp_path), "ivan", "secret", url=f"  '{link}' ",
                                 log=logs.append, **FAST)
    assert Path(path).name == "ToothFairy3_Dataset.zip" and Path(path).read_bytes() == payload
    assert site.file_requests == ["bytes=0-"]           # the probe and the download at once
    assert site.generate_requests == 0
    token = link.rstrip("/").rsplit("/", 1)[-1]
    assert not any(token in m for m in logs)            # tokens are masked in the log
    assert not list(tmp_path.glob(".*part*"))


def test_emailed_link_resumes_after_dropped_connections(tmp_path):
    payload = make_zip(2_000_000)
    with FakeDitto(payload, email_link=True, drop_first=2, **TF3) as site:
        path = fetch.fetch_ditto(site.page_url, str(tmp_path), "ivan", "secret", url=site.make_link(),
                                 log=quiet, **FAST)
    assert Path(path).read_bytes() == payload
    reqs = site.file_requests
    assert reqs[0] == "bytes=0-" and len(reqs) == 3
    assert all(r.startswith("bytes=") and r != "bytes=0-" for r in reqs[1:])   # continued


def test_fresh_link_continues_the_download(tmp_path):
    """The link died halfway; the link from a new e-mail continues the same file."""
    payload = make_zip(4_000_000)
    with FakeDitto(payload, email_link=True, die_after=len(payload) // 2, **TF3) as site:
        with pytest.raises(fetch.FetchError, match="продовжиться"):
            fetch.fetch_ditto(site.page_url, str(tmp_path), "ivan", "secret", url=site.make_link(),
                              log=quiet, max_fails=2, **FAST)
        site.expire_links()
        site.die_after = None
        before = site.served
        path = fetch.fetch_ditto(site.page_url, str(tmp_path), "ivan", "secret", url=site.make_link(),
                                 log=quiet, **FAST)
    assert Path(path).read_bytes() == payload
    assert site.served - before < 0.75 * len(payload)


def test_expired_link_is_reported(tmp_path):
    with FakeDitto(make_zip(1000), email_link=True, **TF3) as site:
        link = site.make_link()
        site.expire_links()
        with pytest.raises(fetch.NotFound, match="прострочене"):
            fetch.fetch_ditto(site.page_url, str(tmp_path), "ivan", "secret", url=link, log=quiet, **FAST)


def test_link_that_opens_a_page_with_the_file(tmp_path):
    payload = make_zip(1_500_000)
    with FakeDitto(payload, email_link=True, link_page=True, **TF3) as site:
        path = fetch.fetch_ditto(site.page_url, str(tmp_path), "ivan", "secret", url=site.make_link(),
                                 log=quiet, **FAST)
    assert Path(path).read_bytes() == payload


def test_secrets_are_masked():
    tok = "F2DmNKQ3LBfMn-tofK_E125RCwkhR4iShF80UoAkbwE"
    assert fetch._safe_url(f"https://d.it/unsubscribe_email/{tok}/?x=1") == "https://d.it/unsubscribe_email/…/"
    assert fetch._safe_url("https://d.it/media/ToothFairy3_logo_0AvP1M5.png").endswith("0AvP1M5.png")
    page = ('<input type="hidden" name="csrfmiddlewaretoken" value="abcDEF123456">'
            '<input type="text" value="keep"><script>var csrf_token = \'zzzzzzzz9999\';</script>'
            '<a href="/dl/?token=123abc&dataset=tf3">x</a>')
    out = fetch._sanitize(page)
    assert "abcDEF123456" not in out and "zzzzzzzz9999" not in out and "123abc" not in out
    assert 'value="keep"' in out and "dataset=tf3" in out
    assert fetch._split_urls(" 'https://a.b/x?y=1&amp;z=2' <https://a.b/2>, ") == [
        "https://a.b/x?y=1&z=2", "https://a.b/2"]


def _gmail(link, *, full=False):
    """The address Gmail's "Copy link address" gives for ``link``."""
    q = urllib.parse.quote(link, safe="" if full else ":/?")
    return f"https://www.google.com/url?q={q}&source=gmail&ust=1761750000000000&usg=AOvVaw2Xk9QJ"


def test_mail_client_wrappers_are_removed():
    inner = "https://ditto.ing.unimore.it/toothfairy3/download/Ab3dEf6hIj9kLm2nOp5qRs8t/?k=1&t=2"
    outlook = ("https://eur01.safelinks.protection.outlook.com/?url=" + urllib.parse.quote(inner, safe="")
               + "&data=05%7C02%7Civan%40example.org%7C&sdata=abc%3D&reserved=0")
    assert fetch._split_urls(_gmail(inner)) == [inner]
    assert fetch._split_urls(_gmail(inner, full=True)) == [inner]
    assert fetch._split_urls(f" '<{_gmail(inner).replace('&', '&amp;')}>' ") == [inner]
    assert fetch._split_urls(outlook) == [inner]
    assert fetch._split_urls(_gmail(outlook)) == [inner]             # a wrapped wrapper
    assert fetch._split_urls(f"{_gmail(inner)} {inner}") == [inner]  # the same link twice
    assert fetch.check_links(_gmail(inner)) == [(inner, "Gmail")]
    assert fetch.check_links(inner) == [(inner, None)]
    for keep in ("https://www.google.com/search?q=toothfairy3", "https://www.google.com/url?q=toothfairy3",
                 "https://ditto.ing.unimore.it/url?q=https://a.b/x"):
        assert fetch._split_urls(keep) == [keep]


def test_links_that_are_not_downloads_are_refused_unopened(tmp_path):
    with FakeDitto(make_zip(1000), email_link=True, **TF3) as site:
        for bad in (f"{site.url}/unsubscribe_email/{site.unsubscribe}/", _gmail(f"{site.url}/logout/"),
                    "посилання немає"):
            with pytest.raises(fetch.NotFound, match="DITTO_FILE_URL"):
                fetch.fetch_ditto(site.page_url, str(tmp_path), "ivan", "secret", url=bad, log=quiet, **FAST)
        assert not site.unsubscribed and site.logins == 0 and site.file_requests == []


def test_emailed_link_copied_in_gmail_downloads(tmp_path):
    payload = make_zip(1_000_000)
    logs = []
    with FakeDitto(payload, email_link=True, **TF3) as site:
        path = fetch.fetch_ditto(site.page_url, str(tmp_path), "ivan", "secret", url=_gmail(site.make_link()),
                                 log=logs.append, **FAST)
    assert Path(path).read_bytes() == payload
    assert site.file_requests == ["bytes=0-"]
    assert any("обгортку Gmail знято" in m for m in logs)


def test_command_line_checks_a_pasted_link_without_opening_it():
    tok = "Ab3dEf6hIj9kLm2nOp5qRs8t"
    good = _gmail(f"https://ditto.ing.unimore.it/toothfairy3/download/{tok}/")

    def run(url):
        return subprocess.run([sys.executable, "-I", str(FETCH_PY), "link-check", "--url", url],
                              env={k: v for k, v in os.environ.items() if not k.startswith("DITTO_")},
                              capture_output=True, text=True, timeout=30, stdin=subprocess.DEVNULL)

    ok = run(good)
    assert ok.returncode == 0, ok.stdout + ok.stderr
    assert "ditto.ing.unimore.it/toothfairy3/download/" in ok.stdout and "Gmail" in ok.stdout
    assert tok not in ok.stdout                                        # the token stays masked
    bad = run(f"https://ditto.ing.unimore.it/unsubscribe_email/{tok}/")
    assert bad.returncode == 3 and "відписка" in bad.stdout and tok not in bad.stdout
    assert run("Download").returncode == 3


def test_command_line_requests_the_emailed_link(tmp_path):
    with FakeDitto(make_zip(1000), email_link=True, **TF3) as site:
        env = dict(os.environ, DITTO_USER="ivan", DITTO_PASSWORD="secret")
        res = subprocess.run([sys.executable, "-I", str(FETCH_PY), "ditto-prepare", "--page", site.page_url,
                              "--debug-dir", str(tmp_path / "dbg")], env=env, capture_output=True,
                             text=True, timeout=60, stdin=subprocess.DEVNULL)
        assert res.returncode == 6, res.stdout + res.stderr
        assert "ПОМИЛКА" not in res.stdout and "листом" in res.stdout
        assert (tmp_path / "dbg" / "links.txt").exists() and len(site.emails) == 1


def test_restart_continues_with_the_remembered_link(tmp_path):
    payload = make_zip(4_000_000)
    with FakeDitto(payload, email_link=True, die_after=len(payload) // 2, **TF3) as site:
        with pytest.raises(fetch.FetchError, match="продовжиться"):
            fetch.fetch_ditto(site.page_url, str(tmp_path), "ivan", "secret", url=site.make_link(),
                              log=quiet, max_fails=2, **FAST)
        site.die_after = None
        before = site.served
        logs = []
        path = fetch.fetch_ditto(site.page_url, str(tmp_path), "ivan", "secret", log=logs.append, **FAST)
    assert Path(path).read_bytes() == payload
    assert site.served - before < 0.75 * len(payload) and site.generate_requests == 0
    assert any("незавершене скачування" in m for m in logs)


def test_remembered_link_expired_asks_for_a_new_email(tmp_path):
    payload = make_zip(4_000_000)
    with FakeDitto(payload, email_link=True, die_after=len(payload) // 2, **TF3) as site:
        with pytest.raises(fetch.FetchError, match="продовжиться"):
            fetch.fetch_ditto(site.page_url, str(tmp_path), "ivan", "secret", url=site.make_link(),
                              log=quiet, max_fails=2, **FAST)
        site.die_after = None
        site.expire_links()
        with pytest.raises(fetch.LinkSent):
            fetch.fetch_ditto(site.page_url, str(tmp_path), "ivan", "secret", log=quiet, **FAST)
        assert site.generate_requests == 1
        assert fetch._pending_link(str(tmp_path), "toothfairy3") is None
        before = site.served
        path = fetch.fetch_ditto(site.page_url, str(tmp_path), "ivan", "secret", url=site.emails[-1],
                                 log=quiet, **FAST)
    assert Path(path).read_bytes() == payload
    assert site.served - before < 0.75 * len(payload)
