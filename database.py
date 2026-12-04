import sqlite3
from datetime import datetime
from pathlib import Path
from typing import List, Optional

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "exam_specs.db"

DEFAULT_SPECS = [
    # RRB (Latest 2025/2026 standards)
    ("RRB NTPC", "Signature", 280, 120, 30, 49, "JPEG"),
    ("RRB NTPC", "SC/ST Certificate", 1240, 1754, 100, 400, "PDF"),
    ("RRB Group D", "Signature", 280, 120, 30, 49, "JPEG"),
    ("RRB Group D", "SC/ST Certificate", 1240, 1754, 100, 400, "PDF"),
    ("RRB ALP", "Signature", 280, 120, 30, 49, "JPEG"),
    ("RRB ALP", "SC/ST Certificate", 1240, 1754, 100, 400, "PDF"),
    ("RRB Technician", "Signature", 280, 120, 30, 49, "JPEG"),
    ("RRB Technician", "SC/ST Certificate", 1240, 1754, 100, 400, "PDF"),
    ("RRB JE", "Signature", 280, 120, 30, 49, "JPEG"),
    ("RRB JE", "SC/ST Certificate", 1240, 1754, 100, 400, "PDF"),
    # SSC
    ("SSC CGL", "Photo", 350, 450, 20, 50, "JPEG"),
    ("SSC CGL", "Signature", 400, 200, 10, 20, "JPEG"),
    ("SSC CHSL", "Photo", 350, 450, 20, 50, "JPEG"),
    ("SSC CHSL", "Signature", 400, 200, 10, 20, "JPEG"),
    ("SSC MTS", "Photo", 350, 450, 20, 50, "JPEG"),
    ("SSC MTS", "Signature", 400, 200, 10, 20, "JPEG"),
    # UPSC & GATE & IBPS
    ("UPSC", "Photo", 350, 350, 20, 300, "JPEG"),
    ("UPSC", "Signature", 350, 350, 20, 300, "JPEG"),
    ("GATE", "Photo", 480, 640, 5, 200, "JPEG"),
    ("GATE", "Signature", 560, 160, 5, 150, "JPEG"),
    ("IBPS PO / Clerk", "Photo", 200, 230, 20, 50, "JPEG"),
    ("IBPS PO / Clerk", "Signature", 140, 60, 10, 20, "JPEG"),
    ("IBPS PO / Clerk", "Left Thumb", 240, 240, 20, 50, "JPEG"),
    ("IBPS PO / Clerk", "Handwritten Declaration", 800, 400, 50, 100, "JPEG"),
]


def get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db(seed_defaults: bool = True) -> None:
    with get_connection() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS exam_specs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                exam_name TEXT NOT NULL,
                doc_type TEXT NOT NULL,
                width INTEGER NOT NULL,
                height INTEGER NOT NULL,
                min_kb INTEGER NOT NULL,
                max_kb INTEGER NOT NULL,
                output_format TEXT NOT NULL DEFAULT 'JPEG',
                source TEXT NOT NULL DEFAULT 'preset',
                updated_at TEXT NOT NULL,
                UNIQUE(exam_name, doc_type)
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS process_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                action_type TEXT NOT NULL,
                exam_name TEXT,
                doc_type TEXT,
                output_format TEXT,
                final_kb INTEGER,
                created_at TEXT NOT NULL
            )
            """
        )
        if seed_defaults:
            count = conn.execute("SELECT COUNT(*) FROM exam_specs").fetchone()[0]
            if count == 0:
                now = datetime.utcnow().isoformat()
                for item in DEFAULT_SPECS:
                    conn.execute(
                        """
                        INSERT OR IGNORE INTO exam_specs
                        (exam_name, doc_type, width, height, min_kb, max_kb, output_format, source, updated_at)
                        VALUES (?, ?, ?, ?, ?, ?, ?, 'default', ?)
                        """,
                        (*item, now),
                    )
        conn.commit()


def upsert_spec(
    exam_name: str,
    doc_type: str,
    width: int,
    height: int,
    min_kb: int,
    max_kb: int,
    output_format: str = "JPEG",
    source: str = "custom",
) -> None:
    init_db(seed_defaults=False)
    now = datetime.utcnow().isoformat()
    clean_exam = exam_name.strip()
    clean_doc = doc_type.strip() or "Signature"
    fmt = (output_format or "JPEG").upper()
    if min_kb > max_kb:
        min_kb, max_kb = max_kb, min_kb

    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO exam_specs
            (exam_name, doc_type, width, height, min_kb, max_kb, output_format, source, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(exam_name, doc_type) DO UPDATE SET
                width=excluded.width,
                height=excluded.height,
                min_kb=excluded.min_kb,
                max_kb=excluded.max_kb,
                output_format=excluded.output_format,
                source=excluded.source,
                updated_at=excluded.updated_at
            """,
            (clean_exam, clean_doc, width, height, min_kb, max_kb, fmt, source, now),
        )
        conn.commit()


def get_spec(exam_name: str, doc_type: str) -> Optional[dict]:
    init_db(seed_defaults=False)
    with get_connection() as conn:
        row = conn.execute(
            """
            SELECT id, exam_name, doc_type, width, height, min_kb, max_kb, output_format, source, updated_at
            FROM exam_specs
            WHERE LOWER(exam_name) = LOWER(?) AND LOWER(doc_type) = LOWER(?)
            """,
            (exam_name.strip(), doc_type.strip()),
        ).fetchone()
    return dict(row) if row else None


def get_all_specs(exam_filter: Optional[str] = None) -> List[dict]:
    init_db(seed_defaults=False)
    with get_connection() as conn:
        if exam_filter:
            rows = conn.execute(
                """
                SELECT id, exam_name, doc_type, width, height, min_kb, max_kb, output_format, source, updated_at
                FROM exam_specs
                WHERE LOWER(exam_name) LIKE LOWER(?)
                ORDER BY exam_name, doc_type
                """,
                (f"%{exam_filter.strip()}%",),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT id, exam_name, doc_type, width, height, min_kb, max_kb, output_format, source, updated_at
                FROM exam_specs
                ORDER BY exam_name, doc_type
                """
            ).fetchall()
    return [dict(r) for r in rows]


def delete_spec(exam_name: str, doc_type: str) -> int:
    init_db(seed_defaults=False)
    with get_connection() as conn:
        cur = conn.execute(
            "DELETE FROM exam_specs WHERE LOWER(exam_name) = LOWER(?) AND LOWER(doc_type) = LOWER(?)",
            (exam_name.strip(), doc_type.strip()),
        )
        conn.commit()
        return cur.rowcount


def reset_to_defaults() -> None:
    now = datetime.utcnow().isoformat()
    with get_connection() as conn:
        conn.execute("DROP TABLE IF EXISTS exam_specs")
        conn.commit()
    init_db(seed_defaults=False)
    with get_connection() as conn:
        for item in DEFAULT_SPECS:
            conn.execute(
                """
                INSERT OR IGNORE INTO exam_specs
                (exam_name, doc_type, width, height, min_kb, max_kb, output_format, source, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, 'default', ?)
                """,
                (*item, now),
            )
        conn.commit()


def log_activity(
    action_type: str,
    exam_name: Optional[str] = None,
    doc_type: Optional[str] = None,
    output_format: Optional[str] = None,
    final_kb: Optional[int] = None,
) -> None:
    init_db(seed_defaults=False)
    now = datetime.utcnow().isoformat()
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO process_logs
            (action_type, exam_name, doc_type, output_format, final_kb, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (action_type, exam_name, doc_type, output_format, final_kb, now),
        )
        conn.commit()


def backup_db(backup_dir: Optional[Path] = None) -> Path:
    target_dir = backup_dir or (BASE_DIR / "backups")
    target_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_file = target_dir / f"exam_specs_backup_{stamp}.db"
    with get_connection() as src, sqlite3.connect(backup_file) as dst:
        src.backup(dst)
    return backup_file


if __name__ == "__main__":
    init_db(seed_defaults=True)
    specs = get_all_specs()
    print(f"DB Path: {DB_PATH}")
    print(f"Total Specs Loaded: {len(specs)}")
    for s in specs[:6]:
        print(
            f" - {s['exam_name']} | {s['doc_type']}: {s['width']}x{s['height']} px, "
            f"{s['min_kb']}-{s['max_kb']} KB ({s['output_format']}) [{s['source']}]"
        )