import os
import sys
import io
import zipfile
import tempfile
import secrets

# 修复 Windows 终端编码问题
if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

from flask import Flask, render_template, request, jsonify, redirect, url_for, session
from config import SECRET_KEY, UPLOAD_FOLDER, MAX_CONTENT_LENGTH
from database import (
    init_db, save_document, save_questions, get_questions_by_document,
    save_user_answer, save_ai_response, get_ai_response, get_all_documents,
    delete_document, toggle_favorite, get_favorite_question_ids,
    get_favorite_questions, get_wrong_questions, get_random_questions, get_stats,
    search_questions, create_user, authenticate_user, get_user_count,
    get_user_by_id, claim_legacy_data, get_user_settings, save_user_settings,
    question_belongs_to_user
)
from parser import extract_text
from ai_service import parse_questions_from_text, ai_grade_answer, ai_explain_question, ai_chat

app = Flask(__name__)
app.secret_key = SECRET_KEY
app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER
app.config["MAX_CONTENT_LENGTH"] = MAX_CONTENT_LENGTH

# 确保上传目录存在
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
init_db()

ALLOWED_EXTENSIONS = {"pdf", "docx", "pptx", "zip"}
AUTH_REQUIRED_ENDPOINTS = {
    "upload_file",
    "api_delete_document",
    "get_server_settings",
    "save_server_settings",
}


def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


def is_doc_file(filename):
    """判断是否为可解析的文档文件"""
    return "." in filename and filename.rsplit(".", 1)[1].lower() in {"pdf", "docx", "pptx"}


def current_user_id():
    return session.get("user_id")


def current_actor_id():
    user_id = current_user_id()
    if user_id:
        return user_id
    if "guest_id" not in session:
        session["guest_id"] = "guest:" + secrets.token_hex(16)
    return session["guest_id"]


def current_user():
    return get_user_by_id(current_user_id())


def get_effective_ai_settings(data=None):
    """优先使用浏览器本地传入的 AI 设置，否则使用当前用户的服务器端设置。"""
    data = data or {}
    settings = data.get("ai_settings") or {}
    if settings.get("api_key"):
        return settings
    return get_user_settings(current_actor_id())


def require_question_access(question_id):
    return question_id and question_belongs_to_user(question_id, current_actor_id())


def safe_next_url(value):
    return value if value and value.startswith("/") and not value.startswith("//") else url_for("index")


@app.context_processor
def inject_user():
    return {"current_user": current_user()}


@app.before_request
def require_login():
    if request.endpoint in {"static", "login", "register"} or request.endpoint is None:
        return None
    if request.endpoint not in AUTH_REQUIRED_ENDPOINTS:
        current_actor_id()
        return None
    if current_user():
        return None
    session.clear()
    if request.path.startswith("/api/") or request.method != "GET":
        return jsonify({"error": "请先登录"}), 401
    return redirect(url_for("login", next=request.full_path if request.query_string else request.path))


@app.route("/login", methods=["GET", "POST"])
def login():
    """本地用户登录"""
    if get_user_count() == 0:
        return redirect(url_for("register", next=request.args.get("next", "")))

    error = None
    next_url = safe_next_url(request.values.get("next"))
    if request.method == "POST":
        username = request.form.get("username", "")
        password = request.form.get("password", "")
        user = authenticate_user(username, password)
        if user:
            session["user_id"] = user["id"]
            return redirect(next_url)
        error = "用户名或密码不正确"
    return render_template("login.html", error=error, next_url=next_url)


@app.route("/register", methods=["GET", "POST"])
def register():
    """创建本地用户。第一个用户会接管旧版未归属题库。"""
    error = None
    next_url = safe_next_url(request.values.get("next"))
    if request.method == "POST":
        username = request.form.get("username", "")
        password = request.form.get("password", "")
        password2 = request.form.get("password2", "")
        if password != password2:
            error = "两次输入的密码不一致"
        else:
            first_user = get_user_count() == 0
            try:
                user = create_user(username, password)
                if first_user:
                    claim_legacy_data(user["id"])
                session["user_id"] = user["id"]
                return redirect(next_url)
            except ValueError as exc:
                error = str(exc)
    return render_template("register.html", error=error, next_url=next_url, first_user=get_user_count() == 0)


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


@app.route("/")
def index():
    """首页 - 上传文档 & 历史文档列表"""
    documents = get_all_documents(current_actor_id())
    return render_template("index.html", documents=documents)


@app.route("/upload", methods=["POST"])
def upload_file():
    """处理文件上传"""
    if "file" not in request.files:
        return jsonify({"error": "没有选择文件"}), 400

    file = request.files["file"]
    if file.filename == "":
        return jsonify({"error": "没有选择文件"}), 400

    if not allowed_file(file.filename):
        return jsonify({"error": "不支持的文件格式，仅支持 PDF、DOCX、PPTX 和 ZIP"}), 400

    # 保存文件
    filename = file.filename
    user_upload_folder = os.path.join(app.config["UPLOAD_FOLDER"], current_user_id())
    os.makedirs(user_upload_folder, exist_ok=True)
    filepath = os.path.join(user_upload_folder, filename)
    file.save(filepath)

    try:
        all_text = ""

        if filename.lower().endswith(".zip"):
            with zipfile.ZipFile(filepath, "r") as zf:
                for name in zf.namelist():
                    if is_doc_file(name) and not name.startswith("__MACOSX"):
                        with tempfile.TemporaryDirectory() as tmp_dir:
                            extracted = zf.extract(name, tmp_dir)
                            all_text += extract_text(extracted) + "\n"
            if not all_text.strip():
                return jsonify({"error": "ZIP中未找到可解析的PDF/DOCX/PPTX文件"}), 400
        else:
            all_text = extract_text(filepath)

        if not all_text.strip():
            return jsonify({"error": "文档内容为空，无法识别题目"}), 400

        # AI识别题目
        questions = parse_questions_from_text(all_text, get_effective_ai_settings())
        if not questions:
            return jsonify({"error": "未能从文档中识别到题目"}), 400

        # 保存到数据库
        doc_id = save_document(filename, current_user_id())
        save_questions(doc_id, questions)

        return jsonify({"success": True, "document_id": doc_id, "count": len(questions)})

    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/quiz/<int:document_id>")
def quiz(document_id):
    """答题页面"""
    questions = get_questions_by_document(document_id, current_actor_id())
    if not questions:
        return redirect(url_for("index"))
    fav_ids = get_favorite_question_ids(current_actor_id())
    return render_template("quiz.html", questions=questions, document_id=document_id, fav_ids=fav_ids)


@app.route("/api/check_answer", methods=["POST"])
def check_answer():
    """检查答案（本地判断）"""
    data = request.get_json(silent=True) or {}
    question_id = data.get("question_id")
    user_answer = data.get("user_answer", "").strip()
    correct_answer = data.get("correct_answer", "").strip()

    if not user_answer:
        return jsonify({"error": "请先作答"}), 400
    if not require_question_access(question_id):
        return jsonify({"error": "题目不存在或无权访问"}), 404

    is_correct = user_answer.upper() == correct_answer.upper() if correct_answer else None
    save_user_answer(question_id, user_answer, 1 if is_correct else 0, current_actor_id())

    return jsonify({"is_correct": is_correct, "correct_answer": correct_answer})


@app.route("/api/ai_grade", methods=["POST"])
def ai_grade():
    """AI批改"""
    data = request.get_json(silent=True) or {}
    question_id = data.get("question_id")
    question_text = data.get("question_text")
    question_type = data.get("question_type")
    correct_answer = data.get("correct_answer", "")
    user_answer = data.get("user_answer", "")
    options = data.get("options")
    if not require_question_access(question_id):
        return jsonify({"error": "题目不存在或无权访问"}), 404
    user_settings = get_effective_ai_settings(data)

    cached = get_ai_response(question_id, user_answer, current_actor_id())
    if cached:
        return jsonify({"analysis": cached, "cached": True})

    analysis = ai_grade_answer(question_text, question_type, correct_answer, user_answer, options, user_settings)
    save_ai_response(question_id, user_answer, analysis, current_actor_id())

    return jsonify({"analysis": analysis, "cached": False})


@app.route("/api/ai_explain", methods=["POST"])
def ai_explain():
    """AI解析题目"""
    data = request.get_json(silent=True) or {}
    question_id = data.get("question_id")
    question_text = data.get("question_text")
    options = data.get("options")
    if not require_question_access(question_id):
        return jsonify({"error": "题目不存在或无权访问"}), 404
    user_settings = get_effective_ai_settings(data)

    cached = get_ai_response(question_id, "__explain__", current_actor_id())
    if cached:
        return jsonify({"analysis": cached, "cached": True})

    analysis = ai_explain_question(question_text, options, user_settings)
    save_ai_response(question_id, "__explain__", analysis, current_actor_id())

    return jsonify({"analysis": analysis, "cached": False})


# ===================== AI 对话 =====================

@app.route("/chat")
def chat_page():
    """AI对话页面"""
    return render_template("chat.html")


@app.route("/api/chat", methods=["POST"])
def chat_api():
    """AI对话接口"""
    data = request.get_json(silent=True) or {}
    message = data.get("message", "").strip()
    history = data.get("history", [])
    user_settings = get_effective_ai_settings(data)

    if not message:
        return jsonify({"error": "请输入问题"}), 400

    reply = ai_chat(message, history, user_settings)
    return jsonify({"reply": reply})


# ===================== 错题本 =====================

@app.route("/mistakes")
def mistakes_page():
    """错题本页面"""
    questions = get_wrong_questions(current_actor_id())
    fav_ids = get_favorite_question_ids(current_actor_id())
    return render_template("mistakes.html", questions=questions, fav_ids=fav_ids)


# ===================== 收藏 =====================

@app.route("/favorites")
def favorites_page():
    """收藏页面"""
    questions = get_favorite_questions(current_actor_id())
    fav_ids = get_favorite_question_ids(current_actor_id())
    return render_template("favorites.html", questions=questions, fav_ids=fav_ids)


@app.route("/api/toggle_favorite", methods=["POST"])
def api_toggle_favorite():
    """切换收藏状态"""
    data = request.get_json(silent=True) or {}
    question_id = data.get("question_id")
    if not question_id:
        return jsonify({"error": "缺少题目ID"}), 400
    try:
        is_fav = toggle_favorite(question_id, current_actor_id())
        return jsonify({"is_favorite": is_fav})
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 404


# ===================== 随机刷题 =====================

@app.route("/random")
def random_page():
    """随机刷题页面"""
    return render_template("random.html")


@app.route("/api/random_questions", methods=["POST"])
def api_random_questions():
    """获取随机题目"""
    data = request.get_json(silent=True) or {}
    count = data.get("count", 10)
    question_type = data.get("question_type")
    questions = get_random_questions(count, question_type, current_actor_id())
    fav_ids = list(get_favorite_question_ids(current_actor_id()))
    return jsonify({"questions": questions, "fav_ids": fav_ids})


# ===================== 统计 =====================

@app.route("/stats")
def stats_page():
    """统计页面"""
    stats = get_stats(current_actor_id())
    return render_template("stats.html", stats=stats)


# ===================== 搜索题目 =====================

@app.route("/api/search")
def api_search():
    """搜索题目"""
    keyword = request.args.get("q", "").strip()
    if not keyword:
        return jsonify({"error": "请输入搜索关键词"}), 400
    if len(keyword) < 2:
        return jsonify({"error": "搜索关键词至少2个字符"}), 400
    questions = search_questions(keyword, current_actor_id())
    fav_ids = list(get_favorite_question_ids(current_actor_id()))
    return jsonify({"questions": questions, "fav_ids": fav_ids, "count": len(questions)})


# ===================== 文档管理 =====================

@app.route("/api/document/<int:document_id>", methods=["DELETE"])
def api_delete_document(document_id):
    """删除文档"""
    try:
        deleted = delete_document(document_id, current_user_id())
        if not deleted:
            return jsonify({"error": "文档不存在或无权访问"}), 404
        return jsonify({"success": True})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


# ===================== 设置 =====================

@app.route("/settings")
def settings_page():
    """设置页面"""
    return render_template("settings.html")


@app.route("/api/server_settings", methods=["GET"])
def get_server_settings():
    """获取服务器端设置（API Key 脱敏）"""
    settings = get_user_settings(current_user_id())
    # 脱敏 API Key
    key = settings.get("api_key", "")
    if key and len(key) > 8:
        settings["api_key"] = key[:4] + "****" + key[-4:]
    return jsonify(settings)


@app.route("/api/server_settings", methods=["POST"])
def save_server_settings():
    """保存服务器端设置"""
    data = request.get_json(silent=True) or {}
    if not data:
        return jsonify({"error": "无效的请求数据"}), 400
    try:
        save_user_settings(current_user_id(), data)
        return jsonify({"success": True})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/test_connection", methods=["POST"])
def test_connection():
    """测试API连接"""
    data = request.get_json(silent=True) or {}
    user_settings = get_effective_ai_settings(data)
    try:
        reply = ai_chat("你好，请简短回复一句话确认连接正常。", None, user_settings)
        return jsonify({"success": True, "reply": reply})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)})


if __name__ == "__main__":
    import socket
    init_db()
    hostname = socket.gethostname()
    local_ip = socket.gethostbyname(hostname)
    port = int(os.environ.get("PORT", "5000"))
    print("题库应用启动中...")
    print(f"本机访问: http://127.0.0.1:{port}")
    print(f"局域网访问: http://{local_ip}:{port}")
    print("让同一WiFi下的人用上面的局域网地址即可访问")
    app.run(host="0.0.0.0", debug=False, port=port)
