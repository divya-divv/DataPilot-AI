import sqlite3
import hashlib
import secrets
import hmac
import time
import os

from fastapi import APIRouter, HTTPException, Header
from pydantic import BaseModel, EmailStr


router = APIRouter()

DATA_DIR = os.getenv(
    "DATA_DIR",
    os.path.dirname(os.path.abspath(__file__))
)
os.makedirs(DATA_DIR, exist_ok=True)
DB_PATH = os.path.join(DATA_DIR, "datapilot_users.db")
SESSION_DURATION = 60 * 60 * 12
ITERATIONS = 600000


def get_db():
    return sqlite3.connect(DB_PATH)


def initialize_database():
    with get_db() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                email TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                salt TEXT NOT NULL
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS sessions (
                token_hash TEXT PRIMARY KEY,
                user_id INTEGER NOT NULL,
                expires_at REAL NOT NULL,
                FOREIGN KEY(user_id) REFERENCES users(id)
            )
        """)


initialize_database()


class RegisterRequest(BaseModel):
    name: str
    email: EmailStr
    password: str


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


def hash_password(password, salt):
    return hashlib.pbkdf2_hmac(
        "sha256",
        password.encode(),
        salt.encode(),
        ITERATIONS
    ).hex()


def create_session(user_id):
    token = secrets.token_urlsafe(32)
    token_hash = hashlib.sha256(token.encode()).hexdigest()
    expires = time.time() + SESSION_DURATION

    with get_db() as conn:
        conn.execute(
            "INSERT INTO sessions VALUES (?, ?, ?)",
            (token_hash, user_id, expires)
        )

    return token


def verify_session(token):
    if not token:
        return None

    token_hash = hashlib.sha256(token.encode()).hexdigest()

    with get_db() as conn:
        row = conn.execute(
            """
            SELECT user_id, expires_at
            FROM sessions
            WHERE token_hash = ?
            """,
            (token_hash,)
        ).fetchone()

        if not row:
            return None

        user_id, expires_at = row

        if expires_at < time.time():
            conn.execute(
                "DELETE FROM sessions WHERE token_hash = ?",
                (token_hash,)
            )
            return None

        return user_id


@router.post("/register")
def register(payload: RegisterRequest):

    name = payload.name.strip()
    email = payload.email.lower().strip()

    if not name or len(name) > 80:
        raise HTTPException(400, "Enter a valid name")

    if len(payload.password) < 10 or len(payload.password) > 128:
        raise HTTPException(
            400,
            "Password must contain 10 to 128 characters"
        )

    salt = secrets.token_hex(16)
    password_hash = hash_password(payload.password, salt)

    try:
        with get_db() as conn:
            cursor = conn.execute(
                """
                INSERT INTO users
                (name, email, password_hash, salt)
                VALUES (?, ?, ?, ?)
                """,
                (name, email, password_hash, salt)
            )

            user_id = cursor.lastrowid

        token = create_session(user_id)

        return {
            "message": "Registration successful",
            "access_token": token,
            "token_type": "bearer",
            "name": name
        }

    except sqlite3.IntegrityError:
        raise HTTPException(409, "Email already registered")


@router.post("/login")
def login(payload: LoginRequest):

    email = payload.email.lower().strip()

    with get_db() as conn:
        user = conn.execute(
            """
            SELECT id, name, password_hash, salt
            FROM users
            WHERE email = ?
            """,
            (email,)
        ).fetchone()

    if not user:
        raise HTTPException(401, "Invalid email or password")

    user_id, name, stored_hash, salt = user
    supplied_hash = hash_password(payload.password, salt)

    if not hmac.compare_digest(stored_hash, supplied_hash):
        raise HTTPException(401, "Invalid email or password")

    token = create_session(user_id)

    return {
        "message": "Login successful",
        "access_token": token,
        "token_type": "bearer",
        "name": name
    }


@router.get("/me")
def current_user(authorization: str = Header(None)):

    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(401, "Authentication required")

    token = authorization.split(" ", 1)[1]
    user_id = verify_session(token)

    if not user_id:
        raise HTTPException(401, "Session expired or invalid")

    with get_db() as conn:
        user = conn.execute(
            "SELECT name, email FROM users WHERE id = ?",
            (user_id,)
        ).fetchone()

    if not user:
        raise HTTPException(401, "User not found")

    return {
        "name": user[0],
        "email": user[1]
    }


@router.post("/logout")
def logout(authorization: str = Header(None)):

    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(401, "Authentication required")

    token = authorization.split(" ", 1)[1]
    token_hash = hashlib.sha256(token.encode()).hexdigest()

    with get_db() as conn:
        conn.execute(
            "DELETE FROM sessions WHERE token_hash = ?",
            (token_hash,)
        )

    return {"message": "Logged out successfully"}