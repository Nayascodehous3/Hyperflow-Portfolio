import argparse
import contextlib
import json
import sys
from pathlib import Path

from .service import summarize
from .worker import execute


def main():
    parser = argparse.ArgumentParser(description="Analyze scripts, evaluate models and call the team AI.")
    parser.add_argument("action", choices=["analyze", "baseline", "recommend", "evaluate", "history", "demo"])
    parser.add_argument("file", nargs="?")
    parser.add_argument("--request", help="JSON file or - for stdin.")
    parser.add_argument("--root", default=".")
    parser.add_argument("--db")
    parser.add_argument("--parent", dest="parent_run_id")
    parser.add_argument("--proposal", dest="proposal_id")
    parser.add_argument("--model", dest="model_id")
    parser.add_argument("--metric")
    parser.add_argument("--approve", action="store_true", default=None, dest="approved")
    parser.add_argument("--trust-contract", action="store_true", default=None)
    parser.add_argument("--full", action="store_true", help="Return complete experiment records.")
    args = vars(parser.parse_args())
    full = args.pop("full")
    root, db, request = args.pop("root"), args.pop("db"), args.pop("request")
    try:
        body = {}
        if request:
            body = json.load(sys.stdin) if request == "-" else json.loads(Path(request).read_text(encoding="utf-8-sig"))
        body.update({k:v for k,v in args.items() if v is not None})
        with contextlib.redirect_stdout(sys.stderr):
            if body["action"] == "demo":
                if body.get("approved") is not True:
                    raise ValueError("Demo trains models and calls the team AI. Use --approve.")
                base = execute({**body, "action":"baseline"}, root, db)["new_run"]
                rec = execute({"action":"recommend","approved":True,"parent_run_id":base["run_id"]}, root, db)
                result = execute({**body,"action":"evaluate","parent_run_id":base["run_id"],
                                   "proposal_id":rec["proposal_id"]}, root, db)
            else:
                result = execute(body, root, db)
        if not full and "new_run" in result:
            result = summarize(result)
        print(json.dumps(result, indent=2, allow_nan=False))
    except Exception as exc:
        print(json.dumps({"error": str(exc) or type(exc).__name__}), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
