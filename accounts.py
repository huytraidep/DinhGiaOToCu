"""Tài khoản thử nghiệm lưu cục bộ bằng SQLite. Không dùng cho website public."""
from __future__ import annotations

import hashlib
import hmac
import os
import re
import sqlite3
from contextlib import closing
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent / 'data' / 'accounts.db'
ITERATIONS = 320_000


def connect(db_path: Path | None = None):
    path = db_path or DB_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    return sqlite3.connect(path, timeout=10)


def init_db(db_path: Path | None = None):
    with closing(connect(db_path)) as db, db:
        db.execute('''CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL UNIQUE,
            email TEXT NOT NULL UNIQUE,
            salt BLOB NOT NULL,
            password_hash BLOB NOT NULL,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )''')


def _digest(password: str, salt: bytes) -> bytes:
    return hashlib.pbkdf2_hmac('sha256', password.encode('utf-8'), salt, ITERATIONS)


def register(username: str, email: str, password: str, db_path: Path | None = None):
    """Trả về (thành công, thông báo)."""
    username = username.strip().lower()
    email = email.strip().lower()
    if not re.fullmatch(r'[a-z0-9_]{3,24}', username):
        return False, 'Tên tài khoản cần 3–24 ký tự, chỉ gồm chữ không dấu, số hoặc dấu _.'
    if not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+', email):
        return False, 'Email không hợp lệ.'
    if len(password) < 8:
        return False, 'Mật khẩu cần có ít nhất 8 ký tự.'
    if len(password) > 128:
        return False, 'Mật khẩu quá dài.'
    salt = os.urandom(16)
    digest = _digest(password, salt)
    init_db(db_path)
    try:
        with closing(connect(db_path)) as db, db:
            db.execute(
                'INSERT INTO users(username,email,salt,password_hash) VALUES(?,?,?,?)',
                (username, email, salt, digest)
            )
    except sqlite3.IntegrityError:
        return False, 'Tên tài khoản hoặc email đã tồn tại.'
    return True, 'Tạo tài khoản thành công! Bạn có thể đăng nhập.'


def login(username: str, password: str, db_path: Path | None = None) -> bool:
    init_db(db_path)
    with closing(connect(db_path)) as db, db:
        result = db.execute(
            'SELECT salt, password_hash FROM users WHERE username=?',
            (username.strip().lower(),)
        ).fetchone()
    if not result:
        return False
    salt, expected = result
    return hmac.compare_digest(_digest(password, salt), expected)
