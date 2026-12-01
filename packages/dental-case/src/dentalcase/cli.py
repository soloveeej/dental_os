"""The command line of dental-case: `dentalcase serve` (the viewer's local server, phase 3) and `dentalcase
verify-logs` (the review journal and the access log of a case, with their heads to keep elsewhere)."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import access_log, review


def _serve(a) -> int:
    from . import serve

    actors = [serve.parse_actor(x) for x in a.actor]
    server = serve.CaseServer(a.case_dir, a.viewer, actors, a.port)
    print(f"dentalcase serve: 127.0.0.1:{server.port} (research use only)", flush=True)     # never the folder
    for actor, url in server.urls():
        print(f"  {actor.role}:{actor.id}  {url}", flush=True)
    print("  open the link of your role in a browser on this computer; Ctrl-C stops the server", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.shutdown()
    return 0


def _verify_logs(a) -> int:
    case_dir = Path(a.case_dir)
    stored = case_dir / "case.json"
    head = None
    if stored.is_file():
        head = (json.loads(stored.read_text(encoding="utf-8")).get("review") or {}).get("journal_head")
    journal = review.problems(case_dir, heads=[head] if head else [])
    access = access_log.AccessLog(case_dir).problems()
    entries = review._read_lines(case_dir) if not journal else []
    print(json.dumps({"journal": {"problems": journal, "head": review.head_of(entries)},
                      "access": {"problems": access}}, indent=1, ensure_ascii=False))
    return 1 if journal or access else 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="dentalcase", description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("serve", help="the viewer of a case on 127.0.0.1 (research use only)")
    s.add_argument("case_dir")
    s.add_argument("--viewer", required=True, help="the viewer's page (apps/patient-viewer/web)")
    s.add_argument("--actor", action="append", required=True,
                   help="role:id of a person who will use it (clinician:dr-a); one token each, printed once")
    s.add_argument("--port", type=int, default=0, help="the port (default: a free one)")
    s.set_defaults(func=_serve)
    s = sub.add_parser("verify-logs", help="the review journal and the access log of a case: intact or not")
    s.add_argument("case_dir")
    s.set_defaults(func=_verify_logs)
    a = p.parse_args(argv)
    return a.func(a)


if __name__ == "__main__":
    sys.exit(main())
