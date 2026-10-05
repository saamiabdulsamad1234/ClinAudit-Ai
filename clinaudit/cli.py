"""Command line: `clinaudit audit|serve|generate|eval`."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .config import Settings

_MARK = {"SUPPORTED": "ok ", "CONTRADICTED": "XX ", "UNSUPPORTED": "?? "}


def _audit(args: argparse.Namespace) -> int:
    from .pipeline import Auditor, make_verifier

    settings = Settings()
    backend = args.backend or settings.backend
    auditor = Auditor(settings, make_verifier(backend, settings))
    result = auditor.audit(Path(args.source).read_text(), note=Path(args.note).read_text())
    if args.json:
        print(result.model_dump_json(indent=2))
    else:
        for c in result.claims:
            print(f"{_MARK[c.label.value]}{c.label.value:<12} {c.text}")
            for r in c.reasons:
                print(f"      - {r.message}")
                for s in r.source[:1]:
                    print(f"        source: \"{s.text}\"")
        s = result.summary
        print(f"\n{s.claims} claims: {s.contradicted} contradicted, {s.unsupported} unsupported, "
              f"{s.supported} supported ({result.backend}, {result.latency_ms} ms)")
    flagged = result.summary.contradicted + result.summary.unsupported
    return 1 if (args.fail_on_flag and flagged) else 0


def _serve(args: argparse.Namespace) -> int:
    import uvicorn

    uvicorn.run("clinaudit.api:create_app", factory=True, host=args.host, port=args.port, workers=args.workers)
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="clinaudit", description="Audit AI-generated clinical notes against the source record.")
    sub = ap.add_subparsers(dest="cmd", required=True)

    a = sub.add_parser("audit", help="audit a note file against a source file")
    a.add_argument("--source", required=True)
    a.add_argument("--note", required=True)
    a.add_argument("--backend", choices=["rules", "nli", "llm"])
    a.add_argument("--json", action="store_true")
    a.add_argument("--fail-on-flag", action="store_true", help="exit 1 if anything is flagged")

    s = sub.add_parser("serve", help="run the HTTP API")
    s.add_argument("--host", default="127.0.0.1")
    s.add_argument("--port", type=int, default=8000)
    s.add_argument("--workers", type=int, default=1)

    sub.add_parser("generate", help="regenerate the synthetic benchmark")
    sub.add_parser("eval", help="score backends on the benchmark")

    sub.add_parser("aci", help="false-alarm check on ACI-Bench clinician notes")

    args, extra = ap.parse_known_args(argv)
    if extra and args.cmd in ("audit", "serve"):
        ap.error(f"unrecognized arguments: {' '.join(extra)}")
    if args.cmd == "aci":
        from .eval.aci_bench import main as aci_main

        aci_main(extra)
        return 0
    if args.cmd == "audit":
        return _audit(args)
    if args.cmd == "serve":
        return _serve(args)
    if args.cmd == "generate":
        from .eval.generate import main as gen_main

        gen_main(extra)
        return 0
    from .eval.evaluate import main as eval_main

    eval_main(extra)
    return 0


if __name__ == "__main__":
    sys.exit(main())
