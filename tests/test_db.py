"""Unit tests for SQLite schema initialization and deduplicated upsert."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from job_agent.db import Database
from job_agent.sources.base import CHANNEL_PRIORITY, compute_dedup_hash


def test_init_schema_creates_all_tables(tmp_path: Path) -> None:
    db_path = tmp_path / "test.db"
    db = Database(db_path)
    db.init_schema()

    with db.connect() as conn:
        tables = {
            row["name"]
            for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")
        }
        journal_mode = conn.execute("PRAGMA journal_mode").fetchone()[0]

    assert {
        "master_versions",
        "jobs",
        "matches",
        "packages",
        "decisions",
        "applications",
        "runs",
    }.issubset(tables)
    assert str(journal_mode).lower() == "wal"


def test_legacy_status_migration_backs_up_database_once(tmp_path: Path) -> None:
    path = tmp_path / "legacy.db"
    with sqlite3.connect(path) as conn:
        conn.execute("""CREATE TABLE jobs (
            id INTEGER PRIMARY KEY, source TEXT NOT NULL DEFAULT '',
            company TEXT NOT NULL, title TEXT NOT NULL DEFAULT '',
            job_type TEXT NOT NULL DEFAULT '未知',
            status TEXT NOT NULL DEFAULT 'active', url TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL DEFAULT ''
        )""")
        conn.execute("INSERT INTO jobs(company) VALUES ('脱敏示例公司')")
        conn.commit()
    db = Database(path)
    db.init_schema()
    backups = list((tmp_path / "backups").glob("job_agent.before-status-v1.*.db"))
    assert len(backups) == 1
    with sqlite3.connect(backups[0]) as backup:
        assert backup.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert backup.execute("SELECT company FROM jobs").fetchone()[0] == "脱敏示例公司"
        assert "status_reason" not in {row[1] for row in backup.execute("PRAGMA table_info(jobs)")}
    with db.connect() as conn:
        assert {"status_reason", "status_checked_at", "status_changed_at"}.issubset(
            {row[1] for row in conn.execute("PRAGMA table_info(jobs)")}
        )
    db.init_schema()
    assert len(list((tmp_path / "backups").glob("job_agent.before-status-v1.*.db"))) == 1


def test_upsert_merges_cities_and_prefers_higher_channel(tmp_path: Path) -> None:
    db = Database(tmp_path / "test.db")
    db.init_schema()

    dedup = compute_dedup_hash(company="示例集团", title="财务管培生", job_type="校招")
    first = {
        "source": "campus_site:givemeoc",
        "source_job_id": "g-1",
        "company": "示例集团",
        "title": "财务管培生",
        "cities": ["上海"],
        "job_type": "校招",
        "jd_text": "财务轮岗",
        "url": "https://www.givemeoc.com/job/1",
        "apply_channel": "third_party",
        "apply_target": "https://www.givemeoc.com/job/1",
        "deadline": "",
        "industry": "消费品",
        "status": "active",
        "dedup_hash": dedup,
        "priority_rank": CHANNEL_PRIORITY["third_party"],
    }
    res1 = db.upsert_jobs([first])
    assert res1 == {"inserted": 1, "updated": 0, "skipped": 0}

    second = {
        **first,
        "source": "campus_site:company_careers",
        "cities": ["北京", "上海"],
        "url": "https://careers.example.com/finance",
        "apply_channel": "company_portal",
        "apply_target": "https://careers.example.com/finance",
        "priority_rank": CHANNEL_PRIORITY["company_portal"],
    }
    res2 = db.upsert_jobs([second])
    assert res2 == {"inserted": 0, "updated": 1, "skipped": 0}
    assert db.count_jobs() == 1

    with db.connect() as conn:
        row = conn.execute("SELECT * FROM jobs WHERE dedup_hash = ?", (dedup,)).fetchone()
    assert row["apply_channel"] == "company_portal"
    assert json.loads(row["cities_json"]) == ["上海", "北京"]

    # Idempotent re-import skips unchanged record
    res3 = db.upsert_jobs([second])
    assert res3 == {"inserted": 0, "updated": 0, "skipped": 1}


def test_archive_expired_jobs_marks_past_deadlines_only(tmp_path: Path) -> None:
    from datetime import date

    db = Database(tmp_path / "exp.db")
    db.init_schema()
    db.upsert_jobs(
        [
            {
                "source": "wecruit",
                "source_job_id": "1",
                "company": "公司甲",
                "title": "已截止财务岗",
                "cities": ["北京"],
                "job_type": "校招",
                "jd_text": "财务岗",
                "url": "https://wecruit.hotjob.cn/SU1/pb/school.html?postId=1",
                "apply_channel": "company_portal",
                "apply_target": "https://wecruit.hotjob.cn/SU1/pb/school.html?postId=1",
                "deadline": "2026-10-01",
                "industry": "",
                "status": "active",
                "dedup_hash": compute_dedup_hash(company="公司甲", title="已截止财务岗", job_type="校招"),
                "priority_rank": 30,
            },
            {
                "source": "wecruit",
                "source_job_id": "2",
                "company": "公司乙",
                "title": "未截止财务岗",
                "cities": ["济南"],
                "job_type": "校招",
                "jd_text": "财务岗",
                "url": "https://wecruit.hotjob.cn/SU2/pb/school.html?postId=2",
                "apply_channel": "company_portal",
                "apply_target": "https://wecruit.hotjob.cn/SU2/pb/school.html?postId=2",
                "deadline": "2027-03-15",
                "industry": "",
                "status": "active",
                "dedup_hash": compute_dedup_hash(company="公司乙", title="未截止财务岗", job_type="校招"),
                "priority_rank": 30,
            },
            {
                "source": "deepoffer",
                "source_job_id": "3",
                "company": "公司丙",
                "title": "长期有效岗",
                "cities": ["北京"],
                "job_type": "校招",
                "jd_text": "财务岗",
                "url": "https://example.com/3",
                "apply_channel": "company_portal",
                "apply_target": "https://example.com/3",
                "deadline": "招满为止",
                "industry": "",
                "status": "active",
                "dedup_hash": compute_dedup_hash(company="公司丙", title="长期有效岗", job_type="校招"),
                "priority_rank": 30,
            },
        ]
    )
    res = db.archive_expired_jobs(today=date(2026, 11, 27))
    assert res == {"checked": 3, "archived": 1}
    with db.connect() as conn:
        statuses = {
            r["company"]: r["status"]
            for r in conn.execute("SELECT company, status FROM jobs").fetchall()
        }
    assert statuses == {"公司甲": "expired", "公司乙": "active", "公司丙": "active"}
