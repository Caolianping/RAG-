/**
 * 本地离线 RAG 知识库 - 前端交互逻辑
 * 支持多模型切换、在线API配置、多轮对话、文档搜索
 */

// ==================== 全局状态 ====================
let isSending = false;
let currentModelId = null;
let modelPanelOpen = false;
let sessionId = 'session_' + Date.now() + '_' + Math.random().toString(36).slice(2, 8);
let allDocItems = [];  // 缓存文档列表用于搜索过滤

// ==================== Tab 切换 ====================
function switchTab(tabName) {
    document.querySelectorAll('.nav-btn').forEach(btn => {
        btn.classList.toggle('active', btn.dataset.tab === tabName);
    });
    document.querySelectorAll('.tab-panel').forEach(panel => {
        panel.classList.toggle('active', panel.id === `tab-${tabName}`);
    });
    if (tabName === 'docs') {
        loadDocList();
        loadStats();
    }
}

// ==================== 主题切换 ====================
function toggleTheme() {
    document.body.classList.toggle('light-theme');
    const isLight = document.body.classList.contains('light-theme');
    localStorage.setItem('theme', isLight ? 'light' : 'dark');
    updateThemeBtn();
}

function updateThemeBtn() {
    const btn = document.querySelector('.theme-btn');
    if (!btn) return;
    const isLight = document.body.classList.contains('light-theme');
    btn.textContent = isLight ? '🌙 暗色主题' : '☀️ 亮色主题';
}

(function loadTheme() {
    if (localStorage.getItem('theme') === 'light') {
        document.body.classList.add('light-theme');
    }
    // 延迟更新按钮文字
    setTimeout(updateThemeBtn, 0);
})();

// ==================== 模型管理 ====================

async function loadModels() {
    try {
        const res = await fetch('/api/models/list');
        const data = await res.json();

        if (!data.success) {
            console.error('加载模型列表失败:', data);
            return;
        }

        currentModelId = data.current_model_id;
        renderModelList(data.models);
        updateCurrentModelDisplay(data.models);
    } catch (err) {
        console.error('加载模型列表失败:', err);
    }
}

function renderModelList(models) {
    const container = document.getElementById('modelList');
    if (!container) return;

    let html = '';

    const localModels = models.filter(m => m.type === 'local');
    const onlineModels = models.filter(m => m.type === 'online');

    if (localModels.length > 0) {
        html += '<div class="model-group-label">📁 本地离线模型</div>';
        localModels.forEach(m => {
            const isActive = m.id === currentModelId;
            const isAvailable = m.available;
            html += `
                <div class="model-item ${isActive ? 'active' : ''} ${!isAvailable ? 'disabled' : ''}"
                     id="model-item-${m.id}"
                     onclick="${isAvailable ? `selectModel('${m.id}')` : ''}"
                     title="${!isAvailable ? '模型文件不存在，请下载后放入 models/llm/ 目录' : m.desc || ''}">
                    <div class="model-item-icon">${isActive ? '✅' : '🔲'}</div>
                    <div class="model-item-info">
                        <div class="model-item-name">${escapeHtml(m.name)}</div>
                        <div class="model-item-desc">${isAvailable ? (m.desc || '本地 GGUF 模型') : '⚠️ 需下载模型文件到 models/llm/'}</div>
                    </div>
                    ${!isAvailable ? '<span class="model-status-badge error">需下载</span>' : ''}
                </div>
            `;
        });
    }

    if (onlineModels.length > 0) {
        html += '<div class="model-group-label">🌐 在线 API 模型</div>';
        onlineModels.forEach(m => {
            const isActive = m.id === currentModelId;
            html += `
                <div class="model-item ${isActive ? 'active' : ''}"
                     id="model-item-${m.id}"
                     onclick="selectModel('${m.id}')"
                     title="${m.desc || ''}">
                    <div class="model-item-icon">${isActive ? '✅' : '🔲'}</div>
                    <div class="model-item-info">
                        <div class="model-item-name">${escapeHtml(m.name)}</div>
                        <div class="model-item-desc">${m.desc || '在线 API'}</div>
                    </div>
                </div>
            `;
        });
    }

    if (models.length === 0) {
        html = '<div class="model-empty">暂无可用模型</div>';
    }

    container.innerHTML = html;
}

function updateCurrentModelDisplay(models) {
    const currentModel = models.find(m => m.id === currentModelId);
    const nameEl = document.getElementById('currentModelName');
    const badgeEl = document.getElementById('modelBadge');

    if (currentModel && nameEl) {
        nameEl.querySelector('.model-name').textContent = currentModel.name;
    }

    if (badgeEl) {
        if (currentModel) {
            const isOnline = currentModel.type === 'online';
            badgeEl.textContent = isOnline ? '🌐 在线' : '💻 本地';
            badgeEl.className = `model-badge ${isOnline ? 'online' : 'local'}`;
        }
    }

    // 更新欢迎消息中的模型名称
    const welcomeModelEl = document.getElementById('welcomeModelName');
    if (welcomeModelEl && currentModel) {
        welcomeModelEl.textContent = currentModel.name;
    }
}

function toggleModelPanel() {
    const panel = document.getElementById('modelPanel');
    modelPanelOpen = !modelPanelOpen;
    panel.classList.toggle('show', modelPanelOpen);
}

async function selectModel(modelId) {
    if (modelId === currentModelId) {
        toggleModelPanel();
        return;
    }

    // 显示加载状态
    const itemEl = document.getElementById(`model-item-${modelId}`);
    if (itemEl) {
        itemEl.classList.add('loading');
    }

    // 禁用所有模型项点击
    const allItems = document.querySelectorAll('.model-item');
    allItems.forEach(el => el.style.pointerEvents = 'none');

    addSystemMessage('⏳ 模型加载中，请稍候...');

    try {
        const res = await fetch('/api/models/switch', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ model_id: modelId })
        });

        const data = await res.json();

        if (data.success) {
            currentModelId = modelId;
            addSystemMessage(`✅ ${data.message}`);
            loadModels();
        } else {
            addSystemMessage(`❌ 切换失败: ${data.detail || '未知错误'}`);
        }
    } catch (err) {
        addSystemMessage(`❌ 切换失败: ${err.message}`);
    } finally {
        // 恢复点击
        allItems.forEach(el => el.style.pointerEvents = '');
        if (itemEl) {
            itemEl.classList.remove('loading');
        }
    }

    toggleModelPanel();
}

function addSystemMessage(text) {
    const container = document.getElementById('chatMessages');
    const div = document.createElement('div');
    div.className = 'message system-message';
    div.innerHTML = `<div class="message-content system">${escapeHtml(text)}</div>`;
    container.appendChild(div);
    scrollToBottom();
}

// ==================== 设置弹窗 ====================

function openSettings() {
    document.getElementById('settingsModal').classList.add('show');
    toggleModelPanel();
}

function closeSettings() {
    document.getElementById('settingsModal').classList.remove('show');
}

async function saveOnlineConfig() {
    const apiKey = document.getElementById('apiKey').value.trim();
    const baseUrl = document.getElementById('baseUrl').value.trim();
    const modelName = document.getElementById('modelName').value.trim();

    if (!apiKey) { alert('请输入 API Key'); return; }
    if (!baseUrl) { alert('请输入 API 地址'); return; }
    if (!modelName) { alert('请输入模型名称'); return; }

    const config = {
        api_key: apiKey,
        base_url: baseUrl,
        model_name: modelName,
    };

    const apiKey2 = document.getElementById('apiKey2').value.trim();
    const baseUrl2 = document.getElementById('baseUrl2').value.trim();
    const modelName2 = document.getElementById('modelName2').value.trim();

    if (apiKey2) config.api_key_2 = apiKey2;
    if (baseUrl2) config.base_url_2 = baseUrl2;
    if (modelName2) config.model_name_2 = modelName2;

    try {
        const res = await fetch('/api/models/online-config', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(config)
        });

        const data = await res.json();

        if (data.success) {
            alert('✅ 配置已保存！\n\n请在模型列表中选择在线模型使用。');
            closeSettings();
            loadModels();
        } else {
            alert('❌ 保存失败: ' + (data.detail || '未知错误'));
        }
    } catch (err) {
        alert('❌ 保存失败: ' + err.message);
    }
}

// 点击外部关闭面板
document.addEventListener('click', function(e) {
    const panel = document.getElementById('modelPanel');
    const selector = document.querySelector('.model-selector');

    if (modelPanelOpen && !selector.contains(e.target)) {
        modelPanelOpen = false;
        panel.classList.remove('show');
    }
});

// ==================== 对话功能 ====================

function sendMessage() {
    const input = document.getElementById('chatInput');
    const question = input.value.trim();
    if (!question || isSending) return;

    addMessage('user', question);
    input.value = '';

    isSending = true;
    const sendBtn = document.querySelector('.send-btn');
    sendBtn.disabled = true;
    sendBtn.textContent = '思考中...';

    const aiMsgEl = addMessage('ai', '<span class="loading-dots">思考中</span>', true);
    const contentEl = aiMsgEl.querySelector('.message-content');

    fetch('/api/chat', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ question, stream: true, session_id: sessionId }),
    })
    .then(response => {
        const reader = response.body.getReader();
        const decoder = new TextDecoder();
        let fullAnswer = '';
        let sources = [];

        function read() {
            reader.read().then(({ done, value }) => {
                if (done) {
                    finishMessage(contentEl, fullAnswer, sources);
                    isSending = false;
                    sendBtn.disabled = false;
                    sendBtn.textContent = '发送 ➤';
                    return;
                }

                const text = decoder.decode(value);
                const lines = text.split('\n');

                for (const line of lines) {
                    if (!line.startsWith('data: ')) continue;
                    const data = line.slice(6).trim();
                    if (data === '[DONE]') continue;

                    try {
                        const parsed = JSON.parse(data);
                        if (parsed.type === 'token') {
                            fullAnswer += parsed.data;
                            contentEl.innerHTML = formatAnswer(fullAnswer);
                            scrollToBottom();
                        } else if (parsed.type === 'source') {
                            sources = parsed.data;
                        } else if (parsed.type === 'error') {
                            contentEl.innerHTML = `<p style="color: var(--accent)">❌ ${parsed.data}</p>`;
                        }
                    } catch (e) {
                        // 忽略解析错误
                    }
                }

                read();
            });
        }

        read();
    })
    .catch(err => {
        contentEl.innerHTML = `<p style="color: var(--accent)">❌ 请求失败: ${err.message}</p>`;
        isSending = false;
        sendBtn.disabled = false;
        sendBtn.textContent = '发送 ➤';
    });
}

function addMessage(role, content, raw = false) {
    const container = document.getElementById('chatMessages');
    const div = document.createElement('div');
    div.className = `message ${role === 'user' ? 'user-message' : 'ai-message'}`;

    const avatar = role === 'user' ? '👤' : '🤖';
    div.innerHTML = `
        <div class="message-avatar">${avatar}</div>
        <div class="message-content">${raw ? content : `<p>${escapeHtml(content)}</p>`}</div>
    `;

    container.appendChild(div);
    scrollToBottom();
    return div;
}

function finishMessage(contentEl, answer, sources) {
    let html = formatAnswer(answer);

    if (sources && sources.length > 0) {
        html += '<div class="sources-info">📎 引用来源：';
        sources.forEach(s => {
            const pageInfo = s.page ? ` 第${s.page}页` : '';
            html += `<span>${s.filename}${pageInfo}</span>`;
        });
        html += '</div>';
    }

    contentEl.innerHTML = html;
    scrollToBottom();
}

// ==================== Markdown 渲染增强 ====================
function formatAnswer(text) {
    let html = escapeHtml(text);

    // 代码块 (```language\n...\n```)
    html = html.replace(/```(\w*)\n([\s\S]*?)```/g, function(match, lang, code) {
        const langLabel = lang ? `<span class="code-lang">${lang}</span>` : '';
        return `<pre>${langLabel}<code>${code.trim()}</code></pre>`;
    });

    // 行内代码 (`code`)
    html = html.replace(/`([^`]+)`/g, '<code>$1</code>');

    // 表格 (简单支持)
    html = html.replace(/\|(.+)\|\n\|[-| ]+\|\n((?:\|.+\|\n?)+)/g, function(match, header, body) {
        let table = '<table><thead><tr>';
        header.split('|').filter(c => c.trim()).forEach(cell => {
            table += `<th>${cell.trim()}</th>`;
        });
        table += '</tr></thead><tbody>';
        body.trim().split('\n').forEach(row => {
            table += '<tr>';
            row.split('|').filter(c => c.trim()).forEach(cell => {
                table += `<td>${cell.trim()}</td>`;
            });
            table += '</tr>';
        });
        table += '</tbody></table>';
        return table;
    });

    // 引用块
    html = html.replace(/^&gt; (.+)$/gm, '<blockquote>$1</blockquote>');

    // 粗体
    html = html.replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>');

    // 无序列表 (- 或 *)
    html = html.replace(/^[*-] (.+)$/gm, '<li>$1</li>');
    html = html.replace(/(<li>.*<\/li>\n?)+/g, '<ul>$&</ul>');

    // 有序列表
    html = html.replace(/^\d+\.\s+(.+)$/gm, '<li>$1</li>');

    // 换行
    html = html.replace(/\n/g, '<br>');

    // 清理多余的 <br> 在标签前后
    html = html.replace(/<br>(<\/?(?:ul|ol|li|pre|table|thead|tbody|tr|th|td|blockquote))/g, '$1');
    html = html.replace(/(<\/(?:ul|ol|li|pre|table|thead|tbody|tr|th|td|blockquote)>)<br>/g, '$1');

    return `<p>${html}</p>`;
}

function escapeHtml(text) {
    const div = document.createElement('div');
    div.textContent = text;
    return div.innerHTML;
}

function scrollToBottom() {
    const container = document.getElementById('chatMessages');
    container.scrollTop = container.scrollHeight;
}

function clearChat() {
    const container = document.getElementById('chatMessages');
    // 获取当前模型名称
    const modelNameEl = document.getElementById('welcomeModelName');
    const modelName = modelNameEl ? modelNameEl.textContent : '本地模型';
    container.innerHTML = `
        <div class="message ai-message">
            <div class="message-avatar">🤖</div>
            <div class="message-content">
                <p>你好！我是本地离线知识库问答助手。现在是离线模式的<strong>${escapeHtml(modelName)}</strong>，若想用联网的模型，请手动切换。</p>
                <p>请先在「文档管理」中上传知识文档，然后在这里向我提问。</p>
            </div>
        </div>
    `;

    // 同时清除后端对话历史
    fetch(`/api/chat/clear-history?session_id=${encodeURIComponent(sessionId)}`, {
        method: 'POST',
    }).catch(() => {});

    // 生成新的 session ID
    sessionId = 'session_' + Date.now() + '_' + Math.random().toString(36).slice(2, 8);
}

// ==================== 文档管理 ====================

// 加载统计信息
function loadStats() {
    fetch('/api/docs/stats')
        .then(res => res.json())
        .then(data => {
            if (data.success) {
                document.getElementById('statFiles').textContent = data.total_files;
                document.getElementById('statChunks').textContent = data.total_chunks;
            }
        })
        .catch(() => {});
}

function loadDocList() {
    fetch('/api/docs/list')
        .then(res => res.json())
        .then(data => {
            const container = document.getElementById('docList');
            if (!data.success || !data.items || data.items.length === 0) {
                container.innerHTML = '<p class="empty-hint">暂无已入库文档，请上传文档</p>';
                allDocItems = [];
                return;
            }

            allDocItems = data.items;
            renderDocList(allDocItems, data);

            // 加载统计
            loadStats();
        })
        .catch(err => {
            document.getElementById('docList').innerHTML = `<p class="empty-hint">加载失败: ${err.message}</p>`;
        });
}

function renderDocList(items, data) {
    const container = document.getElementById('docList');
    if (!items || items.length === 0) {
        container.innerHTML = '<p class="empty-hint">没有匹配的文档</p>';
        return;
    }

    let html = '';
    items.forEach(doc => {
        const preview = doc.preview || '';
        html += `
            <div class="doc-item">
                <div class="doc-info">
                    <div class="doc-name">📄 ${escapeHtml(doc.filename)}</div>
                    <div class="doc-meta">${doc.chunk_count} 个文本块</div>
                    ${preview ? `<div class="doc-preview">${escapeHtml(preview)}</div>` : ''}
                </div>
                <div class="doc-actions">
                    <button class="preview-btn" onclick="previewDoc('${escapeHtml(doc.filename)}')">预览</button>
                    <button class="delete-btn" onclick="deleteDoc('${escapeHtml(doc.filename)}')">删除</button>
                </div>
            </div>
        `;
    });

    if (data && data.total_files > data.page_size) {
        html += `<div class="pagination">`;
        const totalPages = Math.ceil(data.total_files / data.page_size);
        for (let i = 1; i <= totalPages; i++) {
            html += `<button class="page-btn ${i === data.page ? 'active' : ''}" onclick="loadDocListPage(${i})">${i}</button>`;
        }
        html += `</div>`;
    }

    container.innerHTML = html;
}

// 文档搜索过滤
function filterDocList() {
    const keyword = document.getElementById('docSearchInput').value.trim().toLowerCase();
    if (!keyword) {
        renderDocList(allDocItems);
        return;
    }
    const filtered = allDocItems.filter(doc =>
        doc.filename.toLowerCase().includes(keyword)
    );
    renderDocList(filtered);
}

function loadDocListPage(page) {
    fetch(`/api/docs/list?page=${page}`)
        .then(res => res.json())
        .then(data => {
            allDocItems = data.items || [];
            renderDocList(allDocItems, data);
        });
}

function deleteDoc(filename) {
    if (!confirm(`确定删除文档 "${filename}" 吗？`)) return;

    fetch(`/api/docs/${encodeURIComponent(filename)}`, { method: 'DELETE' })
        .then(res => res.json())
        .then(data => {
            if (data.success) {
                loadDocList();
            } else {
                alert('删除失败: ' + (data.message || '未知错误'));
            }
        })
        .catch(err => alert('删除失败: ' + err.message));
}

// ==================== 文件上传（含去重） ====================

let pendingFile = null;  // 待上传的文件（用于重复确认）

function handleFileSelect(input) {
    const file = input.files[0];
    if (file) uploadFile(file);
    input.value = '';
}

function uploadFile(file, overwrite = false) {
    const formData = new FormData();
    formData.append('file', file);

    const uploadBtn = document.querySelector('.upload-btn');
    uploadBtn.textContent = '上传中...';
    uploadBtn.disabled = true;

    let url = '/api/docs/upload';
    if (overwrite) url += '?overwrite=true';

    fetch(url, {
        method: 'POST',
        body: formData,
    })
    .then(res => res.json())
    .then(data => {
        if (data.success) {
            addSystemMessage(`✅ ${data.message}（${data.chunks} 个文本块）`);
            loadDocList();
            loadStats();
        } else if (data.duplicate) {
            // 显示重复确认提示
            showDuplicateToast(file, data.filename);
        } else {
            alert('❌ 上传失败: ' + (data.detail || data.message || '未知错误'));
        }
    })
    .catch(err => alert('❌ 上传失败: ' + err.message))
    .finally(() => {
        uploadBtn.textContent = '选择文件上传';
        uploadBtn.disabled = false;
    });
}

function showDuplicateToast(file, filename) {
    // 移除已有的 toast
    const existing = document.querySelector('.duplicate-toast');
    if (existing) existing.remove();

    const toast = document.createElement('div');
    toast.className = 'duplicate-toast';
    toast.innerHTML = `
        <div class="toast-title">⚠️ 文档已存在</div>
        <div class="toast-desc">"${filename}" 已在知识库中，是否覆盖？</div>
        <div class="toast-actions">
            <button class="toast-btn toast-btn-cancel" onclick="this.closest('.duplicate-toast').remove()">取消</button>
            <button class="toast-btn toast-btn-overwrite" onclick="confirmOverwrite('${escapeHtml(filename)}')">覆盖上传</button>
        </div>
    `;
    document.body.appendChild(toast);

    // 5秒后自动消失
    setTimeout(() => {
        if (toast.parentNode) toast.remove();
    }, 8000);
}

function confirmOverwrite(filename) {
    // 移除 toast
    const toast = document.querySelector('.duplicate-toast');
    if (toast) toast.remove();

    // 重新上传，带 overwrite 参数
    // 通过重新触发文件选择来获取文件，或者使用缓存的 pendingFile
    // 这里我们需要重新获取文件，因为 file 对象可能已经过期
    // 最简单的方式是让用户重新选择
    const fileInput = document.getElementById('fileInput');
    if (fileInput.files[0]) {
        uploadFile(fileInput.files[0], true);
    } else {
        alert('请重新选择文件上传');
    }
}

// ==================== 重置确认弹窗 ====================

function showResetConfirm() {
    document.getElementById('resetConfirmModal').classList.add('show');
    // 加载当前文档数量
    fetch('/api/docs/stats')
        .then(res => res.json())
        .then(data => {
            if (data.success) {
                document.getElementById('resetConfirmDesc').textContent =
                    `当前知识库包含 ${data.total_files} 个文档、${data.total_chunks} 个文本块。重置后全部清除，无法恢复。`;
            }
        })
        .catch(() => {});
}

function closeResetConfirm() {
    document.getElementById('resetConfirmModal').classList.remove('show');
}

function confirmReset() {
    closeResetConfirm();
    fetch('/api/docs/reset', { method: 'POST' })
        .then(res => res.json())
        .then(data => {
            if (data.success) {
                addSystemMessage('✅ 向量库已重置');
                loadDocList();
                loadStats();
            } else {
                alert('重置失败: ' + (data.message || '未知错误'));
            }
        })
        .catch(err => alert('重置失败: ' + err.message));
}

// ==================== 导出对话记录 ====================
function exportChat() {
    const messages = document.querySelectorAll('.chat-messages .message');
    if (messages.length <= 1) {
        alert('暂无对话记录可导出');
        return;
    }

    let md = `# RAG 知识库对话记录\n\n导出时间: ${new Date().toLocaleString()}\n\n---\n\n`;

    messages.forEach(msg => {
        if (msg.classList.contains('system-message')) return;

        const isUser = msg.classList.contains('user-message');
        const content = msg.querySelector('.message-content');
        if (!content) return;

        const text = content.innerText.trim();
        if (!text) return;

        if (isUser) {
            md += `## 👤 用户\n\n${text}\n\n`;
        } else {
            // 去掉引用来源行
            const lines = text.split('\n').filter(l => !l.startsWith('📎 引用来源'));
            md += `## 🤖 助手\n\n${lines.join('\n').trim()}\n\n`;
        }
        md += `---\n\n`;
    });

    // 创建下载
    const blob = new Blob([md], { type: 'text/markdown;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `对话记录_${new Date().toISOString().slice(0, 10)}.md`;
    a.click();
    URL.revokeObjectURL(url);
}

// ==================== 文档预览 ====================
function previewDoc(filename) {
    document.getElementById('previewModal').classList.add('show');
    document.getElementById('previewTitle').textContent = `📄 ${filename}`;
    document.getElementById('previewBody').innerHTML = '<p class="empty-hint">加载中...</p>';

    fetch(`/api/docs/preview/${encodeURIComponent(filename)}`)
        .then(res => res.json())
        .then(data => {
            if (!data.success) {
                document.getElementById('previewBody').innerHTML =
                    `<p class="empty-hint">${data.message || '加载失败'}</p>`;
                return;
            }

            let html = `<div class="preview-meta">共 ${data.total_chunks} 个文本块</div>`;
            data.chunks.forEach(chunk => {
                const pageLabel = chunk.page ? ` (第${chunk.page}页)` : '';
                html += `
                    <div class="preview-chunk">
                        <div class="preview-chunk-header">文本块 ${chunk.index}${pageLabel}</div>
                        <div class="preview-chunk-content">${escapeHtml(chunk.content)}</div>
                    </div>
                `;
            });
            document.getElementById('previewBody').innerHTML = html;
        })
        .catch(err => {
            document.getElementById('previewBody').innerHTML =
                `<p class="empty-hint">加载失败: ${err.message}</p>`;
        });
}

function closePreview() {
    document.getElementById('previewModal').classList.remove('show');
}

// ==================== 移动端侧边栏 ====================
function toggleSidebar() {
    const sidebar = document.getElementById('sidebar');
    const btn = document.getElementById('mobileMenuBtn');
    sidebar.classList.toggle('show');
    btn.textContent = sidebar.classList.contains('show') ? '✕' : '☰';
}

// 点击主内容区关闭侧边栏（移动端）
document.addEventListener('click', function(e) {
    const sidebar = document.getElementById('sidebar');
    const btn = document.getElementById('mobileMenuBtn');
    if (window.innerWidth <= 768 && sidebar.classList.contains('show')) {
        if (!sidebar.contains(e.target) && e.target !== btn) {
            sidebar.classList.remove('show');
            btn.textContent = '☰';
        }
    }
});

// ==================== 拖拽上传 ====================
(function initDragDrop() {
    const area = document.getElementById('uploadArea');
    if (!area) return;

    ['dragenter', 'dragover'].forEach(evt => {
        area.addEventListener(evt, e => {
            e.preventDefault();
            area.classList.add('drag-over');
        });
    });

    ['dragleave', 'drop'].forEach(evt => {
        area.addEventListener(evt, e => {
            e.preventDefault();
            area.classList.remove('drag-over');
        });
    });

    area.addEventListener('drop', e => {
        const file = e.dataTransfer.files[0];
        if (file) uploadFile(file);
    });
})();

// ==================== 初始化 ====================
document.addEventListener('DOMContentLoaded', function() {
    loadModels();
});
