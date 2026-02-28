/* ═══════════════════════════════════════════════════════════════════
   Multi-Agent Debate System — Frontend Logic
   ═══════════════════════════════════════════════════════════════════ */

const API_BASE = '';  // Same origin

// ── State ───────────────────────────────────────────────────────────

let currentSessionId = null;
let isWaiting = false;

// ── DOM Elements ────────────────────────────────────────────────────

const sidebar = document.getElementById('sidebar');
const sidebarOverlay = document.getElementById('sidebarOverlay');
const menuBtn = document.getElementById('menuBtn');
const newChatBtn = document.getElementById('newChatBtn');
const sessionsList = document.getElementById('sessionsList');
const messagesContainer = document.getElementById('messagesContainer');
const messagesEl = document.getElementById('messages');
const welcomeScreen = document.getElementById('welcomeScreen');
const inputForm = document.getElementById('inputForm');
const questionInput = document.getElementById('questionInput');
const sendBtn = document.getElementById('sendBtn');
const headerStatus = document.getElementById('headerStatus');

// ── Initialize ──────────────────────────────────────────────────────

document.addEventListener('DOMContentLoaded', () => {
    loadSessions();
    setupEventListeners();
    autoResizeTextarea();
});

function setupEventListeners() {
    // Sidebar toggle
    menuBtn.addEventListener('click', () => {
        sidebar.classList.toggle('open');
    });
    sidebarOverlay.addEventListener('click', () => {
        sidebar.classList.remove('open');
    });

    // New chat
    newChatBtn.addEventListener('click', startNewChat);

    // Form submit
    inputForm.addEventListener('submit', handleSubmit);

    // Textarea keyboard
    questionInput.addEventListener('keydown', (e) => {
        if (e.key === 'Enter' && !e.shiftKey) {
            e.preventDefault();
            inputForm.dispatchEvent(new Event('submit'));
        }
    });

    // Auto-resize textarea
    questionInput.addEventListener('input', autoResizeTextarea);
}

function autoResizeTextarea() {
    questionInput.style.height = 'auto';
    questionInput.style.height = Math.min(questionInput.scrollHeight, 200) + 'px';
}

// ═══════════════════════════════════════════════════════════════════
// SESSIONS
// ═══════════════════════════════════════════════════════════════════

async function loadSessions() {
    try {
        const res = await fetch(`${API_BASE}/sessions`);
        if (!res.ok) throw new Error('Failed to load sessions');
        const sessions = await res.json();
        renderSessions(sessions);
    } catch (err) {
        console.error('Load sessions error:', err);
        sessionsList.innerHTML = '<div class="sessions-empty">Could not load sessions</div>';
    }
}

function renderSessions(sessions) {
    if (!sessions || sessions.length === 0) {
        sessionsList.innerHTML = '<div class="sessions-empty">No conversations yet.<br>Start chatting!</div>';
        return;
    }

    sessionsList.innerHTML = sessions.map(s => `
        <div class="session-item ${s.id === currentSessionId ? 'active' : ''}"
             data-id="${s.id}"
             onclick="switchSession('${s.id}')">
            <span class="session-title" title="${escapeHtml(s.title)}">${escapeHtml(s.title)}</span>
            <button class="session-delete" onclick="event.stopPropagation(); deleteSession('${s.id}')" title="Delete">
                <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                    <path d="M3 6h18M8 6V4a2 2 0 012-2h4a2 2 0 012 2v2M19 6l-1 14a2 2 0 01-2 2H8a2 2 0 01-2-2L5 6"/>
                </svg>
            </button>
        </div>
    `).join('');
}

function startNewChat() {
    currentSessionId = null;
    clearMessages();
    showWelcome(true);
    loadSessions();
    questionInput.focus();
    sidebar.classList.remove('open');
}

async function switchSession(sessionId) {
    currentSessionId = sessionId;
    sidebar.classList.remove('open');
    showWelcome(false);
    clearMessages();
    loadSessions();

    try {
        const res = await fetch(`${API_BASE}/history/${sessionId}`);
        if (!res.ok) throw new Error('Failed to load history');
        const history = await res.json();
        renderHistory(history);
    } catch (err) {
        console.error('Load history error:', err);
        appendSystemMessage('Failed to load conversation history.');
    }
}

async function deleteSession(sessionId) {
    if (!confirm('Delete this conversation?')) return;

    try {
        await fetch(`${API_BASE}/sessions/${sessionId}`, { method: 'DELETE' });
        if (sessionId === currentSessionId) {
            startNewChat();
        } else {
            loadSessions();
        }
    } catch (err) {
        console.error('Delete session error:', err);
    }
}

// ═══════════════════════════════════════════════════════════════════
// MESSAGES
// ═══════════════════════════════════════════════════════════════════

function clearMessages() {
    messagesEl.innerHTML = '';
}

function showWelcome(show) {
    if (show) {
        if (!document.getElementById('welcomeScreen')) {
            messagesEl.innerHTML = `
                <div class="welcome" id="welcomeScreen">
                    <div class="welcome-icon">🧠</div>
                    <h2>Multi-Agent AI Debate System</h2>
                    <p>Ask any question and get a consensus answer from multiple AI agents debating each other.</p>
                    <div class="welcome-features">
                        <div class="feature-card">
                            <div class="feature-icon">⚡</div>
                            <h3>Multi-Agent Debate</h3>
                            <p>Gemini, ChatGPT & Claude debate your question across multiple rounds</p>
                        </div>
                        <div class="feature-card">
                            <div class="feature-icon">🔍</div>
                            <h3>Bug Checking</h3>
                            <p>Codex reviews code answers for bugs and security issues</p>
                        </div>
                        <div class="feature-card">
                            <div class="feature-icon">✅</div>
                            <h3>Consensus Answer</h3>
                            <p>A synthesized answer combining the best insights from all agents</p>
                        </div>
                    </div>
                </div>
            `;
        }
    } else {
        const ws = document.getElementById('welcomeScreen');
        if (ws) ws.remove();
    }
}

function renderHistory(history) {
    if (!history || history.length === 0) return;

    history.forEach(msg => {
        if (msg.role === 'user') {
            appendUserMessage(msg.content);
        } else if (msg.role === 'assistant') {
            appendAssistantMessage(msg.content, msg.metadata);
        }
    });

    scrollToBottom();
}

function appendUserMessage(content) {
    showWelcome(false);
    const msgEl = document.createElement('div');
    msgEl.className = 'message user';
    msgEl.innerHTML = `
        <div class="message-avatar">You</div>
        <div class="message-content">
            <div class="message-role">You</div>
            <div class="message-text">${escapeHtml(content)}</div>
        </div>
    `;
    messagesEl.appendChild(msgEl);
    scrollToBottom();
}

function appendAssistantMessage(content, debug) {
    const msgEl = document.createElement('div');
    msgEl.className = 'message assistant';

    let debugHtml = '';
    if (debug && typeof debug === 'object') {
        const items = [];
        if (debug.agents_used) {
            items.push(`<div class="debug-item"><span class="debug-label">Agents:</span> <span class="debug-value">${debug.agents_used.join(', ')}</span></div>`);
        }
        if (debug.rounds_run) {
            items.push(`<div class="debug-item"><span class="debug-label">Rounds:</span> <span class="debug-value">${debug.rounds_run}</span></div>`);
        }
        if (debug.bug_report) {
            const hasBugs = debug.bug_report.has_bugs;
            const bugClass = hasBugs ? 'bug-found' : 'no-bugs';
            const bugText = hasBugs ? `⚠ Bugs found (${debug.bug_report.severity || 'unknown'})` : '✓ No bugs';
            items.push(`<div class="debug-item"><span class="debug-label">Codex:</span> <span class="debug-value ${bugClass}">${bugText}</span></div>`);
        }
        if (items.length > 0) {
            debugHtml = `<div class="message-debug">${items.join('')}</div>`;
        }
    }

    msgEl.innerHTML = `
        <div class="message-avatar">🤖</div>
        <div class="message-content">
            <div class="message-role">Debate AI</div>
            <div class="message-text">${renderMarkdown(content)}</div>
            ${debugHtml}
        </div>
    `;

    messagesEl.appendChild(msgEl);

    // Highlight code blocks
    msgEl.querySelectorAll('pre code').forEach(block => {
        hljs.highlightElement(block);
    });

    scrollToBottom();
}

function appendSystemMessage(content) {
    const msgEl = document.createElement('div');
    msgEl.className = 'message assistant';
    msgEl.innerHTML = `
        <div class="message-avatar">⚠️</div>
        <div class="message-content">
            <div class="message-text" style="color: var(--text-tertiary); font-style: italic;">${escapeHtml(content)}</div>
        </div>
    `;
    messagesEl.appendChild(msgEl);
    scrollToBottom();
}

function showThinking() {
    const el = document.createElement('div');
    el.className = 'thinking-indicator';
    el.id = 'thinkingIndicator';
    el.innerHTML = `
        <div class="message-avatar" style="background: linear-gradient(135deg, var(--accent-primary), #a78bfa); color: white; font-size: 14px;">🤖</div>
        <div class="message-content">
            <div class="message-role" style="color: var(--accent-primary);">Debate AI</div>
            <div class="thinking-dots">
                <span></span><span></span><span></span>
            </div>
            <div class="thinking-text">Agents are debating your question...</div>
        </div>
    `;
    messagesEl.appendChild(el);
    scrollToBottom();
}

function hideThinking() {
    const el = document.getElementById('thinkingIndicator');
    if (el) el.remove();
}

function setStatus(text, thinking = false) {
    const statusText = headerStatus.querySelector('.status-text');
    statusText.textContent = text;
    headerStatus.classList.toggle('thinking', thinking);
}

function scrollToBottom() {
    requestAnimationFrame(() => {
        messagesContainer.scrollTop = messagesContainer.scrollHeight;
    });
}

// ═══════════════════════════════════════════════════════════════════
// SUBMIT / API
// ═══════════════════════════════════════════════════════════════════

async function handleSubmit(e) {
    e.preventDefault();
    const question = questionInput.value.trim();
    if (!question || isWaiting) return;

    // Reset input
    questionInput.value = '';
    autoResizeTextarea();

    // Show user message
    appendUserMessage(question);

    // Set waiting state
    isWaiting = true;
    sendBtn.disabled = true;
    setStatus('Debating...', true);
    showThinking();

    try {
        const res = await fetch(`${API_BASE}/ask`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                question: question,
                session_id: currentSessionId,
            }),
        });

        if (!res.ok) {
            const err = await res.json().catch(() => ({ detail: 'Server error' }));
            throw new Error(err.detail || `HTTP ${res.status}`);
        }

        const data = await res.json();

        // Update session
        currentSessionId = data.session_id;
        loadSessions();

        // Show response
        hideThinking();
        appendAssistantMessage(data.answer, data.debug);

    } catch (err) {
        console.error('Ask error:', err);
        hideThinking();
        appendSystemMessage(`Error: ${err.message}`);
    } finally {
        isWaiting = false;
        sendBtn.disabled = false;
        setStatus('Ready');
        questionInput.focus();
    }
}

// ═══════════════════════════════════════════════════════════════════
// UTILITIES
// ═══════════════════════════════════════════════════════════════════

function renderMarkdown(text) {
    if (!text) return '';
    try {
        // Configure marked
        marked.setOptions({
            breaks: true,
            gfm: true,
            highlight: function(code, lang) {
                if (lang && hljs.getLanguage(lang)) {
                    return hljs.highlight(code, { language: lang }).value;
                }
                return hljs.highlightAuto(code).value;
            },
        });
        return marked.parse(text);
    } catch (e) {
        return escapeHtml(text);
    }
}

function escapeHtml(text) {
    const div = document.createElement('div');
    div.textContent = text;
    return div.innerHTML;
}
