#!/usr/bin/env bash
#
# JobFlowTrack Database Backup Script
#
# Creates timestamped SQLite backups with configurable retention.
# Safe for use with cron:
#   0 2 * * * /path/to/jobflowtrack/scripts/backup_db.sh
#
# Environment variables (all optional — sensible defaults):
#   JOBFLOWTRACK_DATABASE_URL  — SQLite DB path (default: sqlite:///./jobflowtrack.db)
#   JOBFLOWTRACK_BACKUP_DIR    — Backup destination (default: ./backups)
#   JOBFLOWTRACK_BACKUP_RETENTION — Max backups to keep (default: 30)
#
set -euo pipefail

# ── Configuration ──────────────────────────────────────────────────────

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"

# Parse DB path from DATABASE_URL (strip sqlite:/// prefix)
DB_URL="${JOBFLOWTRACK_DATABASE_URL:-sqlite:///./jobflowtrack.db}"
DB_PATH="${DB_URL#sqlite:///}"

# Make relative paths relative to project dir
if [[ "$DB_PATH" != /* ]]; then
    DB_PATH="${PROJECT_DIR}/${DB_PATH}"
fi

BACKUP_DIR="${JOBFLOWTRACK_BACKUP_DIR:-${PROJECT_DIR}/backups}"
RETENTION="${JOBFLOWTRACK_BACKUP_RETENTION:-30}"
TIMESTAMP="$(date +%Y%m%d_%H%M%S)"
BACKUP_FILE="${BACKUP_DIR}/jobflowtrack_${TIMESTAMP}.db"

# ── Preflight Checks ──────────────────────────────────────────────────

if [[ ! -f "$DB_PATH" ]]; then
    echo "ERROR: Database file not found: $DB_PATH" >&2
    exit 1
fi

mkdir -p "$BACKUP_DIR"

# ── Backup ─────────────────────────────────────────────────────────────

echo "Backing up: $DB_PATH → $BACKUP_FILE"

# Use SQLite's backup API for consistency (no corruption from WAL)
if command -v sqlite3 &>/dev/null; then
    sqlite3 "$DB_PATH" ".backup '$BACKUP_FILE'"
else
    # Fallback to file copy if sqlite3 CLI not available
    cp "$DB_PATH" "$BACKUP_FILE"
    # Also copy WAL/SHM files if they exist
    [[ -f "${DB_PATH}-wal" ]] && cp "${DB_PATH}-wal" "${BACKUP_FILE}-wal"
    [[ -f "${DB_PATH}-shm" ]] && cp "${DB_PATH}-shm" "${BACKUP_FILE}-shm"
fi

BACKUP_SIZE="$(du -h "$BACKUP_FILE" | cut -f1)"
echo "Backup complete: $BACKUP_FILE ($BACKUP_SIZE)"

# ── Retention ──────────────────────────────────────────────────────────

BACKUP_COUNT="$(ls -1 "${BACKUP_DIR}"/jobflowtrack_*.db 2>/dev/null | wc -l)"

if (( BACKUP_COUNT > RETENTION )); then
    DELETE_COUNT=$((BACKUP_COUNT - RETENTION))
    echo "Enforcing retention (keep ${RETENTION}): removing ${DELETE_COUNT} old backup(s)"

    ls -1t "${BACKUP_DIR}"/jobflowtrack_*.db | tail -n "$DELETE_COUNT" | while read -r old; do
        echo "  Removing: $(basename "$old")"
        rm -f "$old" "${old}-wal" "${old}-shm"
    done
fi

echo "Done. Backups in ${BACKUP_DIR}: $(ls -1 "${BACKUP_DIR}"/jobflowtrack_*.db 2>/dev/null | wc -l) file(s)"
