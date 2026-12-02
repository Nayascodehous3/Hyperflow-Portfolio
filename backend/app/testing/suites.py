"""Persistent validation benchmark suites and reports, sharing the model history database."""
import base64
import json
import sqlite3
import uuid
from contextlib import closing

from fastapi import HTTPException

from ..model.datasets import benchmark_identity, script_dataset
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
                    if self.same_model_dataset(existing, config) or (
                        not config.get("benchmark_identity") and self.same_draft(existing, config)
                    ):
                        raise HTTPException(409, "This model and dataset already have a saved suite.")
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

    @staticmethod
    def same_draft(suite, config):
        return all(suite.get(key) == config.get(key) for key in ("source_digest", "model_id"))

    @classmethod
    def same_model_dataset(cls, suite, config):
        identity = config.get("benchmark_identity")
        if not identity:
            return False
        if suite.get("benchmark_identity"):
            return suite["benchmark_identity"] == identity

        # Old suites did not store an independent model/dataset identity.
        dataset = suite.get("dataset") or {}
        if dataset.get("source") == "sklearn":
            return (identity[0] == suite.get("model_name")
                    and identity[2:4] == ["sklearn", dataset.get("id")])
        if dataset.get("source") == "upload":
            return (cls.same_draft(suite, config) and identity[2:4] == ["upload", suite.get("dataset_id")])
        if dataset.get("source") == "custom contract":
            return cls.same_draft(suite, config) and identity[2] == "identified contract dataset"
        return False

    @classmethod
    def compatible(cls, suite, config, scores=None, prior_report=False):
        identified = cls.same_model_dataset(suite, config)
        if not identified and not (prior_report and not suite.get("benchmark_identity")):
            return False
        return all(
            suite["directions"].get(metric) in {"min", "max"}
            and config.get("directions", {}).get(metric) == suite["directions"].get(metric)
            and (scores is None or metric in scores)
            for metric in suite["benchmarks"]
        )

    def match(self, config):
        return next((suite for suite in self.list() if self.compatible(suite, config)), None)

    @classmethod
    def matches_run(cls, suite, run, prior_report=False):
        entry = run.get("validation_entry") or {}
        dataset = run.get("dataset") or script_dataset(entry, None)
        identity = run.get("benchmark_identity") or benchmark_identity(entry, dataset, run.get("source_digest"))
        return cls.compatible(suite, {**run, "benchmark_identity": identity, "model_id": entry.get("id")},
                              run.get("validation_metrics") or {}, prior_report=prior_report)

    def resolve(self, run, requested=None):
        with closing(self.history.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            suites = [self.unpack(row) for row in db.execute("SELECT * FROM benchmark_suites ORDER BY rowid DESC")]
            prior = [row[0] for row in db.execute(
                "SELECT suite_id FROM benchmark_reports WHERE run_id=? ORDER BY rowid DESC", (run["run_id"],)
            )]
            selected = requested or (prior[0] if prior else None)
            suites.sort(key=lambda suite: suite["id"] != selected)
            for suite in suites:
                if self.matches_run(suite, run, prior_report=suite["id"] in prior):
                    if not suite.get("benchmark_identity") and run.get("benchmark_identity"):
                        suite["benchmark_identity"] = run["benchmark_identity"]
                        config = {k: v for k, v in suite.items() if k not in ("id", "scope", "revision", "dataset_id")}
                        db.execute("UPDATE benchmark_suites SET config=? WHERE id=?",
                                   (json.dumps(config), suite["id"]))
                    return suite
        return None

    def reports(self, runs, include_details=False):
        with closing(self.history.connect()) as db:
            db.execute("BEGIN")
            suites = [self.unpack(row) for row in db.execute("SELECT * FROM benchmark_suites ORDER BY rowid DESC")]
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
            latest, versions = saved.get(rid, ({}, {}))
            historical = latest.get("report")
            preferred = (historical or {}).get("evaluated_suite", {}).get("id")
            candidates = sorted(suites, key=lambda suite: suite["id"] != preferred)
            reported = {suite_id for suite_id, _ in versions}
            suite = next((candidate for candidate in candidates
                          if self.matches_run(candidate, run, prior_report=candidate["id"] in reported)), None)
            current = versions.get((suite["id"], suite["revision"])) if suite else None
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
