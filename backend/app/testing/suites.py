"""Persistent validation benchmark suites and reports, sharing the model history database."""
import base64
import json
import sqlite3
import uuid
from contextlib import closing

from fastapi import HTTPException

from ..model.datasets import digest
from ..model.history import History


class BenchmarkStore:
    def __init__(self, history=None):
        self.history = history or History()
        with closing(self.history.connect()) as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS benchmark_suites(
                    id TEXT PRIMARY KEY, scope TEXT UNIQUE, revision INTEGER NOT NULL,
                    dataset_id TEXT REFERENCES datasets(id), config TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS benchmark_reports(
                    run_id TEXT REFERENCES runs(id) ON DELETE CASCADE, suite_id TEXT NOT NULL,
                    revision INTEGER NOT NULL, report TEXT NOT NULL,
                    PRIMARY KEY(run_id,suite_id,revision));
            """)

    @staticmethod
    def unpack(row):
        return {**json.loads(row[4]), "id": row[0], "scope": row[1],
                "revision": row[2], "dataset_id": row[3]}

    def list(self):
        with closing(self.history.connect()) as db:
            return [self.unpack(row) for row in db.execute("SELECT * FROM benchmark_suites ORDER BY rowid DESC")]

    def get(self, suite_id):
        with closing(self.history.connect()) as db:
            row = db.execute("SELECT * FROM benchmark_suites WHERE id=?", (suite_id,)).fetchone()
        if not row:
            raise HTTPException(404, "Benchmark suite was not found.")
        return self.unpack(row)

    def save(self, config, dataset_id, blob, suite_id=None, revision=None):
        with closing(self.history.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            if suite_id:
                name = config.pop("name")
                thresholds = config.pop("benchmarks")
                row = db.execute("SELECT * FROM benchmark_suites WHERE id=?", (suite_id,)).fetchone()
                if not row or row[2] != revision:
                    raise HTTPException(409, "The suite changed. Reload it before saving.")
                old = json.loads(row[4])
                new_revision = revision + int(thresholds != old["benchmarks"])
                updated = {**old, "name": name, "benchmarks": thresholds}
                db.execute("UPDATE benchmark_suites SET revision=?,config=? WHERE id=?",
                           (new_revision, json.dumps(updated), suite_id))
            else:
                for row in db.execute("SELECT * FROM benchmark_suites"):
                    existing = self.unpack(row)
                    if (existing["source_digest"], existing["model_id"], existing["dataset_id"]) == (
                            config["source_digest"], config["model_id"], dataset_id):
                        raise HTTPException(409, "This script, model and dataset already have a saved suite.")
                suite_id = uuid.uuid4().hex
                if blob is not None:
                    db.execute("INSERT OR IGNORE INTO datasets VALUES(?,?)", (dataset_id, blob))
                db.execute("INSERT INTO benchmark_suites VALUES(?,NULL,1,?,?)",
                           (suite_id, dataset_id, json.dumps(config)))
        return self.get(suite_id)

    def restore(self, suite):
        upload = None
        if suite["dataset_id"]:
            data = self.history.dataset_bytes(suite["dataset_id"])
            upload = {"filename": suite["dataset"]["name"], "base64": base64.b64encode(data).decode()}
        return {**suite, "upload": upload}

    def delete(self, suite_id):
        with closing(self.history.connect()) as db, db:
            if not db.execute("DELETE FROM benchmark_suites WHERE id=?", (suite_id,)).rowcount:
                raise HTTPException(404, "Benchmark suite was not found.")
            self.history.prune_datasets(db)

    def match(self, source, model_id, dataset_id):
        return next((suite for suite in self.list() if (
            suite["source_digest"], suite["model_id"], suite["dataset_id"]) ==
            (digest(source), model_id, dataset_id)), None)

    @staticmethod
    def matches_run(suite, run):
        dataset = run.get("dataset") or {}
        upload_id = dataset.get("id") if dataset.get("source") == "upload" else None
        entry = run.get("validation_entry") or {}
        return (suite["directions"] == run.get("directions")
                and (suite["source_digest"], suite["model_id"], suite["dataset_id"]) ==
                (run.get("source_digest"), entry.get("id"), upload_id))

    def resolve(self, run, requested=None):
        group = self.history.group(run)
        if group[0] == "unverified":
            return None
        key = json.dumps(group)
        with closing(self.history.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT * FROM benchmark_suites WHERE scope=?", (key,)).fetchone()
            # A pending suite applies automatically to an exact first submission, even
            # when the run is started directly from Tuning.
            if row is None:
                if requested:
                    candidates = db.execute("SELECT * FROM benchmark_suites WHERE id=?", (requested,))
                else:
                    candidates = db.execute("SELECT * FROM benchmark_suites WHERE scope IS NULL")
                for candidate in candidates:
                    suite = self.unpack(candidate)
                    if candidate[1] is None and self.matches_run(suite, run):
                        db.execute("UPDATE benchmark_suites SET scope=? WHERE id=?", (key, candidate[0]))
                        row = (*candidate[:1], key, *candidate[2:])
                        break
            return self.unpack(row) if row else None

    def reports(self, runs, include_details=False):
        with closing(self.history.connect()) as db:
            db.execute("BEGIN")
            suites = [self.unpack(row) for row in db.execute("SELECT * FROM benchmark_suites")]
            active = {suite["scope"]: suite for suite in suites if suite["scope"] is not None}
            pending = [suite for suite in suites if suite["scope"] is None]
            if len(runs) == 1:
                reports = db.execute("SELECT run_id,suite_id,revision,report FROM benchmark_reports WHERE run_id=? ORDER BY rowid",
                                     (runs[0]["run_id"],))
            else:
                reports = db.execute("SELECT run_id,suite_id,revision,report FROM benchmark_reports ORDER BY rowid")
            saved = {}
            for rid, sid, revision, raw in reports:
                report = json.loads(raw)
                latest, versions = saved.setdefault(rid, ({}, {}))
                latest.update(report=report)
                versions[sid, revision] = report
        statuses = {}
        for run in runs:
            rid = run["run_id"]
            group = self.history.group(run)
            suite = active.get(json.dumps(group))
            if suite is None and group[0] != "unverified":
                suite = next((candidate for candidate in pending if self.matches_run(candidate, run)), None)
            latest, versions = saved.get(rid, ({}, {}))
            current = versions.get((suite["id"], suite["revision"])) if suite else None
            historical = latest.get("report")
            report = current or historical
            status = current["status"] if current else "Outdated" if historical else "Not Tested"
            item = {"status": status}
            if suite:
                item["suite"] = {key: suite[key] for key in ("id", "name", "revision")}
            if report:
                item.update({key: value for key, value in report.items() if include_details or key not in ("cases", "error")})
                item["status"] = status
            statuses[rid] = item
        return statuses

    def record(self, run, suite, report):
        snapshot = {**report, "evaluated_suite": {key: suite[key] for key in ("id", "name", "revision")}}
        try:
            with closing(self.history.connect()) as db, db:
                db.execute("""INSERT INTO benchmark_reports VALUES(?,?,?,?)
                    ON CONFLICT(run_id,suite_id,revision) DO UPDATE SET report=excluded.report""",
                           (run["run_id"], suite["id"], suite["revision"], json.dumps(snapshot)))
        except sqlite3.IntegrityError as exc:
            raise HTTPException(409, "The run was deleted during benchmark testing.") from exc
        return self.reports([run], include_details=True)[run["run_id"]]
