"""Local history. Run and proposal IDs are immutable and shared by CLI and HTTP callers."""
import hashlib
import json
import os
import sqlite3
from contextlib import closing
from pathlib import Path

from .datasets import dataset_scope, script_dataset


class History:
    def __init__(self, path=None):
        self.path = Path(path or os.environ.get("HYPERFLOW_TUNING_DB") or
                         Path.home() / ".hyperflow" / "tuning.sqlite3")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self.connect()) as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS datasets(id TEXT PRIMARY KEY, contents BLOB NOT NULL);
                CREATE TABLE IF NOT EXISTS runs(
                    id TEXT PRIMARY KEY, scope TEXT NOT NULL, record TEXT NOT NULL,
                    proposal TEXT UNIQUE);
                CREATE INDEX IF NOT EXISTS group_runs ON runs(scope);
                CREATE TABLE IF NOT EXISTS proposals(
                    id TEXT PRIMARY KEY, parent TEXT NOT NULL REFERENCES runs(id), record TEXT NOT NULL);
            """)

    def connect(self):
        db = sqlite3.connect(self.path, timeout=30)
        db.execute("PRAGMA foreign_keys=ON")
        return db

    def records(self, scope=None):
        with closing(self.connect()) as db:
            return [json.loads(r[0]) for r in db.execute(
                "SELECT record FROM runs WHERE (? IS NULL OR scope=?) ORDER BY rowid", (scope,scope))]

    @staticmethod
    def legacy_group(scope, entry):
        dataset = entry.get("recipe", {}).get("dataset", {})
        if "csv" in dataset:
            return ("legacy", scope, json.dumps(dataset, sort_keys=True))
        if entry.get("mode") == "contract":
            return ("legacy", scope, "contract")
        return None

    @staticmethod
    def group(run):
        scope = run.get("scope")
        if not scope or not run.get("validation_metrics") or not run.get("directions"):
            return ("unverified", run["run_id"])
        entry = run.get("validation_entry") or {}
        if run.get("legacy_lineage"):
            return History.legacy_group(scope, entry) or ("unverified", run["run_id"])
        if run.get("dataset"):
            return (scope,)
        if run.get("dataset_id") and run.get("source_digest"):
            dataset = entry.get("recipe", {}).get("dataset", {})
            if dataset.get("loader"):
                recorded = script_dataset(entry, run["dataset_id"])
                return (dataset_scope(scope, recorded, None),)
            return History.legacy_group(scope, entry) or ("unverified", run["run_id"])
        return ("unverified", run["run_id"])

    def comparable(self, run):
        group = self.group(run)
        # Legacy built-in records can share a group with newer runs whose stored
        # scope differs. Read in insertion order so ties remain deterministic.
        return [record for record in self.records() if self.group(record) == group]

    def dataset_bytes(self, identifier):
        with closing(self.connect()) as db:
            row = db.execute("SELECT contents FROM datasets WHERE id=?", (identifier,)).fetchone()
        if row is None:
            raise ValueError("The saved CSV is unavailable.")
        if hashlib.sha256(row[0]).hexdigest() != identifier:
            raise ValueError("The saved CSV does not match its content fingerprint.")
        return row[0]

    def delete(self, run_id=None):
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            if run_id is None:
                db.execute("DELETE FROM proposals")
                db.execute("DELETE FROM runs")
                self.prune_datasets(db)
                return
            records = [json.loads(row[0]) for row in db.execute("SELECT record FROM runs")]
            if not any(r["run_id"] == run_id for r in records):
                raise KeyError("Unknown run ID.")
            affected_proposals = {
                pid for pid, parent, raw in db.execute("SELECT id,parent,record FROM proposals")
                if parent == run_id or run_id in (json.loads(raw).get("source_run_ids") or [])
            }
            dependents = [
                r["run_id"][:8] for r in records
                if r["run_id"] != run_id and (
                    r.get("parent_run_id") == run_id
                    or r.get("proposal_id") in affected_proposals
                    or run_id in ((r.get("ai_response") or {}).get("source_run_ids") or [])
                )
            ]
            if dependents:
                raise ValueError("Delete dependent runs first: " + ", ".join(dependents))
            own_proposal = next(r.get("proposal_id") for r in records if r["run_id"] == run_id)
            if own_proposal:
                affected_proposals.add(own_proposal)
            db.executemany("DELETE FROM proposals WHERE id=?", ((pid,) for pid in affected_proposals))
            db.execute("DELETE FROM runs WHERE id=?", (run_id,))
            self.prune_datasets(db)

    @staticmethod
    def prune_datasets(db):
        protected = ""
        if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='benchmark_suites'").fetchone():
            protected = " AND NOT EXISTS (SELECT 1 FROM benchmark_suites WHERE dataset_id=datasets.id)"
        db.execute("""DELETE FROM datasets WHERE NOT EXISTS (
            SELECT 1 FROM runs WHERE
                json_extract(record,'$.dataset.source')='upload' AND
                json_extract(record,'$.dataset.id')=datasets.id)""" + protected)

    def run(self, run_id):
        with closing(self.connect()) as db:
            row = db.execute("SELECT record FROM runs WHERE id=?", (run_id,)).fetchone()
        if not row:
            raise ValueError("Unknown run ID.")
        return json.loads(row[0])

    def proposal(self, proposal_id):
        with closing(self.connect()) as db:
            row = db.execute("SELECT record FROM proposals WHERE id=?", (proposal_id,)).fetchone()
        if not row:
            raise ValueError("Unknown proposal ID.")
        return json.loads(row[0])

    def save_proposal(self, rec):
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            if any(not db.execute("SELECT 1 FROM runs WHERE id=?", (rid,)).fetchone() for rid in rec["source_run_ids"]):
                raise ValueError("History changed during recommendation. Request a new proposal.")
            db.execute("INSERT INTO proposals VALUES(?,?,?)",
                       (rec["proposal_id"], rec["parent_run_id"], json.dumps(rec, allow_nan=False)))

    def save(self, rec, blob=None):
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            if rec["parent_run_id"] and not db.execute("SELECT 1 FROM runs WHERE id=?", (rec["parent_run_id"],)).fetchone():
                raise ValueError("The parent experiment was deleted during execution.")
            if rec["proposal_id"] and not db.execute("SELECT 1 FROM proposals WHERE id=?", (rec["proposal_id"],)).fetchone():
                raise ValueError("The proposal was invalidated during execution.")
            if blob is not None:
                db.execute("INSERT OR IGNORE INTO datasets VALUES(?,?)", (rec["dataset_id"], blob))
            db.execute("INSERT INTO runs VALUES(?,?,?,?) ON CONFLICT(proposal) DO NOTHING",
                       (rec["run_id"], rec["scope"], json.dumps(rec, allow_nan=False), rec["proposal_id"]))
            if rec["proposal_id"]:
                saved = json.loads(db.execute("SELECT record FROM runs WHERE proposal=?",
                                              (rec["proposal_id"],)).fetchone()[0])
                for field in ("hyperparameters", "scope", "primary_metric", "benchmarks"):
                    if field == "benchmarks":
                        old = {k:v["threshold"] for k,v in saved[field].items()}
                        new = {k:v["threshold"] for k,v in rec[field].items()}
                    else:
                        old, new = saved[field], rec[field]
                    if old != new:
                        raise ValueError("This proposal already has a different completed execution.")
                return saved
        return rec
