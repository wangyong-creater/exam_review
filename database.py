import hashlib
import hmac
import json
import secrets
import sqlite3

from config import DATABASE_PATH, DEFAULT_SETTINGS


LEGACY_USER_ID = "legacy"


def make_user_id(value):
    """Legacy helper kept for old callers/tests."""
    if not value:
        return "anonymous"
    return hashlib.md5(value.encode("utf-8")).hexdigest()[:16]


def get_db():
    """获取数据库连接"""
    conn = sqlite3.connect(DATABASE_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def _column_exists(cursor, table, column):
    cursor.execute(f"PRAGMA table_info({table})")
    return any(row["name"] == column for row in cursor.fetchall())


def _normalize_username(username):
    return (username or "").strip().casefold()


def _hash_password(password):
    salt = secrets.token_hex(16)
    iterations = 200000
    digest = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt.encode("utf-8"),
        iterations,
    ).hex()
    return f"pbkdf2_sha256${iterations}${salt}${digest}"


def _verify_password(password, password_hash):
    try:
        method, iterations, salt, expected = password_hash.split("$", 3)
        if method != "pbkdf2_sha256":
            return False
        digest = hashlib.pbkdf2_hmac(
            "sha256",
            password.encode("utf-8"),
            salt.encode("utf-8"),
            int(iterations),
        ).hex()
        return hmac.compare_digest(digest, expected)
    except Exception:
        return False


def init_db():
    """初始化数据库表，并迁移旧数据到可按用户隔离的结构"""
    conn = get_db()
    cursor = conn.cursor()

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id TEXT PRIMARY KEY,
            username TEXT NOT NULL,
            username_norm TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL,
            created_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS user_settings (
            user_id TEXT PRIMARY KEY,
            api_key TEXT,
            base_url TEXT,
            model TEXT,
            updated_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users(id)
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS documents (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            filename TEXT NOT NULL,
            upload_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            user_id TEXT DEFAULT 'legacy'
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS questions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            document_id INTEGER NOT NULL,
            question_type TEXT NOT NULL,
            question_text TEXT NOT NULL,
            options TEXT,
            correct_answer TEXT,
            order_num INTEGER DEFAULT 0,
            FOREIGN KEY (document_id) REFERENCES documents(id)
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS user_answers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            question_id INTEGER NOT NULL,
            user_answer TEXT NOT NULL,
            is_correct INTEGER,
            user_id TEXT DEFAULT 'anonymous',
            answer_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (question_id) REFERENCES questions(id)
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS ai_responses (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            question_id INTEGER NOT NULL,
            user_answer TEXT,
            ai_analysis TEXT NOT NULL,
            response_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            user_id TEXT DEFAULT 'legacy',
            FOREIGN KEY (question_id) REFERENCES questions(id)
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS favorites (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            question_id INTEGER NOT NULL,
            user_id TEXT DEFAULT 'anonymous',
            created_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(question_id, user_id),
            FOREIGN KEY (question_id) REFERENCES questions(id)
        )
    """)

    if not _column_exists(cursor, "documents", "user_id"):
        cursor.execute("ALTER TABLE documents ADD COLUMN user_id TEXT DEFAULT 'legacy'")
    if not _column_exists(cursor, "user_answers", "user_id"):
        cursor.execute("ALTER TABLE user_answers ADD COLUMN user_id TEXT DEFAULT 'anonymous'")
    if not _column_exists(cursor, "favorites", "user_id"):
        cursor.execute("ALTER TABLE favorites ADD COLUMN user_id TEXT DEFAULT 'anonymous'")
    if not _column_exists(cursor, "ai_responses", "user_id"):
        cursor.execute("ALTER TABLE ai_responses ADD COLUMN user_id TEXT DEFAULT 'legacy'")

    cursor.execute("UPDATE documents SET user_id = ? WHERE user_id IS NULL OR user_id = ''", (LEGACY_USER_ID,))
    cursor.execute("UPDATE ai_responses SET user_id = ? WHERE user_id IS NULL OR user_id = ''", (LEGACY_USER_ID,))

    conn.commit()
    conn.close()


# ===================== 用户与设置 =====================

def get_user_count():
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT COUNT(*) AS cnt FROM users")
    count = cursor.fetchone()["cnt"]
    conn.close()
    return count


def create_user(username, password):
    """创建本地用户账号"""
    username = (username or "").strip()
    username_norm = _normalize_username(username)
    password = password or ""

    if len(username) < 2 or len(username) > 32:
        raise ValueError("用户名长度需要在 2-32 个字符之间")
    if len(password) < 4:
        raise ValueError("密码至少需要 4 个字符")

    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT id FROM users WHERE username_norm = ?", (username_norm,))
    if cursor.fetchone():
        conn.close()
        raise ValueError("用户名已存在")

    user_id = secrets.token_hex(16)
    cursor.execute(
        "INSERT INTO users (id, username, username_norm, password_hash) VALUES (?, ?, ?, ?)",
        (user_id, username, username_norm, _hash_password(password)),
    )
    conn.commit()
    conn.close()
    return get_user_by_id(user_id)


def authenticate_user(username, password):
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM users WHERE username_norm = ?", (_normalize_username(username),))
    row = cursor.fetchone()
    conn.close()
    if not row or not _verify_password(password or "", row["password_hash"]):
        return None
    return dict(row)


def get_user_by_id(user_id):
    if not user_id:
        return None
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT id, username, created_time FROM users WHERE id = ?", (user_id,))
    row = cursor.fetchone()
    conn.close()
    return dict(row) if row else None


def claim_legacy_data(user_id):
    """首次创建账号时，把旧版未归属数据交给第一个用户。"""
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("UPDATE documents SET user_id = ? WHERE user_id = ?", (user_id, LEGACY_USER_ID))
    cursor.execute(
        "UPDATE user_answers SET user_id = ? WHERE user_id IN ('anonymous', 'legacy', 'default')",
        (user_id,),
    )
    cursor.execute(
        "UPDATE favorites SET user_id = ? WHERE user_id IN ('anonymous', 'legacy', 'default')",
        (user_id,),
    )
    cursor.execute("UPDATE ai_responses SET user_id = ? WHERE user_id = ?", (user_id, LEGACY_USER_ID))
    conn.commit()
    conn.close()


def get_user_settings(user_id):
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT api_key, base_url, model FROM user_settings WHERE user_id = ?", (user_id,))
    row = cursor.fetchone()
    conn.close()
    settings = DEFAULT_SETTINGS.copy()
    if row:
        for key in ("api_key", "base_url", "model"):
            if row[key] is not None:
                settings[key] = row[key]
    return settings


def save_user_settings(user_id, settings):
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("""
        INSERT INTO user_settings (user_id, api_key, base_url, model, updated_time)
        VALUES (?, ?, ?, ?, CURRENT_TIMESTAMP)
        ON CONFLICT(user_id) DO UPDATE SET
            api_key = excluded.api_key,
            base_url = excluded.base_url,
            model = excluded.model,
            updated_time = CURRENT_TIMESTAMP
    """, (
        user_id,
        settings.get("api_key", ""),
        settings.get("base_url", DEFAULT_SETTINGS["base_url"]),
        settings.get("model", DEFAULT_SETTINGS["model"]),
    ))
    conn.commit()
    conn.close()


# ===================== 题库数据 =====================

def save_document(filename, user_id):
    """保存文档记录"""
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("INSERT INTO documents (filename, user_id) VALUES (?, ?)", (filename, user_id))
    doc_id = cursor.lastrowid
    conn.commit()
    conn.close()
    return doc_id


def save_questions(document_id, questions):
    """批量保存题目"""
    conn = get_db()
    cursor = conn.cursor()
    for i, q in enumerate(questions):
        options_json = json.dumps(q.get("options", []), ensure_ascii=False) if q.get("options") else None
        cursor.execute(
            "INSERT INTO questions (document_id, question_type, question_text, options, correct_answer, order_num) VALUES (?, ?, ?, ?, ?, ?)",
            (document_id, q["type"], q["question"], options_json, q.get("answer", ""), i + 1),
        )
    conn.commit()
    conn.close()


def _rows_to_questions(rows):
    questions = []
    for row in rows:
        q = dict(row)
        if q["options"]:
            q["options"] = json.loads(q["options"])
        questions.append(q)
    return questions


def get_questions_by_document(document_id, user_id):
    """获取某文档的所有题目。题库公开，user_id 仅保留兼容旧调用。"""
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT q.* FROM questions q
        WHERE q.document_id = ?
        ORDER BY q.order_num
    """, (document_id,))
    rows = cursor.fetchall()
    conn.close()
    return _rows_to_questions(rows)


def question_belongs_to_user(question_id, user_id):
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT 1 FROM questions q
        WHERE q.id = ?
        LIMIT 1
    """, (question_id,))
    ok = cursor.fetchone() is not None
    conn.close()
    return ok


def save_user_answer(question_id, user_answer, is_correct, user_id):
    """保存用户答案"""
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute(
        "INSERT INTO user_answers (question_id, user_answer, is_correct, user_id) VALUES (?, ?, ?, ?)",
        (question_id, user_answer, is_correct, user_id),
    )
    conn.commit()
    conn.close()


def save_ai_response(question_id, user_answer, ai_analysis, user_id):
    """保存AI回复"""
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute(
        "INSERT INTO ai_responses (question_id, user_answer, ai_analysis, user_id) VALUES (?, ?, ?, ?)",
        (question_id, user_answer, ai_analysis, user_id),
    )
    conn.commit()
    conn.close()


def get_ai_response(question_id, user_answer, user_id):
    """获取当前用户已存储的AI回复"""
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute(
        "SELECT ai_analysis FROM ai_responses WHERE question_id = ? AND user_answer = ? AND user_id = ? ORDER BY response_time DESC LIMIT 1",
        (question_id, user_answer, user_id),
    )
    row = cursor.fetchone()
    conn.close()
    return row["ai_analysis"] if row else None


def get_all_documents(user_id):
    """获取公开题库文档列表。user_id 仅保留兼容旧调用。"""
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM documents ORDER BY upload_time DESC")
    rows = cursor.fetchall()
    conn.close()
    return [dict(row) for row in rows]


def delete_document(document_id, user_id):
    """删除当前用户的文档及其所有相关数据"""
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT id FROM documents WHERE id = ? AND user_id = ?", (document_id, user_id))
    if not cursor.fetchone():
        conn.close()
        return False

    cursor.execute("SELECT id FROM questions WHERE document_id = ?", (document_id,))
    question_ids = [row["id"] for row in cursor.fetchall()]

    if question_ids:
        placeholders = ",".join("?" * len(question_ids))
        cursor.execute(f"DELETE FROM user_answers WHERE question_id IN ({placeholders})", question_ids)
        cursor.execute(f"DELETE FROM ai_responses WHERE question_id IN ({placeholders})", question_ids)
        cursor.execute(f"DELETE FROM favorites WHERE question_id IN ({placeholders})", question_ids)
        cursor.execute("DELETE FROM questions WHERE document_id = ?", (document_id,))

    cursor.execute("DELETE FROM documents WHERE id = ? AND user_id = ?", (document_id, user_id))
    conn.commit()
    conn.close()
    return True


# ===================== 收藏功能 =====================

def toggle_favorite(question_id, user_id):
    """切换收藏状态，返回当前是否收藏"""
    if not question_belongs_to_user(question_id, user_id):
        raise ValueError("题目不存在或无权访问")

    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT id FROM favorites WHERE question_id = ? AND user_id = ?", (question_id, user_id))
    row = cursor.fetchone()
    if row:
        cursor.execute("DELETE FROM favorites WHERE question_id = ? AND user_id = ?", (question_id, user_id))
        is_fav = False
    else:
        cursor.execute("INSERT INTO favorites (question_id, user_id) VALUES (?, ?)", (question_id, user_id))
        is_fav = True
    conn.commit()
    conn.close()
    return is_fav


def get_favorite_question_ids(user_id):
    """获取当前用户所有收藏的题目ID集合"""
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT f.question_id FROM favorites f
        JOIN questions q ON q.id = f.question_id
        JOIN documents d ON d.id = q.document_id
        WHERE f.user_id = ?
    """, (user_id,))
    ids = {row["question_id"] for row in cursor.fetchall()}
    conn.close()
    return ids


def get_favorite_questions(user_id):
    """获取当前用户所有收藏的题目（含文档名）"""
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT q.*, d.filename FROM questions q
        JOIN favorites f ON q.id = f.question_id
        JOIN documents d ON q.document_id = d.id
        WHERE f.user_id = ?
        ORDER BY f.created_time DESC
    """, (user_id,))
    rows = cursor.fetchall()
    conn.close()
    return _rows_to_questions(rows)


# ===================== 错题本 =====================

def get_wrong_questions(user_id):
    """获取当前用户所有答错的题目"""
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT q.*, d.filename,
            (SELECT ua.user_answer FROM user_answers ua
             WHERE ua.question_id = q.id AND ua.user_id = ? ORDER BY ua.answer_time DESC LIMIT 1) as last_answer,
            (SELECT COUNT(*) FROM user_answers ua
             WHERE ua.question_id = q.id AND ua.user_id = ? AND ua.is_correct = 0) as wrong_count
        FROM questions q
        JOIN documents d ON q.document_id = d.id
        WHERE q.correct_answer IS NOT NULL AND q.correct_answer != ''
        AND q.id IN (
            SELECT DISTINCT ua.question_id FROM user_answers ua
            WHERE ua.user_id = ? AND ua.is_correct = 0
            AND ua.question_id NOT IN (
                SELECT ua2.question_id FROM user_answers ua2
                WHERE ua2.user_id = ? AND ua2.is_correct = 1
                AND ua2.answer_time > ua.answer_time
            )
        )
        ORDER BY wrong_count DESC
    """, (user_id, user_id, user_id, user_id))
    rows = cursor.fetchall()
    conn.close()
    return _rows_to_questions(rows)


# ===================== 随机刷题 =====================

def get_random_questions(count=10, question_type=None, user_id=None):
    """从公开题库中随机获取题目"""
    conn = get_db()
    cursor = conn.cursor()
    query = """
        SELECT q.*, d.filename FROM questions q
        JOIN documents d ON q.document_id = d.id
    """
    params = []
    if question_type:
        query += " WHERE q.question_type = ?"
        params.append(question_type)
    query += " ORDER BY RANDOM() LIMIT ?"
    params.append(count)
    cursor.execute(query, params)
    rows = cursor.fetchall()
    conn.close()
    return _rows_to_questions(rows)


# ===================== 统计数据 =====================

def get_stats(user_id):
    """获取当前用户复习统计数据"""
    conn = get_db()
    cursor = conn.cursor()
    stats = {}

    cursor.execute("""
        SELECT COUNT(*) as cnt FROM questions q
        JOIN documents d ON q.document_id = d.id
    """)
    stats["total_questions"] = cursor.fetchone()["cnt"]

    cursor.execute("SELECT COUNT(DISTINCT question_id) as cnt FROM user_answers WHERE user_id = ?", (user_id,))
    stats["answered_questions"] = cursor.fetchone()["cnt"]

    cursor.execute("SELECT COUNT(*) as cnt FROM user_answers WHERE user_id = ?", (user_id,))
    stats["total_attempts"] = cursor.fetchone()["cnt"]

    cursor.execute("SELECT COUNT(*) as cnt FROM user_answers WHERE is_correct = 1 AND user_id = ?", (user_id,))
    stats["correct_attempts"] = cursor.fetchone()["cnt"]

    cursor.execute("SELECT COUNT(*) as cnt FROM user_answers WHERE is_correct = 0 AND user_id = ?", (user_id,))
    stats["wrong_attempts"] = cursor.fetchone()["cnt"]

    cursor.execute("""
        SELECT d.id, d.filename,
            COUNT(ua.id) as attempts,
            SUM(CASE WHEN ua.is_correct = 1 THEN 1 ELSE 0 END) as correct,
            (SELECT COUNT(*) FROM questions q2 WHERE q2.document_id = d.id) as q_count
        FROM documents d
        LEFT JOIN questions q ON q.document_id = d.id
        LEFT JOIN user_answers ua ON ua.question_id = q.id AND ua.user_id = ?
        GROUP BY d.id
        ORDER BY d.upload_time DESC
    """, (user_id,))
    stats["by_document"] = [dict(row) for row in cursor.fetchall()]

    cursor.execute("""
        SELECT q.question_type,
            COUNT(ua.id) as attempts,
            SUM(CASE WHEN ua.is_correct = 1 THEN 1 ELSE 0 END) as correct
        FROM questions q
        JOIN documents d ON q.document_id = d.id
        JOIN user_answers ua ON ua.question_id = q.id
        WHERE ua.user_id = ?
        GROUP BY q.question_type
    """, (user_id,))
    stats["by_type"] = [dict(row) for row in cursor.fetchall()]

    cursor.execute("""
        SELECT DATE(answer_time) as day,
            COUNT(*) as attempts,
            SUM(CASE WHEN is_correct = 1 THEN 1 ELSE 0 END) as correct
        FROM user_answers
        WHERE user_id = ? AND answer_time >= DATE('now', '-7 days')
        GROUP BY DATE(answer_time)
        ORDER BY day
    """, (user_id,))
    stats["daily"] = [dict(row) for row in cursor.fetchall()]

    conn.close()
    return stats


# ===================== 搜索题目 =====================

def search_questions(keyword, user_id, limit=50):
    """搜索公开题库中的题目"""
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT q.*, d.filename FROM questions q
        JOIN documents d ON q.document_id = d.id
        WHERE q.question_text LIKE ? OR q.correct_answer LIKE ?
        ORDER BY d.upload_time DESC
        LIMIT ?
    """, (f"%{keyword}%", f"%{keyword}%", limit))
    rows = cursor.fetchall()
    conn.close()
    return _rows_to_questions(rows)
