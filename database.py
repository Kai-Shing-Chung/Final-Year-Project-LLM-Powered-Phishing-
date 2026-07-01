import sqlite3
import os

# On Render's free tier the filesystem is ephemeral, so we use /tmp which is
# always writable. For local development the data/ directory is used instead.
# For a persistent database on Render, upgrade to a paid plan and use a
# Render Disk, or switch to a hosted Postgres instance.
_LOCAL_DB = os.path.join(os.path.dirname(__file__), "data", "database.db")
_RENDER_DB = "/tmp/phishsim.db"

def _db_path() -> str:
    """Return the appropriate database path for the current environment."""
    # Render sets the RENDER environment variable automatically
    if os.environ.get("RENDER"):
        return _RENDER_DB
    # Ensure the local data/ directory exists
    os.makedirs(os.path.dirname(_LOCAL_DB), exist_ok=True)
    return _LOCAL_DB


def get_connection():
    """Return a connection to the SQLite database."""
    conn = sqlite3.connect(_db_path())
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    """Create the simulation_results table if it does not already exist."""
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS simulation_results (
            id                     INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp              DATETIME DEFAULT CURRENT_TIMESTAMP,
            session_id             TEXT NOT NULL,
            email_scenario_id      TEXT NOT NULL,
            outcome                TEXT NOT NULL,
            llm_feedback_generated TEXT,
            response_time_ms       INTEGER
        )
    """)
    conn.commit()
    conn.close()


def record_result(session_id, email_scenario_id, outcome,
                  llm_feedback=None, response_time_ms=None):
    """Insert a simulation result row into the database."""
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
        INSERT INTO simulation_results
            (session_id, email_scenario_id, outcome,
             llm_feedback_generated, response_time_ms)
        VALUES (?, ?, ?, ?, ?)
    """, (session_id, email_scenario_id, outcome, llm_feedback, response_time_ms))
    conn.commit()
    conn.close()


def get_all_results():
    """Return all simulation results ordered by most recent first."""
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT id, timestamp, session_id, email_scenario_id,
               outcome, llm_feedback_generated, response_time_ms
        FROM simulation_results
        ORDER BY timestamp DESC
    """)
    rows = cursor.fetchall()
    conn.close()
    return [dict(r) for r in rows]
