import json
import sys
import io
from openai import OpenAI
from config import load_settings

# 修复 Windows 终端编码问题
if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass


def get_client(user_settings=None):
    """获取AI客户端，优先使用用户传入的设置"""
    if user_settings and user_settings.get("api_key"):
        api_key = user_settings["api_key"]
        base_url = user_settings.get("base_url", "https://api.deepseek.com/v1")
        model = user_settings.get("model", "deepseek-chat")
    else:
        settings = load_settings()
        api_key = settings["api_key"]
        base_url = settings["base_url"]
        model = settings["model"]
    return OpenAI(api_key=api_key, base_url=base_url), model


def parse_questions_from_text(text, user_settings=None):
    """调用DeepSeek AI识别文本中的题目结构"""
    prompt = """请分析以下文本，识别其中的所有题目，并以JSON格式返回。

要求：
1. 识别题型：choice（选择题）、fill（填空题）、judge（判断题）
2. 提取题目文本、选项（如有）、正确答案（如有）
3. 返回格式为JSON数组，每个题目格式如下：
   - choice: {"type": "choice", "question": "题目文本", "options": ["A. xxx", "B. xxx", "C. xxx", "D. xxx"], "answer": "A"}
   - fill: {"type": "fill", "question": "题目文本（空格用___表示）", "answer": "正确答案"}
   - judge: {"type": "judge", "question": "题目文本", "answer": "对"或"错"}

注意：
- 如果文本中没有明确答案，answer字段留空字符串""
- 确保返回的是合法JSON数组
- 只返回JSON，不要返回其他文字

文本内容：
"""
    try:
        client, model = get_client(user_settings)
        response = client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": "你是一个专业的题目识别助手，擅长从文档中提取和结构化题目信息。只返回JSON格式数据。"},
                {"role": "user", "content": prompt + text[:8000]}
            ],
            temperature=0.1,
            max_tokens=4096
        )
        content = response.choices[0].message.content.strip()
        if content.startswith("```"):
            lines = content.split("\n")
            content = "\n".join(lines[1:-1])
        questions = json.loads(content)
        return questions
    except json.JSONDecodeError:
        try:
            start = content.find("[")
            end = content.rfind("]") + 1
            if start >= 0 and end > start:
                questions = json.loads(content[start:end])
                return questions
        except Exception:
            pass
        raise Exception("AI返回的题目格式无法解析，请重试")
    except Exception as e:
        raise Exception(f"AI服务调用失败: {str(e)}")


def ai_grade_answer(question_text, question_type, correct_answer, user_answer, options=None, user_settings=None):
    """AI批改答案并给出解析"""
    context = f"题目：{question_text}\n题型：{question_type}\n"
    if options:
        context += f"选项：{', '.join(options)}\n"
    if correct_answer:
        context += f"参考答案：{correct_answer}\n"
    context += f"学生答案：{user_answer}\n"

    prompt = f"""{context}

请对学生的答案进行批改和解析：
1. 判断答案是否正确
2. 给出详细的解析说明
3. 如果答案错误，解释正确答案为什么正确

请按以下格式回复：
判定：正确/错误
解析：（详细解析内容）"""

    try:
        client, model = get_client(user_settings)
        response = client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": "你是一个专业的阅卷老师，负责批改学生的答案并给出详细解析。"},
                {"role": "user", "content": prompt}
            ],
            temperature=0.3,
            max_tokens=1024
        )
        return response.choices[0].message.content.strip()
    except Exception as e:
        return f"AI批改服务暂时不可用: {str(e)}"


def ai_explain_question(question_text, options=None, user_settings=None):
    """AI解析题目"""
    context = f"题目：{question_text}\n"
    if options:
        context += f"选项：{', '.join(options)}\n"

    prompt = f"""{context}

请对这道题进行详细解析：
1. 分析这道题考查的知识点
2. 给出解题思路
3. 说明正确答案及原因
4. 如果有易错点，请指出"""

    try:
        client, model = get_client(user_settings)
        response = client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": "你是一个专业的学科老师，擅长解析各类题目并帮助学生理解知识点。"},
                {"role": "user", "content": prompt}
            ],
            temperature=0.3,
            max_tokens=1024
        )
        return response.choices[0].message.content.strip()
    except Exception as e:
        return f"AI解析服务暂时不可用: {str(e)}"


def ai_chat(message, history=None, user_settings=None):
    """AI自由对话"""
    messages = [{"role": "system", "content": "你是一个知识渊博的学习助手，可以回答各类学科问题，帮助学生理解知识点。回复要清晰、有条理。"}]
    if history:
        for h in history:
            messages.append({"role": h["role"], "content": h["content"]})
    messages.append({"role": "user", "content": message})

    try:
        client, model = get_client(user_settings)
        response = client.chat.completions.create(
            model=model,
            messages=messages,
            temperature=0.5,
            max_tokens=2048
        )
        return response.choices[0].message.content.strip()
    except Exception as e:
        return f"AI服务暂时不可用: {str(e)}"
