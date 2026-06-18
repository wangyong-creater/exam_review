// 统计数据
let totalAnswered = 0;
let correctCount = 0;
let wrongCount = 0;

function updateScore() {
    const el = document.getElementById('progressCount');
    if (el) el.textContent = totalAnswered;
    const ce = document.getElementById('correctCount');
    if (ce) ce.textContent = correctCount;
    const we = document.getElementById('wrongCount');
    if (we) we.textContent = wrongCount;
}

// 获取用户本地存储的AI设置
function getAiSettings() {
    return JSON.parse(localStorage.getItem('ai_settings') || '{}');
}

// 选择题 & 判断题 - 点击选项（自由切换，不锁定）
function selectOption(btn, questionId) {
    const card = document.getElementById('question-' + questionId);
    const buttons = card.querySelectorAll('.option-btn');

    // 如果已经确认提交过则忽略
    if (card.classList.contains('submitted')) return;

    // 标记选中（可自由切换）
    buttons.forEach(b => b.classList.remove('selected'));
    btn.classList.add('selected');
}

// 确认提交选择题/判断题答案
function confirmOption(questionId) {
    const card = document.getElementById('question-' + questionId);
    if (card.classList.contains('submitted')) return;

    const selected = card.querySelector('.option-btn.selected');
    if (!selected) {
        alert('请先选择一个选项');
        return;
    }

    // 标记为已提交，锁定选项
    card.classList.add('submitted');
    const buttons = card.querySelectorAll('.option-btn');
    buttons.forEach(b => b.classList.add('disabled'));

    // 获取答案信息
    const userAnswer = selected.getAttribute('data-value');
    const correctAnswer = card.getAttribute('data-answer');

    // 判断对错
    let isCorrect = false;
    if (correctAnswer) {
        isCorrect = userAnswer.toUpperCase() === correctAnswer.toUpperCase();
    }

    // 显示结果
    if (correctAnswer) {
        if (isCorrect) {
            selected.classList.add('correct');
        } else {
            selected.classList.add('wrong');
            buttons.forEach(b => {
                if (b.getAttribute('data-value').toUpperCase() === correctAnswer.toUpperCase()) {
                    b.classList.add('correct');
                }
            });
        }
        showResult(questionId, isCorrect, correctAnswer);
    } else {
        showResult(questionId, null, '未提供标准答案，请使用AI批改');
    }

    // 显示AI操作按钮
    document.getElementById('aiActions-' + questionId).style.display = 'flex';

    // 保存用户答案到后端
    fetch('/api/check_answer', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
            question_id: questionId,
            user_answer: userAnswer,
            correct_answer: correctAnswer,
            ai_settings: getAiSettings()
        })
    });

    // 更新统计
    totalAnswered++;
    if (correctAnswer) {
        if (isCorrect) correctCount++;
        else wrongCount++;
    }
    updateScore();
}

// 填空题提交
function submitFill(questionId) {
    const card = document.getElementById('question-' + questionId);
    const input = document.getElementById('fill-' + questionId);
    const userAnswer = input.value.trim();

    if (!userAnswer) {
        input.style.borderColor = '#ea4335';
        input.setAttribute('placeholder', '请输入答案后再提交');
        return;
    }

    const correctAnswer = card.getAttribute('data-answer');
    const submitBtn = card.querySelector('.submit-fill-btn');

    // 禁用输入
    input.disabled = true;
    submitBtn.disabled = true;

    // 判断对错
    let isCorrect = false;
    if (correctAnswer) {
        // 填空题模糊匹配：去除空格后比较
        const normalizedUser = userAnswer.replace(/\s+/g, '').toLowerCase();
        const normalizedCorrect = correctAnswer.replace(/\s+/g, '').toLowerCase();
        isCorrect = normalizedUser === normalizedCorrect;

        if (isCorrect) {
            input.style.borderColor = '#34a853';
            input.style.background = '#e6f4ea';
        } else {
            input.style.borderColor = '#ea4335';
            input.style.background = '#fce8e6';
        }
        showResult(questionId, isCorrect, correctAnswer);
    } else {
        showResult(questionId, null, '未提供标准答案，请使用AI批改');
    }

    // 显示AI操作按钮
    document.getElementById('aiActions-' + questionId).style.display = 'flex';

    // 保存
    fetch('/api/check_answer', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
            question_id: questionId,
            user_answer: userAnswer,
            correct_answer: correctAnswer,
            ai_settings: getAiSettings()
        })
    });

    // 更新统计
    totalAnswered++;
    if (correctAnswer) {
        if (isCorrect) correctCount++;
        else wrongCount++;
    }
    updateScore();
}

// 显示结果
function showResult(questionId, isCorrect, correctAnswer) {
    const resultArea = document.getElementById('result-' + questionId);
    const badge = document.getElementById('resultBadge-' + questionId);
    const info = document.getElementById('answerInfo-' + questionId);

    resultArea.style.display = 'block';

    if (isCorrect === true) {
        badge.textContent = '✓ 回答正确';
        badge.className = 'result-badge correct';
    } else if (isCorrect === false) {
        badge.textContent = '✗ 回答错误';
        badge.className = 'result-badge wrong';
        info.textContent = '正确答案: ' + correctAnswer;
    } else {
        badge.textContent = '已提交';
        badge.className = 'result-badge';
        info.textContent = correctAnswer;
    }
}

// 获取用户对某题的答案
function getUserAnswer(questionId) {
    const card = document.getElementById('question-' + questionId);
    const type = card.getAttribute('data-type');

    if (type === 'fill') {
        return document.getElementById('fill-' + questionId).value.trim();
    } else {
        const selected = card.querySelector('.option-btn.selected');
        return selected ? selected.getAttribute('data-value') : '';
    }
}

// 获取题目信息
function getQuestionInfo(questionId) {
    const card = document.getElementById('question-' + questionId);
    const questionText = card.querySelector('.question-text').textContent.trim();
    const questionType = card.getAttribute('data-type');
    const correctAnswer = card.getAttribute('data-answer');
    const optionBtns = card.querySelectorAll('.option-btn');
    const options = [];
    optionBtns.forEach(btn => {
        options.push(btn.textContent.trim());
    });
    return { questionText, questionType, correctAnswer, options };
}

// AI批改
function aiGrade(questionId) {
    const userAnswer = getUserAnswer(questionId);
    if (!userAnswer) {
        alert('请先作答再请求AI批改');
        return;
    }

    const settings = getAiSettings();

    const info = getQuestionInfo(questionId);
    const responseDiv = document.getElementById('aiResponse-' + questionId);
    const contentDiv = document.getElementById('aiContent-' + questionId);

    responseDiv.style.display = 'block';
    contentDiv.innerHTML = '<span class="loading"></span> AI正在批改中...';

    fetch('/api/ai_grade', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
            question_id: questionId,
            question_text: info.questionText,
            question_type: info.questionType,
            correct_answer: info.correctAnswer,
            user_answer: userAnswer,
            options: info.options.length > 0 ? info.options : null,
            ai_settings: settings
        })
    })
    .then(res => res.json())
    .then(data => {
        contentDiv.textContent = data.analysis;
        if (data.cached) {
            contentDiv.textContent += '\n\n(已缓存的回复)';
        }
    })
    .catch(err => {
        contentDiv.textContent = 'AI批改请求失败: ' + err.message;
    });
}

// AI解析
function aiExplain(questionId) {
    const settings = getAiSettings();

    const info = getQuestionInfo(questionId);
    const responseDiv = document.getElementById('aiResponse-' + questionId);
    const contentDiv = document.getElementById('aiContent-' + questionId);

    responseDiv.style.display = 'block';
    contentDiv.innerHTML = '<span class="loading"></span> AI正在解析中...';

    fetch('/api/ai_explain', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
            question_id: questionId,
            question_text: info.questionText,
            options: info.options.length > 0 ? info.options : null,
            ai_settings: settings
        })
    })
    .then(res => res.json())
    .then(data => {
        contentDiv.textContent = data.analysis;
        if (data.cached) {
            contentDiv.textContent += '\n\n(已缓存的回复)';
        }
    })
    .catch(err => {
        contentDiv.textContent = 'AI解析请求失败: ' + err.message;
    });
}

// 收藏切换
function toggleFav(questionId, btn) {
    fetch('/api/toggle_favorite', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ question_id: questionId, ai_settings: getAiSettings() })
    })
    .then(res => res.json())
    .then(data => {
        if (data.is_favorite) {
            btn.classList.add('fav-active');
            btn.title = '取消收藏';
        } else {
            btn.classList.remove('fav-active');
            btn.title = '收藏';
        }
    })
    .catch(err => {
        console.error('收藏操作失败:', err);
    });
}
