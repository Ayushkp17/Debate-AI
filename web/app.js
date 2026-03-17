/* ═══════════════════════════════════════════════════════════════════
   Multi-Agent Debate System — Frontend Logic
   ═══════════════════════════════════════════════════════════════════ */

const API_BASE = '';  // Same origin

// ── Auth State ──────────────────────────────────────────────────────

function getAuthToken() {
    return localStorage.getItem('auth_token');
}

function getAuthUser() {
    try {
        return JSON.parse(localStorage.getItem('auth_user') || 'null');
    } catch { return null; }
}

function authHeaders() {
    const token = getAuthToken();
    return token ? { 'Authorization': `Bearer ${token}` } : {};
}

function logout() {
    localStorage.removeItem('auth_token');
    localStorage.removeItem('auth_user');
    window.location.href = '/web/auth.html';
}

// ── State ───────────────────────────────────────────────────────────

let currentSessionId = null;
let currentProjectId = null;   // active project filter
let currentSort = 'recent';
let projectSort = 'recent';
let isWaiting = false;
let projects = [];
let allSessions = [];
let keyToDelete = null; // Stores agent name for custom deletion modal

// ── DOM Elements ────────────────────────────────────────────────────

const sidebar = document.getElementById('sidebar');
const sidebarOverlay = document.getElementById('sidebarOverlay');
const sidebarToggle = document.getElementById('sidebarToggle');
const sidebarSlim = document.getElementById('sidebarSlim');
const headerLogoWrapSlim = document.getElementById('headerLogoWrapSlim');
const newChatBtn = document.getElementById('newChatBtn');
const sessionsList = document.getElementById('sessionsList');
const projectsList = document.getElementById('projectsList');
const messagesContainer = document.getElementById('messagesContainer');
const messagesEl = document.getElementById('messages');
const welcomeScreen = document.getElementById('welcomeScreen');
const inputForm = document.getElementById('inputForm');
const questionInput = document.getElementById('questionInput');
const sendBtn = document.getElementById('sendBtn');
const headerStatus = document.getElementById('headerStatus');
const attachBtn = document.getElementById('attachBtn');
const fileAttachment = document.getElementById('fileAttachment');
const attachmentPreview = document.getElementById('attachmentPreview');
const previewFileName = document.getElementById('previewFileName');
const removeAttachment = document.getElementById('removeAttachment');

// ── Delete Modal Elements ───────────────────────────────────────────
const deleteModalOverlay = document.getElementById('deleteModalOverlay');
const deleteModalTitle = document.getElementById('deleteModalTitle');
const deleteModalDesc = document.getElementById('deleteModalDesc');
const deleteModalConfirm = document.getElementById('deleteModalConfirm');
const deleteModalCancel = document.getElementById('deleteModalCancel');
const logoutBtn = document.getElementById('logoutBtn');
let deleteCallback = null;

// ── Move to Project Modal Elements ───────────────────────────────────
const moveProjectModalOverlay = document.getElementById('moveProjectModalOverlay');
const moveProjectModalClose = document.getElementById('moveProjectModalClose');
const moveProjectList = document.getElementById('moveProjectList');
const moveToProjectBtn = document.getElementById('moveToProjectBtn');


// ── Initialize ──────────────────────────────────────────────────────

document.addEventListener('DOMContentLoaded', () => {
    const token = getAuthToken();
    if (!token) { window.location.href = '/web/auth.html'; return; }

    initTheme();

    fetch(`${API_BASE}/auth/me`, { headers: authHeaders() })
        .then(res => {
            if (res.status === 401) { logout(); }
            if (res.ok) return res.json();
        })
        .then(user => { if (user) setupUserProfile(user); })
        .catch(err => console.warn('Auth verification skipped (likely network issue):', err));

    loadProjects();
    loadSessions();
    setupEventListeners();
    autoResizeTextarea();
});

// ── Theme ───────────────────────────────────────────────────────────

function initTheme() {
    const saved = localStorage.getItem('theme') || 'dark';
    document.documentElement.setAttribute('data-theme', saved);
}

function toggleTheme() {
    const current = document.documentElement.getAttribute('data-theme');
    const next = current === 'light' ? 'dark' : 'light';
    document.documentElement.setAttribute('data-theme', next);
    localStorage.setItem('theme', next);
}

function setupUserProfile(user) {
    const userSection = document.getElementById('userProfile');
    if (userSection) {
        const usernameEl = userSection.querySelector('.user-name');
        const emailEl = userSection.querySelector('.user-email');
        const userAvatar = document.getElementById('userAvatar');
        const userAvatarSlim = document.getElementById('userAvatarSlim');

        if (userAvatar) userAvatar.textContent = user.username[0].toUpperCase();
        if (userAvatarSlim) userAvatarSlim.textContent = user.username[0].toUpperCase();
        if (usernameEl) usernameEl.textContent = user.username;
        if (emailEl) emailEl.textContent = user.email;
    }
}

function setupEventListeners() {
    // Initialize sidebar state from storage
    const isCollapsed = localStorage.getItem('sidebarCollapsed') === 'true';
    if (isCollapsed) {
        document.body.classList.add('sidebar-collapsed');
        sidebarSlim?.classList.remove('hidden');
    }

    const toggleSidebar = () => {
        if (window.innerWidth <= 768) {
            // Mobile: toggle overlay
            sidebar.classList.toggle('open');
        } else {
            // Desktop: toggle body class
            const nowCollapsed = document.body.classList.toggle('sidebar-collapsed');
            localStorage.setItem('sidebarCollapsed', nowCollapsed);

            // Show/hide slim sidebar
            if (nowCollapsed) {
                sidebarSlim?.classList.remove('hidden');
            } else {
                sidebarSlim?.classList.add('hidden');
            }
        }
    };

    sidebarToggle?.addEventListener('click', toggleSidebar);
    headerLogoWrapSlim?.addEventListener('click', toggleSidebar);
    sidebarOverlay.addEventListener('click', () => sidebar.classList.remove('open'));

    logoutBtn?.addEventListener('click', () => {
        showDeleteModal(
            'Logout',
            'Are you sure you want to sign out of your account?',
            logout,
            'Logout'
        );
    });

    // Delete Modal Events
    deleteModalCancel?.addEventListener('click', () => {
        deleteModalOverlay.classList.add('hidden');
        deleteCallback = null;
    });

    deleteModalConfirm?.addEventListener('click', async () => {
        if (deleteCallback) {
            await deleteCallback();
        }
        deleteModalOverlay.classList.add('hidden');
        deleteCallback = null;
    });

    function showDeleteModal(title, desc, onConfirm, confirmText = 'Delete') {
        if (deleteModalTitle) deleteModalTitle.textContent = title;
        if (deleteModalDesc) deleteModalDesc.textContent = desc;
        if (deleteModalConfirm) deleteModalConfirm.textContent = confirmText;

        // Handle button styles
        if (deleteModalConfirm) {
            if (confirmText === 'Logout') {
                deleteModalConfirm.style.background = 'var(--accent-primary)';
            } else {
                deleteModalConfirm.style.background = '#ff4d4d';
            }
        }

        deleteCallback = onConfirm;
        deleteModalOverlay?.classList.remove('hidden');
    }
    window.showDeleteModal = showDeleteModal; // Export for global use if needed



    // Sidebar Section Toggles
    const projectsHeader = document.getElementById('projectsHeader');
    const chatsHeader = document.getElementById('chatsHeader');
    const projectsList = document.getElementById('projectsList');
    const sessionsList = document.getElementById('sessionsList');
    const sidebarControls = document.getElementById('sidebarControls');

    // Initialize states from storage
    const projectsCollapsed = localStorage.getItem('projectsCollapsed') === 'true';
    const chatsCollapsed = localStorage.getItem('chatsCollapsed') === 'true';

    if (projectsCollapsed) {
        projectsHeader?.classList.add('collapsed');
        projectsList?.classList.add('collapsed-content');
        sidebarControls?.classList.add('collapsed-content');
    }
    if (chatsCollapsed) {
        chatsHeader?.classList.add('collapsed');
        sessionsList?.classList.add('collapsed-content');
    }

    projectsHeader?.addEventListener('click', () => {
        const isCollapsed = projectsHeader.classList.toggle('collapsed');
        projectsList?.classList.toggle('collapsed-content', isCollapsed);
        sidebarControls?.classList.toggle('collapsed-content', isCollapsed);
        localStorage.setItem('projectsCollapsed', isCollapsed);
    });

    chatsHeader?.addEventListener('click', () => {
        const isCollapsed = chatsHeader.classList.toggle('collapsed');
        sessionsList?.classList.toggle('collapsed-content', isCollapsed);
        localStorage.setItem('chatsCollapsed', isCollapsed);
    });

    // Slim Sidebar Shortcuts
    document.getElementById('slimNewChat')?.addEventListener('click', () => {
        toggleSidebar(); // Open sidebar
        startNewChat();
    });
    document.getElementById('slimSearch')?.addEventListener('click', () => {
        // Open search modal even if sidebar collapsed
        document.getElementById('searchBtn')?.click();
    });
    document.getElementById('slimProjects')?.addEventListener('click', () => {
        toggleSidebar();
        // Maybe scroll to projects or just opening is enough
    });

    newChatBtn.addEventListener('click', startNewChat);
    inputForm.addEventListener('submit', handleSubmit);

    questionInput.addEventListener('keydown', (e) => {
        if (e.key === 'Enter' && !e.shiftKey) {
            e.preventDefault();
            inputForm.dispatchEvent(new Event('submit'));
        }
    });
    questionInput.addEventListener('input', autoResizeTextarea);

    // Logout + Theme
    document.getElementById('themeToggle')?.addEventListener('click', toggleTheme);

    // File Attachment Events
    attachBtn?.addEventListener('click', () => fileAttachment?.click());

    fileAttachment?.addEventListener('change', () => {
        const file = fileAttachment.files[0];
        if (file) {
            previewFileName.textContent = file.name;
            attachmentPreview.classList.remove('hidden');
        } else {
            attachmentPreview.classList.add('hidden');
        }
    });

    removeAttachment?.addEventListener('click', () => {
        fileAttachment.value = '';
        attachmentPreview.classList.add('hidden');
    });

    // ── Sort dropdown ────────────────────────────────────────────
    const sortTrigger = document.getElementById('sortTrigger');
    const sortMenu = document.getElementById('sortMenu');
    if (sortTrigger && sortMenu) {
        sortTrigger.addEventListener('click', (e) => {
            e.stopPropagation();
            sortMenu.classList.toggle('hidden');
        });
        sortMenu.querySelectorAll('.sort-option').forEach(btn => {
            btn.addEventListener('click', (e) => {
                e.stopPropagation();
                const sort = btn.dataset.sort;
                currentSort = sort;
                document.getElementById('sortLabel').textContent =
                    sort === 'recent' ? 'Recent' : sort === 'oldest' ? 'Oldest' : 'A-Z';
                sortMenu.querySelectorAll('.sort-option').forEach(b => b.classList.remove('active'));
                btn.classList.add('active');
                sortMenu.classList.add('hidden');
                loadSessions();
            });
        });
        document.addEventListener('click', () => sortMenu.classList.add('hidden'));
    }

    // ── Header Options Dropdown ───────────────────────────────────
    const optionsBtn = document.getElementById('optionsBtn');
    const optionsMenu = document.getElementById('optionsMenu');
    const headerDeleteBtn = document.getElementById('headerDeleteBtn');

    if (optionsBtn && optionsMenu) {
        optionsBtn.addEventListener('click', (e) => {
            e.stopPropagation();
            optionsMenu.classList.toggle('hidden');
        });

        document.addEventListener('click', (e) => {
            if (!optionsMenu.contains(e.target)) {
                optionsMenu.classList.add('hidden');
            }
        });

        headerDeleteBtn?.addEventListener('click', (e) => {
            e.stopPropagation();
            optionsMenu.classList.add('hidden');
            if (currentSessionId) {
                deleteSession(currentSessionId);
            }
        });
    }

    // ── Project modal ────────────────────────────────────────────
    document.getElementById('createProjectBtn')?.addEventListener('click', () => openProjectModal());

    // ── Search Modal ────────────────────────────────────
    const searchBtn = document.getElementById('searchBtn');
    const searchModalOverlay = document.getElementById('searchModalOverlay');
    const searchInput = document.getElementById('searchInput');
    const searchModalClose = document.getElementById('searchModalClose');
    const searchResults = document.getElementById('searchResults');

    function closeSearchModal() {
        searchModalOverlay.classList.add('hidden');
        searchInput.value = '';
    }

    searchBtn?.addEventListener('click', () => {
        searchModalOverlay.classList.remove('hidden');
        searchInput.value = '';
        searchResults.innerHTML = '';
        setTimeout(() => searchInput.focus(), 50);
    });

    searchModalClose?.addEventListener('click', closeSearchModal);

    searchModalOverlay?.addEventListener('click', (e) => {
        if (e.target === searchModalOverlay) closeSearchModal();
    });

    searchInput?.addEventListener('keydown', (e) => {
        if (e.key === 'Escape') closeSearchModal();
    });

    searchInput?.addEventListener('input', () => {
        const query = searchInput.value.trim().toLowerCase();
        if (!query) {
            searchResults.innerHTML = '';
            return;
        }

        const results = allSessions.filter(s => s.title.toLowerCase().includes(query));

        // Grouping logic
        const now = new Date();
        const today = new Date(now.getFullYear(), now.getMonth(), now.getDate());
        const yesterday = new Date(today);
        yesterday.setDate(yesterday.getDate() - 1);

        const groups = {
            today: [],
            yesterday: [],
            previous: []
        };

        results.forEach(s => {
            const date = new Date(s.created_at);
            if (date >= today) groups.today.push(s);
            else if (date >= yesterday) groups.yesterday.push(s);
            else groups.previous.push(s);
        });

        let html = `
            <div class="search-result-item" onclick="closeSearchModal(); startNewChat();">
                <svg class="search-result-icon" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                    <path d="M11 4H4a2 2 0 00-2 2v14a2 2 0 002 2h14a2 2 0 002-2v-7"/><path d="M18.5 2.5a2.121 2.121 0 013 3L12 15l-4 1 1-4 9.5-9.5z"/>
                </svg>
                <span class="search-result-title">New chat</span>
            </div>
        `;

        const renderGroup = (title, items) => {
            if (items.length === 0) return '';
            return `
                <div class="search-group-header">${title}</div>
                ${items.map(s => {
                const proj = s.project_id ? projects.find(p => p.id === s.project_id) : null;
                const contextBadge = proj
                    ? `<span class="search-result-badge" style="background:${proj.color}20; color:${proj.color}">${escapeHtml(proj.name)}</span>`
                    : '';
                return `
                        <div class="search-result-item" onclick="openSearchResult('${s.id}')">
                            <svg class="search-result-icon" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                                <path d="M21 15a2 2 0 01-2 2H7l-4 4V5a2 2 0 012-2h14a2 2 0 012 2z"/>
                            </svg>
                            <span class="search-result-title">${escapeHtml(s.title)}</span>
                            ${contextBadge}
                        </div>
                    `;
            }).join('')}
            `;
        };

        html += renderGroup('Today', groups.today);
        html += renderGroup('Yesterday', groups.yesterday);
        html += renderGroup('Previous', groups.previous);

        if (results.length === 0 && query) {
            searchResults.innerHTML = `<div class="search-empty">No chats match "<strong>${escapeHtml(query)}</strong>"</div>`;
        } else {
            searchResults.innerHTML = html;
        }
    });
    document.getElementById('projectNewChatBtn')?.addEventListener('click', startNewProjectChat);

    // ── Project view sort dropdown ────────────────────────────────
    const projectSortTrigger = document.getElementById('projectSortTrigger');
    const projectSortMenu = document.getElementById('projectSortMenu');
    if (projectSortTrigger && projectSortMenu) {
        projectSortTrigger.addEventListener('click', (e) => {
            e.stopPropagation();
            projectSortMenu.classList.toggle('hidden');
        });
        projectSortMenu.querySelectorAll('.sort-option').forEach(btn => {
            btn.addEventListener('click', (e) => {
                e.stopPropagation();
                projectSort = btn.dataset.psort;
                document.getElementById('projectSortLabel').textContent =
                    projectSort === 'recent' ? 'Recent' : projectSort === 'oldest' ? 'Oldest' : 'A-Z';
                projectSortMenu.querySelectorAll('.sort-option').forEach(b => b.classList.remove('active'));
                btn.classList.add('active');
                projectSortMenu.classList.add('hidden');
                if (currentProjectId) renderProjectChatList(currentProjectId);
            });
        });
        // close on outside click (already handled by global listener)
    }
    document.getElementById('projectModalClose')?.addEventListener('click', closeProjectModal);
    document.getElementById('projectModalCancel')?.addEventListener('click', closeProjectModal);
    document.getElementById('projectModalOverlay')?.addEventListener('click', (e) => {
        if (e.target === e.currentTarget) closeProjectModal();
    });
    document.getElementById('projectForm')?.addEventListener('submit', handleProjectSave);

    // Color picker
    document.querySelectorAll('#colorPicker .color-dot').forEach(dot => {
        dot.addEventListener('click', () => {
            document.querySelectorAll('#colorPicker .color-dot').forEach(d => d.classList.remove('active'));
            dot.classList.add('active');
        });
    });
}

function autoResizeTextarea() {
    questionInput.style.height = 'auto';
    questionInput.style.height = Math.min(questionInput.scrollHeight, 200) + 'px';
}

// ═══════════════════════════════════════════════════════════════════
// PROJECTS
// ═══════════════════════════════════════════════════════════════════

async function loadProjects() {
    try {
        const res = await fetch(`${API_BASE}/projects`, { headers: authHeaders() });
        if (res.status === 401) { logout(); return; }
        if (!res.ok) return;
        projects = await res.json();
        renderProjects();
    } catch (err) { console.error('Load projects error:', err); }
}

function renderProjects() {
    if (!projectsList) return;
    if (!projects || projects.length === 0) {
        projectsList.innerHTML = '';
        return;
    }

    projectsList.innerHTML = projects.map(p => {
        const sessionCount = allSessions.filter(s => s.project_id === p.id).length;
        const isActive = currentProjectId === p.id;
        return `
        <div class="project-folder ${isActive ? 'active' : ''}" data-id="${p.id}">
            <div class="project-header" onclick="showProjectView('${p.id}')">
                <span class="project-color" style="background:${p.color}"></span>
                <span class="project-name">${escapeHtml(p.name)}</span>
                <span class="project-count">${sessionCount}</span>
                <div class="project-actions">
                    <button class="project-action-btn" onclick="event.stopPropagation(); openProjectModal('${p.id}')" title="Edit">
                        <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M11 4H4a2 2 0 00-2 2v14a2 2 0 002 2h14a2 2 0 002-2v-7"/><path d="M18.5 2.5a2.121 2.121 0 013 3L12 15l-4 1 1-4 9.5-9.5z"/></svg>
                    </button>
                    <button class="project-action-btn" onclick="event.stopPropagation(); deleteProject('${p.id}')" title="Delete">
                        <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M3 6h18M8 6V4a2 2 0 012-2h4a2 2 0 012 2v2M19 6l-1 14a2 2 0 01-2 2H8a2 2 0 01-2-2L5 6"/></svg>
                    </button>
                </div>
            </div>
        </div>`;
    }).join('');
}

function renderProjectSessions(projectId) {
    const projectSessions = allSessions.filter(s => s.project_id === projectId);
    if (projectSessions.length === 0) {
        return '<div class="project-sessions"><div class="sessions-empty">No chats yet</div></div>';
    }
    return `<div class="project-sessions">${projectSessions.map(s => sessionItemHTML(s)).join('')}</div>`;
}

function showProjectView(projectId) {
    const project = projects.find(p => p.id === projectId);
    if (!project) return;

    currentProjectId = projectId;

    // Update sidebar active state
    document.querySelectorAll('.project-folder').forEach(el => {
        el.classList.toggle('active', el.dataset.id === projectId);
    });

    // Update project view header
    document.getElementById('projectViewTitle').textContent = project.name;
    document.getElementById('projectViewIcon').style.color = project.color;
    document.getElementById('projectNewChatLabel').textContent = `New chat in ${project.name}`;

    // Populate chat list in project view
    renderProjectChatList(projectId);

    // Show project view, hide chat UI
    document.getElementById('projectView').classList.remove('hidden');
    document.getElementById('messagesContainer').classList.add('hidden');
    document.getElementById('inputArea').classList.add('hidden');

    // Reset active session so clicking "New chat" starts fresh in this project
    currentSessionId = null;
    sidebar.classList.remove('open');
}

function closeProjectView() {
    currentProjectId = null;
    document.getElementById('projectView').classList.add('hidden');
    document.getElementById('messagesContainer').classList.remove('hidden');
    document.getElementById('inputArea').classList.remove('hidden');
    document.querySelectorAll('.project-folder').forEach(el => el.classList.remove('active'));
    showWelcome(true);
}

function renderProjectChatList(projectId) {
    const chatList = document.getElementById('projectChatList');
    let projectSessions = allSessions.filter(s => s.project_id === projectId);

    // Apply sort
    if (projectSort === 'oldest') {
        projectSessions.sort((a, b) => a.created_at.localeCompare(b.created_at));
    } else if (projectSort === 'alpha') {
        projectSessions.sort((a, b) => a.title.toLowerCase().localeCompare(b.title.toLowerCase()));
    }
    // 'recent' — already sorted by updated_at DESC from server

    if (projectSessions.length === 0) {
        chatList.innerHTML = `
            <div class="project-empty">
                <div class="project-empty-icon">💬</div>
                <p>No chats yet</p>
                <span>Start a new chat in this project</span>
            </div>`;
        return;
    }

    chatList.innerHTML = projectSessions.map(s => `
        <div class="project-chat-item ${s.id === currentSessionId ? 'active' : ''}"
             onclick="openProjectChat('${s.id}')">
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                <path d="M21 15a2 2 0 01-2 2H7l-4 4V5a2 2 0 012-2h14a2 2 0 012 2z"/>
            </svg>
            <span class="project-chat-title">${escapeHtml(s.title)}</span>
            <button class="project-chat-delete" onclick="event.stopPropagation(); deleteProjectChat('${s.id}')" title="Delete">
                <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                    <path d="M3 6h18M8 6V4a2 2 0 012-2h4a2 2 0 012 2v2M19 6l-1 14a2 2 0 01-2 2H8a2 2 0 01-2-2L5 6"/>
                </svg>
            </button>
        </div>`).join('');
}

async function openProjectChat(sessionId) {
    // Switch to chat view and load the session
    document.getElementById('projectView').classList.add('hidden');
    document.getElementById('messagesContainer').classList.remove('hidden');
    document.getElementById('inputArea').classList.remove('hidden');
    await switchSession(sessionId);
}

async function deleteProjectChat(sessionId) {
    const s = allSessions.find(sess => sess.id === sessionId);
    const title = 'Delete chat?';
    const desc = `This will permanently delete "${s ? s.title : 'this chat'}" and its history. This action cannot be undone.`;

    window.showDeleteModal(title, desc, async () => {
        try {
            await fetch(`${API_BASE}/sessions/${sessionId}`, {
                method: 'DELETE', headers: authHeaders(),
            });
            await loadSessions();
            if (currentProjectId) renderProjectChatList(currentProjectId);
            if (sessionId === currentSessionId) startNewChat();
        } catch (err) { console.error('Delete project chat error:', err); }
    });
}

function startNewProjectChat() {
    // Hide project view, show chat input, and keep project context
    document.getElementById('projectView').classList.add('hidden');
    document.getElementById('messagesContainer').classList.remove('hidden');
    document.getElementById('inputArea').classList.remove('hidden');
    currentSessionId = null;
    clearMessages();
    showWelcome(true);
    questionInput.focus();
    // currentProjectId stays set — the next /ask call will use it
}

function openProjectModal(editId = null) {
    const overlay = document.getElementById('projectModalOverlay');
    const title = document.getElementById('projectModalTitle');
    const saveBtn = document.getElementById('projectModalSave');
    const editField = document.getElementById('projectEditId');
    const form = document.getElementById('projectForm');

    form.reset();
    document.querySelectorAll('#colorPicker .color-dot').forEach(d => d.classList.remove('active'));

    if (editId) {
        const p = projects.find(pr => pr.id === editId);
        if (!p) return;
        title.textContent = 'Edit Project';
        saveBtn.textContent = 'Save Changes';
        editField.value = editId;
        document.getElementById('projectName').value = p.name;
        document.getElementById('projectDescription').value = p.description || '';
        document.getElementById('projectInstructions').value = p.instructions || '';
        const colorDot = document.querySelector(`#colorPicker .color-dot[data-color="${p.color}"]`);
        if (colorDot) colorDot.classList.add('active');
        else document.querySelector('#colorPicker .color-dot').classList.add('active');
    } else {
        title.textContent = 'New Project';
        saveBtn.textContent = 'Create Project';
        editField.value = '';
        document.querySelector('#colorPicker .color-dot').classList.add('active');
    }

    overlay.classList.remove('hidden');
}

function closeProjectModal() {
    document.getElementById('projectModalOverlay').classList.add('hidden');
}

async function handleProjectSave(e) {
    e.preventDefault();
    const editId = document.getElementById('projectEditId').value;
    const name = document.getElementById('projectName').value.trim();
    const description = document.getElementById('projectDescription').value.trim();
    const instructions = document.getElementById('projectInstructions').value.trim();
    const activeColor = document.querySelector('#colorPicker .color-dot.active');
    const color = activeColor ? activeColor.dataset.color : '#7c6deb';

    if (!name) return;

    try {
        if (editId) {
            await fetch(`${API_BASE}/projects/${editId}`, {
                method: 'PUT',
                headers: { ...authHeaders(), 'Content-Type': 'application/json' },
                body: JSON.stringify({ name, description, instructions, color }),
            });
        } else {
            await fetch(`${API_BASE}/projects`, {
                method: 'POST',
                headers: { ...authHeaders(), 'Content-Type': 'application/json' },
                body: JSON.stringify({ name, description, instructions, color }),
            });
        }
        closeProjectModal();
        await loadProjects();
        renderSessions(allSessions);
    } catch (err) { console.error('Save project error:', err); }
}

async function deleteProject(projectId) {
    const p = projects.find(pr => pr.id === projectId);
    const title = 'Delete project?';
    const desc = 'This will permanently delete all project files and chats. To save chats, move them to your chat list or another project before deleting.';

    window.showDeleteModal(title, desc, async () => {
        try {
            await fetch(`${API_BASE}/projects/${projectId}`, {
                method: 'DELETE', headers: authHeaders(),
            });

            // Check if active chat belongs to this project
            const activeSessionInProject = allSessions.find(s => s.id === currentSessionId && s.project_id === projectId);

            if (currentProjectId === projectId || activeSessionInProject) {
                startNewChat();
            } else {
                await loadProjects();
                await loadSessions();
            }
        } catch (err) { console.error('Delete project error:', err); }
    });
}

// ═══════════════════════════════════════════════════════════════════
// SESSIONS
// ═══════════════════════════════════════════════════════════════════

async function loadSessions() {
    try {
        const res = await fetch(`${API_BASE}/sessions?sort=${currentSort}`, {
            headers: authHeaders(),
        });
        if (res.status === 401) { logout(); return; }
        if (!res.ok) throw new Error('Failed to load sessions');
        allSessions = await res.json();
        renderSessions(allSessions);
        renderProjects(); // re-render projects with updated session counts
    } catch (err) {
        console.error('Load sessions error:', err);
        sessionsList.innerHTML = '<div class="sessions-empty">Could not load sessions</div>';
    }
}

function sessionItemHTML(s) {
    return `
        <div class="session-item ${s.id === currentSessionId ? 'active' : ''}"
             data-id="${s.id}"
             onclick="switchSession('${s.id}')">
            <span class="session-title" title="${escapeHtml(s.title)}">${escapeHtml(s.title)}</span>
            <button class="session-delete" onclick="event.stopPropagation(); deleteSession('${s.id}')" title="Delete">
                <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                    <path d="M3 6h18M8 6V4a2 2 0 012-2h4a2 2 0 012 2v2M19 6l-1 14a2 2 0 01-2 2H8a2 2 0 01-2-2L5 6"/>
                </svg>
            </button>
        </div>`;
}

function renderSessions(sessions) {
    // Show only unassigned sessions in the main "Chats" section
    let unassigned = sessions.filter(s => !s.project_id);

    if (unassigned.length === 0) {
        sessionsList.innerHTML = '<div class="sessions-empty">No conversations yet.<br>Start chatting!</div>';
    } else {
        sessionsList.innerHTML = unassigned.map(s => sessionItemHTML(s)).join('');
    }
}

window.openSearchResult = function (sessionId) {
    document.getElementById('searchModalOverlay').classList.add('hidden');
    const session = allSessions.find(s => s.id === sessionId);
    if (!session) return;

    if (session.project_id) {
        // Open project view and switch
        const proj = projects.find(p => p.id === session.project_id);
        if (proj) showProjectView(proj.id);
    } else {
        closeProjectView();
    }

    switchSession(sessionId);
};

function startNewChat() {
    currentSessionId = null;
    currentProjectId = null;
    // Close project view if open
    document.getElementById('projectView')?.classList.add('hidden');
    document.getElementById('messagesContainer')?.classList.remove('hidden');
    document.getElementById('inputArea')?.classList.remove('hidden');
    document.querySelectorAll('.project-folder').forEach(el => el.classList.remove('active'));
    clearMessages();
    showWelcome(true);
    loadSessions();
    loadProjects();
    questionInput.focus();
    sidebar.classList.remove('open');
}

async function switchSession(sessionId) {
    currentSessionId = sessionId;

    // Find the session to check its project
    const session = allSessions.find(s => s.id === sessionId);
    if (session) {
        currentProjectId = session.project_id || null;
    }

    // Ensure we switch from project view back to chat view if needed
    const projectView = document.getElementById('projectView');
    if (projectView && !projectView.classList.contains('hidden')) {
        projectView.classList.add('hidden');
        document.getElementById('messagesContainer').classList.remove('hidden');
        document.getElementById('inputArea').classList.remove('hidden');
    }

    sidebar.classList.remove('open');
    showWelcome(false);
    clearMessages();

    // We update session list and project list (to update active state)
    renderSessions(allSessions);
    renderProjects();

    try {
        const res = await fetch(`${API_BASE}/history/${sessionId}`, {
            headers: authHeaders(),
        });
        if (res.status === 401) { logout(); return; }
        if (!res.ok) throw new Error('Failed to load history');
        const history = await res.json();
        renderHistory(history);
    } catch (err) {
        console.error('Load history error:', err);
        appendSystemMessage('Failed to load conversation history.');
    }
}

async function deleteSession(sessionId) {
    const s = allSessions.find(sess => sess.id === sessionId);
    const title = 'Delete chat?';
    const desc = `This will permanently delete "${s ? s.title : 'this chat'}" and its history. This action cannot be undone.`;

    window.showDeleteModal(title, desc, async () => {
        try {
            await fetch(`${API_BASE}/sessions/${sessionId}`, {
                method: 'DELETE',
                headers: authHeaders(),
            });
            if (sessionId === currentSessionId) {
                startNewChat();
            } else {
                loadSessions();
            }
        } catch (err) {
            console.error('Delete session error:', err);
        }
    });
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
            appendUserMessage(msg.content, msg.metadata);
        } else if (msg.role === 'assistant') {
            appendAssistantMessage(msg.content, msg.metadata);
        }
    });

    scrollToBottom();
}

function appendUserMessage(content, metadata = null) {
    showWelcome(false);
    const msgEl = document.createElement('div');
    msgEl.className = 'message user';

    let attachmentHtml = '';
    if (metadata && metadata.attachment) {
        attachmentHtml = `
            <div class="message-attachment">
                <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                    <path d="M13 2H6a2 2 0 00-2 2v16a2 2 0 002 2h12a2 2 0 002-2V9z"/><polyline points="13 2 13 9 20 9"/>
                </svg>
                <span>${escapeHtml(metadata.attachment.name)}</span>
            </div>
        `;
    }

    msgEl.innerHTML = `
        <div class="message-avatar">You</div>
        <div class="message-content">
            <div class="message-role">You</div>
            <div class="message-text">${escapeHtml(content)}</div>
            ${attachmentHtml}
        </div>
    `;
    messagesEl.appendChild(msgEl);
    scrollToBottom();
    return msgEl;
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

// Utility to convert file to Base64
function fileToBase64(file) {
    return new Promise((resolve, reject) => {
        const reader = new FileReader();
        reader.readAsDataURL(file);
        reader.onload = () => {
            // Remove the "data:*/*;base64," prefix
            const base64 = reader.result.split(',')[1];
            resolve(base64);
        };
        reader.onerror = error => reject(error);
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

    // Show user message with attachment info
    const file = fileAttachment?.files[0];
    const userMsgEl = appendUserMessage(question, file ? { attachment: { name: file.name } } : null);

    // Set waiting state
    isWaiting = true;
    sendBtn.disabled = true;
    setStatus('Debating...', true);
    showThinking();

    try {
        const payload = {
            question: question,
        };
        if (currentSessionId) payload.session_id = currentSessionId;
        if (currentProjectId) payload.project_id = currentProjectId;

        if (file) {
            payload.image = await fileToBase64(file);
            payload.file_name = file.name;
        }

        const res = await fetch(`${API_BASE}/ask`, {
            method: 'POST',
            headers: {
                ...authHeaders(),
                'Content-Type': 'application/json',
            },
            body: JSON.stringify(payload),
        });

        if (res.status === 401) { logout(); return; }

        if (!res.ok) {
            let detail = 'Server error';
            try {
                const err = await res.json();
                detail = err.detail || detail;
            } catch (e) {
                const text = await res.text().catch(() => '');
                detail = text.slice(0, 200) || `HTTP ${res.status}`;
            }
            throw new Error(detail);
        }

        const data = await res.json();

        // Update session
        currentSessionId = data.session_id;
        await loadSessions();

        if (currentProjectId) {
            renderProjectChatList(currentProjectId);
        }

        // Show response
        hideThinking();
        appendAssistantMessage(data.answer, data.debug);

    } catch (err) {
        console.error('Ask error:', err);
        hideThinking();

        if (err.message.includes('No API keys found')) {
            // Remove the user message from UI if keys were missing (not stored)
            if (userMsgEl) userMsgEl.remove();
            showApiKeyPrompt();
        } else {
            appendSystemMessage(`Error: ${err.message}`);
        }
    } finally {
        isWaiting = false;
        sendBtn.disabled = false;
        setStatus('Ready');

        // Clear attachment
        if (fileAttachment) fileAttachment.value = '';
        attachmentPreview?.classList.add('hidden');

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
            highlight: function (code, lang) {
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

// ═══════════════════════════════════════════════════════════════════
// TOAST NOTIFICATION SYSTEM
// ═══════════════════════════════════════════════════════════════════

function showToast(message, type = 'info', duration = 3000) {
    const container = document.getElementById('toastContainer');
    if (!container) return;

    const icons = { success: '✓', error: '✕', info: 'ℹ' };
    const toast = document.createElement('div');
    toast.className = `toast toast-${type}`;
    toast.innerHTML = `
        <span class="toast-icon">${icons[type] || icons.info}</span>
        <span class="toast-msg">${escapeHtml(message)}</span>
    `;
    container.appendChild(toast);

    const dismiss = () => {
        toast.classList.add('toast-out');
        toast.addEventListener('animationend', () => toast.remove());
    };
    setTimeout(dismiss, duration);
    toast.addEventListener('click', dismiss);
}

// ═══════════════════════════════════════════════════════════════════
// PIN & ARCHIVE STATE (localStorage)
// ═══════════════════════════════════════════════════════════════════

function getPinnedSessions() {
    try { return JSON.parse(localStorage.getItem('pinnedSessions') || '[]'); } catch { return []; }
}
function setPinnedSessions(arr) { localStorage.setItem('pinnedSessions', JSON.stringify(arr)); }

function getArchivedSessions() {
    try { return JSON.parse(localStorage.getItem('archivedSessions') || '[]'); } catch { return []; }
}
function setArchivedSessions(arr) { localStorage.setItem('archivedSessions', JSON.stringify(arr)); }

function getRenamedSessions() {
    try { return JSON.parse(localStorage.getItem('renamedSessions') || '{}'); } catch { return {}; }
}
function setRenamedSessions(obj) { localStorage.setItem('renamedSessions', JSON.stringify(obj)); }

function isSessionPinned(id) { return getPinnedSessions().includes(id); }
function isSessionArchived(id) { return getArchivedSessions().includes(id); }

function togglePin(sessionId) {
    const pinned = getPinnedSessions();
    const idx = pinned.indexOf(sessionId);
    if (idx === -1) { pinned.push(sessionId); showToast('Chat pinned', 'success'); }
    else { pinned.splice(idx, 1); showToast('Chat unpinned', 'info'); }
    setPinnedSessions(pinned);
    loadSessions();
    updatePinLabel();
}

function toggleArchive(sessionId) {
    const archived = getArchivedSessions();
    const idx = archived.indexOf(sessionId);
    if (idx === -1) {
        // Remove from pinned if pinned
        const pinned = getPinnedSessions().filter(id => id !== sessionId);
        setPinnedSessions(pinned);
        archived.push(sessionId);
        setArchivedSessions(archived);
        showToast('Chat archived', 'success');
        if (sessionId === currentSessionId) startNewChat();
        else loadSessions();
    } else {
        archived.splice(idx, 1);
        setArchivedSessions(archived);
        showToast('Chat unarchived', 'info');
        loadSessions();
    }
    updateArchiveLabel();
    updateArchivedCount();
}

function updatePinLabel() {
    const label = document.getElementById('pinChatLabel');
    if (label) label.textContent = isSessionPinned(currentSessionId) ? 'Unpin chat' : 'Pin chat';
}

function updateArchiveLabel() {
    const label = document.getElementById('archiveChatLabel');
    if (label) label.textContent = isSessionArchived(currentSessionId) ? 'Unarchive' : 'Archive';
}

function updateArchivedCount() {
    const el = document.getElementById('archivedCount');
    if (el) el.textContent = getArchivedSessions().length;
}

// Override renderSessions to handle pinned + archived
const _originalRenderSessions = window.renderSessions;

function renderSessions(sessions) {
    const pinned = getPinnedSessions();
    const archived = getArchivedSessions();
    const renamed = getRenamedSessions();

    // Filter out archived
    let unassigned = sessions.filter(s => !s.project_id && !archived.includes(s.id));

    if (unassigned.length === 0) {
        sessionsList.innerHTML = '<div class="sessions-empty">No conversations yet.<br>Start chatting!</div>';
        return;
    }

    // Sort: pinned first, then rest
    const pinnedItems = unassigned.filter(s => pinned.includes(s.id));
    const unpinnedItems = unassigned.filter(s => !pinned.includes(s.id));

    let html = '';
    if (pinnedItems.length > 0) {
        html += '<div class="pinned-divider">📌 Pinned</div>';
        html += pinnedItems.map(s => sessionItemHTMLEnhanced(s, renamed, true)).join('');
        if (unpinnedItems.length > 0) html += '<div class="pinned-divider">Recent</div>';
    }
    html += unpinnedItems.map(s => sessionItemHTMLEnhanced(s, renamed, false)).join('');
    sessionsList.innerHTML = html;
}

function sessionItemHTMLEnhanced(s, renamed, isPinned) {
    const title = renamed[s.id] || s.title;
    const pinIcon = isPinned ? '<span class="session-pin-icon">📌</span>' : '';
    return `
        <div class="session-item ${s.id === currentSessionId ? 'active' : ''}"
             data-id="${s.id}"
             onclick="switchSession('${s.id}')">
            ${pinIcon}
            <span class="session-title" title="${escapeHtml(title)}">${escapeHtml(title)}</span>
            <button class="session-delete" onclick="event.stopPropagation(); deleteSession('${s.id}')" title="Delete">
                <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                    <path d="M3 6h18M8 6V4a2 2 0 012-2h4a2 2 0 012 2v2M19 6l-1 14a2 2 0 01-2 2H8a2 2 0 01-2-2L5 6"/>
                </svg>
            </button>
        </div>`;
}

// ═══════════════════════════════════════════════════════════════════
// SHARE CHAT
// ═══════════════════════════════════════════════════════════════════

function shareChat() {
    const messages = document.querySelectorAll('.message');
    if (messages.length === 0) {
        showToast('No messages to share', 'error');
        return;
    }
    let text = `=== Debate AI Chat ===\n\n`;
    messages.forEach(m => {
        const role = m.classList.contains('user') ? 'You' : 'Debate AI';
        const content = m.querySelector('.message-text')?.innerText || '';
        if (content.trim()) text += `[${role}]\n${content.trim()}\n\n`;
    });
    navigator.clipboard.writeText(text.trim())
        .then(() => showToast('Chat copied to clipboard!', 'success'))
        .catch(() => showToast('Could not copy chat', 'error'));
}

// ═══════════════════════════════════════════════════════════════════
// MOVE TO PROJECT MODAL
// ═══════════════════════════════════════════════════════════════════

function openMoveToProjectModal() {
    if (!moveProjectModalOverlay || !moveProjectList) return;
    if (!currentSessionId) { showToast('No active chat', 'error'); return; }

    // Close options menu if open
    document.getElementById('optionsMenu')?.classList.add('hidden');

    // Populate list
    moveProjectList.innerHTML = '';

    // Add "No Project" option
    const noProjectBtn = document.createElement('button');
    noProjectBtn.className = 'project-picker-item';
    noProjectBtn.style = 'display: flex; align-items: center; gap: 12px; width: 100%; padding: 12px; background: var(--bg-secondary); border: 1px solid var(--border-light); border-radius: 8px; color: var(--text-primary); cursor: pointer; text-align: left; transition: all 0.2s;';
    noProjectBtn.innerHTML = `
        <div style="width: 12px; height: 12px; border-radius: 50%; border: 2px solid var(--text-secondary);"></div>
        <span>No project (Unassign)</span>
    `;
    noProjectBtn.addEventListener('mouseenter', () => noProjectBtn.style.background = 'var(--surface-glass-hover)');
    noProjectBtn.addEventListener('mouseleave', () => noProjectBtn.style.background = 'var(--bg-secondary)');
    noProjectBtn.addEventListener('click', () => assignProjectToSession(null));
    moveProjectList.appendChild(noProjectBtn);

    // Add each project
    projects.forEach(p => {
        const btn = document.createElement('button');
        btn.className = 'project-picker-item';
        btn.style = 'display: flex; align-items: center; gap: 12px; width: 100%; padding: 12px; background: var(--bg-secondary); border: 1px solid var(--border-light); border-radius: 8px; color: var(--text-primary); cursor: pointer; text-align: left; transition: all 0.2s;';
        btn.innerHTML = `
            <div style="width: 12px; height: 12px; border-radius: 50%; background: ${p.color};"></div>
            <span>${escapeHtml(p.name)}</span>
        `;
        btn.addEventListener('mouseenter', () => btn.style.background = 'var(--surface-glass-hover)');
        btn.addEventListener('mouseleave', () => btn.style.background = 'var(--bg-secondary)');
        btn.addEventListener('click', () => assignProjectToSession(p.id));
        moveProjectList.appendChild(btn);
    });

    moveProjectModalOverlay.classList.remove('hidden');
}

async function assignProjectToSession(projectId) {
    if (!currentSessionId) return;

    try {
        const res = await fetch(`${API_BASE}/sessions/${currentSessionId}/project`, {
            method: 'PUT',
            headers: { ...authHeaders(), 'Content-Type': 'application/json' },
            body: JSON.stringify({ project_id: projectId }),
        });

        if (!res.ok) throw new Error('Failed');

        moveProjectModalOverlay.classList.add('hidden');
        await loadSessions();
        await loadProjects();

        const name = projectId ? (projects.find(p => p.id === projectId)?.name || 'project') : 'Chats';
        showToast(`Moved to ${name}`, 'success');
    } catch {
        showToast('Could not move chat', 'error');
    }
}

// ═══════════════════════════════════════════════════════════════════
// RENAME CHAT
// ═══════════════════════════════════════════════════════════════════

function openRenameModal() {
    if (!currentSessionId) { showToast('No active chat to rename', 'error'); return; }
    const renamed = getRenamedSessions();
    const current = allSessions.find(s => s.id === currentSessionId);
    const currentTitle = renamed[currentSessionId] || current?.title || '';
    const input = document.getElementById('renameInput');
    if (input) { input.value = currentTitle; }
    document.getElementById('renameModalOverlay')?.classList.remove('hidden');
    setTimeout(() => input?.select(), 50);
    document.getElementById('optionsMenu')?.classList.add('hidden');
}

function closeRenameModal() {
    document.getElementById('renameModalOverlay')?.classList.add('hidden');
}

function saveRename() {
    const input = document.getElementById('renameInput');
    const newName = input?.value.trim();
    if (!newName || !currentSessionId) { closeRenameModal(); return; }
    const renamed = getRenamedSessions();
    renamed[currentSessionId] = newName;
    setRenamedSessions(renamed);
    renderSessions(allSessions);
    closeRenameModal();
    showToast('Chat renamed', 'success');
    // Update header title if present
    const headerTitle = document.querySelector('.header-title');
    if (headerTitle) headerTitle.textContent = newName;
}

// ═══════════════════════════════════════════════════════════════════
// SETTINGS MODAL
// ═══════════════════════════════════════════════════════════════════

function openSettings() {
    const overlay = document.getElementById('settingsModalOverlay');
    if (!overlay) return;

    // Populate user info
    const user = getAuthUser();
    if (user) {
        document.getElementById('settingsUsername').textContent = user.username || 'User';
        document.getElementById('settingsEmail').textContent = user.email || '';
    }

    // Sync theme selector
    const theme = document.documentElement.getAttribute('data-theme') || 'dark';
    document.querySelectorAll('#themeSelector .setting-toggle-opt').forEach(b => {
        b.classList.toggle('active', b.dataset.val === theme);
    });

    // Sync font size
    const fontSize = localStorage.getItem('fontSize') || 'medium';
    document.querySelectorAll('#fontSizeSelector .setting-toggle-opt').forEach(b => {
        b.classList.toggle('active', b.dataset.val === fontSize);
    });

    // Sync enter to send
    const enterToSend = localStorage.getItem('enterToSend') !== 'false';
    const toggle = document.getElementById('enterToSend');
    if (toggle) toggle.checked = enterToSend;

    // Update archived count
    updateArchivedCount();
    renderArchivedList();

    // Fetch health for debate info
    fetch(`${API_BASE}/health`, { headers: authHeaders() })
        .then(r => r.json())
        .then(data => {
            const roundsEl = document.getElementById('settingsRounds');
            const agentsEl = document.getElementById('settingsAgents');
            const statusEl = document.getElementById('settingsServerStatus');
            if (roundsEl) roundsEl.textContent = data.debate_rounds ?? '—';
            if (statusEl) {
                statusEl.textContent = '●  Connected';
                statusEl.className = 'settings-value status-ok';
            }
            if (agentsEl && data.agents?.length) {
                const colorMap = { gemini: 'gemini', chatgpt: 'chatgpt', claude: 'claude' };
                agentsEl.innerHTML = data.agents.map(a => {
                    const cls = colorMap[a.toLowerCase()] || '';
                    return `<span class="badge ${cls}">${escapeHtml(a)}</span>`;
                }).join('');
            }
        })
        .catch(() => {
            const statusEl = document.getElementById('settingsServerStatus');
            if (statusEl) {
                statusEl.textContent = '●  Disconnected';
                statusEl.className = 'settings-value status-error';
            }
        });

    overlay.classList.remove('hidden');
}

function closeSettings() {
    document.getElementById('settingsModalOverlay')?.classList.add('hidden');
}

function renderArchivedList() {
    const archived = getArchivedSessions();
    const renamed = getRenamedSessions();
    const list = document.getElementById('archivedList');
    const section = document.getElementById('archivedSection');
    if (!list || !section) return;

    if (archived.length === 0) {
        section.style.display = 'none';
        return;
    }
    section.style.display = 'block';
    list.innerHTML = archived.map(id => {
        const s = allSessions.find(s => s.id === id);
        const title = renamed[id] || s?.title || id;
        return `
            <div class="archived-item">
                <span class="archived-item-title">${escapeHtml(title)}</span>
                <button class="archived-unarchive-btn" onclick="toggleArchive('${id}'); renderArchivedList();">Unarchive</button>
            </div>`;
    }).join('');
}

function exportData() {
    const data = {
        sessions: allSessions,
        pinned: getPinnedSessions(),
        archived: getArchivedSessions(),
        renamed: getRenamedSessions(),
        exported_at: new Date().toISOString(),
    };
    const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `debate-ai-export-${Date.now()}.json`;
    a.click();
    URL.revokeObjectURL(url);
    showToast('Export downloaded', 'success');
}

async function clearAllChats() {
    window.showDeleteModal(
        'Clear all chats?',
        'This will permanently delete all your conversations. This action cannot be undone.',
        async () => {
            try {
                await Promise.all(allSessions.map(s =>
                    fetch(`${API_BASE}/sessions/${s.id}`, { method: 'DELETE', headers: authHeaders() })
                ));
                localStorage.removeItem('pinnedSessions');
                localStorage.removeItem('archivedSessions');
                localStorage.removeItem('renamedSessions');
                startNewChat();
                closeSettings();
                showToast('All chats cleared', 'success');
            } catch {
                showToast('Failed to clear chats', 'error');
            }
        }
    );
}

async function fetchUserKeys() {
    try {
        const res = await fetch(`${API_BASE}/auth/keys`, {
            headers: authHeaders(),
        });
        if (res.status === 401) { logout(); return; }
        if (!res.ok) throw new Error('Failed to fetch keys');
        const keys = await res.json();
        renderUserKeysList(keys);
    } catch (err) {
        console.error('Fetch keys error:', err);
    }
}

function renderUserKeysList(keys) {
    const list = document.getElementById('userKeysList');
    const debuggerStatus = document.getElementById('debuggerStatus');
    if (!list) return;

    // Filter debugger key
    const agentKeys = keys.filter(k => k.agent_name !== 'debugger');
    const debuggerKey = keys.find(k => k.agent_name === 'debugger');

    if (agentKeys.length === 0) {
        list.innerHTML = '<div style="color: var(--text-tertiary); font-style: italic; font-size: 13px;">No personal API keys saved.</div>';
    } else {
        list.innerHTML = agentKeys.map(k => `
            <div style="display: flex; justify-content: space-between; align-items: center; padding: 10px; background: var(--bg-surface); border-radius: 8px; margin-bottom: 8px; border: 1px solid var(--border-color);">
                <div>
                    <div style="font-weight: 600; text-transform: capitalize; color: var(--text-primary);">${k.agent_name}</div>
                    <div style="font-size: 11px; color: var(--text-tertiary);">Key: ••••••••••••••••</div>
                </div>
                <button class="key-delete" onclick="deleteUserKey('${k.agent_name}')" title="Delete Key" style="color: var(--status-error, #ef4444); background: none; border: none; cursor: pointer; padding: 4px; display: flex; align-items: center; transition: transform 0.2s;" onmouseover="this.style.transform='scale(1.1)'" onmouseout="this.style.transform='scale(1)'">
                    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                        <path d="M3 6h18M8 6V4a2 2 0 012-2h4a2 2 0 012 2v2M19 6l-1 14a2 2 0 01-2 2H8a2 2 0 01-2-2L5 6"/>
                    </svg>
                </button>
            </div>
        `).join('');
    }

    if (debuggerStatus) {
        if (debuggerKey) {
            debuggerStatus.innerHTML = `
                <div style="display: flex; justify-content: space-between; align-items: center; padding: 10px; background: rgba(var(--accent-primary-rgb), 0.1); border-radius: 8px; border: 1px solid var(--accent-primary);">
                    <div>
                        <div style="font-weight: 600; color: var(--accent-primary);">Debugger Active</div>
                        <div style="font-size: 11px; color: var(--text-tertiary);">OpenAI Key: ••••••••••••••••</div>
                    </div>
                    <button class="key-delete" onclick="deleteUserKey('debugger')" title="Delete Debugger Key" style="color: var(--status-error, #ef4444); background: none; border: none; cursor: pointer; padding: 4px; display: flex; align-items: center; transition: transform 0.2s;" onmouseover="this.style.transform='scale(1.1)'" onmouseout="this.style.transform='scale(1)'">
                        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                            <path d="M3 6h18M8 6V4a2 2 0 012-2h4a2 2 0 012 2v2M19 6l-1 14a2 2 0 01-2 2H8a2 2 0 01-2-2L5 6"/>
                        </svg>
                    </button>
                </div>
            `;
        } else {
            debuggerStatus.innerHTML = '<div style="color: var(--text-tertiary); font-style: italic; font-size: 13px;">Debugger is currently disabled (No API key).</div>';
        }
    }
}

async function saveDebuggerKey() {
    const key = document.getElementById('debuggerApiKeyInput').value.trim();

    if (!key) {
        showToast('Please enter an OpenAI API key for the debugger', 'error');
        return;
    }

    const saveBtn = document.getElementById('saveDebuggerKeyBtn');
    saveBtn.disabled = true;
    saveBtn.textContent = 'Saving...';

    try {
        const res = await fetch(`${API_BASE}/auth/keys`, {
            method: 'POST',
            headers: {
                ...authHeaders(),
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({ agent_name: 'debugger', api_key: key })
        });

        if (!res.ok) {
            const err = await res.json();
            throw new Error(err.detail || 'Failed to save debugger key');
        }

        showToast(`Debugger key saved successfully`, 'success');
        document.getElementById('debuggerApiKeyInput').value = '';
        console.log('Debugger key saved, fetching updated keys...');
        fetchUserKeys();
    } catch (err) {
        showToast(err.message, 'error');
    } finally {
        saveBtn.disabled = false;
        saveBtn.textContent = 'Save';
    }
}

async function saveUserKey() {
    const agent = document.getElementById('keyModelSelect').value;
    const key = document.getElementById('userApiKeyInput').value.trim();

    if (!key) {
        showToast('Please enter an API key', 'error');
        return;
    }

    const saveBtn = document.getElementById('saveUserKeyBtn');
    saveBtn.disabled = true;
    saveBtn.textContent = 'Saving...';

    try {
        const res = await fetch(`${API_BASE}/auth/keys`, {
            method: 'POST',
            headers: {
                ...authHeaders(),
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({ agent_name: agent, api_key: key })
        });

        if (!res.ok) {
            const err = await res.json();
            throw new Error(err.detail || 'Failed to save key');
        }

        showToast(`${agent.charAt(0).toUpperCase() + agent.slice(1)} key saved`, 'success');
        document.getElementById('userApiKeyInput').value = '';
        fetchUserKeys();
    } catch (err) {
        showToast(err.message, 'error');
    } finally {
        saveBtn.disabled = false;
        saveBtn.textContent = 'Save';
    }
}

async function deleteUserKey(agentName) {
    keyToDelete = agentName;
    const modal = document.getElementById('deleteConfirmModalOverlay');
    const desc = document.getElementById('deleteConfirmDesc');
    
    if (desc) {
        desc.textContent = `Are you sure you want to delete the API key for ${agentName.charAt(0).toUpperCase() + agentName.slice(1)}? This action cannot be undone.`;
    }
    
    modal?.classList.remove('hidden');
}

async function executeDeleteUserKey() {
    if (!keyToDelete) return;
    
    const agentName = keyToDelete;
    const modal = document.getElementById('deleteConfirmModalOverlay');
    const deleteBtn = document.getElementById('deleteConfirmBtn');
    
    try {
        if (deleteBtn) {
            deleteBtn.disabled = true;
            deleteBtn.textContent = 'Deleting...';
        }

        const res = await fetch(`${API_BASE}/auth/keys?agent_name=${agentName}`, {
            method: 'DELETE',
            headers: authHeaders(),
        });

        if (!res.ok) {
            const errData = await res.json();
            throw new Error(errData.detail || 'Failed to delete key');
        }

        const data = await res.json();
        showToast(data.message || `${agentName.charAt(0).toUpperCase() + agentName.slice(1)} key deleted`, 'info');
        
        modal?.classList.add('hidden');
        keyToDelete = null;
        fetchUserKeys();
    } catch (err) {
        showToast(err.message, 'error');
    } finally {
        if (deleteBtn) {
            deleteBtn.disabled = false;
            deleteBtn.textContent = 'Delete';
        }
    }
}

function showApiKeyPrompt() {
    document.getElementById('apiKeyPromptModalOverlay')?.classList.remove('hidden');
}

function closeApiKeyPrompt() {
    document.getElementById('apiKeyPromptModalOverlay')?.classList.add('hidden');
}

// ═══════════════════════════════════════════════════════════════════
// KEYBOARD SHORTCUTS
// ═══════════════════════════════════════════════════════════════════

document.addEventListener('keydown', (e) => {
    const tag = document.activeElement?.tagName;
    const inInput = tag === 'TEXTAREA' || tag === 'INPUT';

    // Escape: close any open modal
    if (e.key === 'Escape') {
        const modals = [
            'settingsModalOverlay', 'renameModalOverlay', 'searchModalOverlay',
            'deleteModalOverlay', 'projectModalOverlay', 'groupChatStartModalOverlay', 'groupLinkModalOverlay',
            'apiKeyModalOverlay', 'apiKeyPromptModalOverlay'
        ];
        modals.forEach(id => {
            const el = document.getElementById(id);
            if (el && !el.classList.contains('hidden')) el.classList.add('hidden');
        });
        document.getElementById('optionsMenu')?.classList.add('hidden');
        return;
    }

    if (e.ctrlKey || e.metaKey) {
        if (e.shiftKey && e.key === 'N') { e.preventDefault(); startNewChat(); return; }
        if (e.shiftKey && e.key === 'S') { e.preventDefault(); document.getElementById('sidebarToggle')?.click(); return; }
        if (e.key === '/') {
            e.preventDefault(); openSettings(); setTimeout(() => {
                document.querySelector('[data-tab="debate"]')?.click();
            }, 50); return;
        }
    }
});

// ═══════════════════════════════════════════════════════════════════
// WIRE UP ALL NEW BUTTONS (runs after DOM is ready)
// ═══════════════════════════════════════════════════════════════════

document.addEventListener('DOMContentLoaded', () => {
    // Settings button
    document.getElementById('settingsBtn')?.addEventListener('click', openSettings);

    // Settings modal close
    document.getElementById('settingsModalClose')?.addEventListener('click', closeSettings);
    document.getElementById('settingsModalOverlay')?.addEventListener('click', (e) => {
        if (e.target === e.currentTarget) closeSettings();
    });

    // Settings tabs
    document.querySelectorAll('.settings-tab').forEach(tab => {
        tab.addEventListener('click', () => {
            document.querySelectorAll('.settings-tab').forEach(t => t.classList.remove('active'));
            document.querySelectorAll('.settings-panel').forEach(p => p.classList.remove('active'));
            tab.classList.add('active');
            document.querySelector(`[data-panel="${tab.dataset.tab}"]`)?.classList.add('active');
        });
    });

    // Theme selector in settings
    document.querySelectorAll('#themeSelector .setting-toggle-opt').forEach(btn => {
        btn.addEventListener('click', () => {
            document.querySelectorAll('#themeSelector .setting-toggle-opt').forEach(b => b.classList.remove('active'));
            btn.classList.add('active');
            const theme = btn.dataset.val;
            document.documentElement.setAttribute('data-theme', theme);
            localStorage.setItem('theme', theme);
            // Sync header toggle icon
            const headerToggle = document.getElementById('themeToggle');
            if (headerToggle) {
                // The CSS handles icon swap; setAttribute is enough
            }
        });
    });

    // Font size selector
    document.querySelectorAll('#fontSizeSelector .setting-toggle-opt').forEach(btn => {
        btn.addEventListener('click', () => {
            document.querySelectorAll('#fontSizeSelector .setting-toggle-opt').forEach(b => b.classList.remove('active'));
            btn.classList.add('active');
            const size = btn.dataset.val;
            document.body.setAttribute('data-fontsize', size);
            localStorage.setItem('fontSize', size);
        });
    });

    // Restore font size on load
    const savedSize = localStorage.getItem('fontSize') || 'medium';
    document.body.setAttribute('data-fontsize', savedSize);

    // Enter to send toggle
    document.getElementById('enterToSend')?.addEventListener('change', (e) => {
        localStorage.setItem('enterToSend', e.target.checked);
    });

    // Export data
    document.getElementById('exportDataBtn')?.addEventListener('click', exportData);

    // Clear all chats
    document.getElementById('clearAllChatsBtn')?.addEventListener('click', clearAllChats);

    // View archived
    document.getElementById('viewArchivedBtn')?.addEventListener('click', () => {
        const section = document.getElementById('archivedSection');
        if (section) section.style.display = section.style.display === 'none' ? 'block' : 'none';
        renderArchivedList();
    });

    // Share button
    document.getElementById('shareBtn')?.addEventListener('click', shareChat);

    // Pin chat button
    document.getElementById('pinChatBtn')?.addEventListener('click', (e) => {
        e.stopPropagation();
        document.getElementById('optionsMenu')?.classList.add('hidden');
        if (!currentSessionId) { showToast('No active chat', 'error'); return; }
        togglePin(currentSessionId);
    });

    // Archive button
    document.getElementById('archiveChatBtn')?.addEventListener('click', (e) => {
        e.stopPropagation();
        document.getElementById('optionsMenu')?.classList.add('hidden');
        if (!currentSessionId) { showToast('No active chat', 'error'); return; }
        toggleArchive(currentSessionId);
    });

    // Rename button
    document.getElementById('renameBtn')?.addEventListener('click', (e) => {
        e.stopPropagation();
        openRenameModal();
    });

    // Rename modal
    document.getElementById('renameModalClose')?.addEventListener('click', closeRenameModal);
    document.getElementById('renameCancel')?.addEventListener('click', closeRenameModal);
    document.getElementById('renameSave')?.addEventListener('click', saveRename);
    document.getElementById('renameInput')?.addEventListener('keydown', (e) => {
        if (e.key === 'Enter') { e.preventDefault(); saveRename(); }
        if (e.key === 'Escape') closeRenameModal();
    });
    document.getElementById('renameModalOverlay')?.addEventListener('click', (e) => {
        if (e.target === e.currentTarget) closeRenameModal();
    });

    // Move to project: open modal or update labels
    document.getElementById('optionsBtn')?.addEventListener('click', () => {
        updatePinLabel();
        updateArchiveLabel();
    }, true); // capture phase to run before the existing listener hides menu

    moveToProjectBtn?.addEventListener('click', openMoveToProjectModal);

    moveProjectModalClose?.addEventListener('click', () => {
        moveProjectModalOverlay?.classList.add('hidden');
    });

    moveProjectModalOverlay?.addEventListener('click', (e) => {
        if (e.target === e.currentTarget) {
            moveProjectModalOverlay?.classList.add('hidden');
        }
    });

    // Attach button (UI stub with toast)
    // Attach button functionality is handled in setupEventListeners

    // Initial archived count
    updateArchivedCount();

    // API Keys logic
    document.getElementById('apiKeyBtn')?.addEventListener('click', () => {
        document.getElementById('apiKeyModalOverlay')?.classList.remove('hidden');
        fetchUserKeys();
    });

    document.getElementById('apiKeyModalClose')?.addEventListener('click', () => {
        document.getElementById('apiKeyModalOverlay')?.classList.add('hidden');
    });

    document.getElementById('apiKeyModalOverlay')?.addEventListener('click', (e) => {
        if (e.target === e.currentTarget) {
            document.getElementById('apiKeyModalOverlay')?.classList.add('hidden');
        }
    });

    document.getElementById('saveUserKeyBtn')?.addEventListener('click', saveUserKey);
    document.getElementById('saveDebuggerKeyBtn')?.addEventListener('click', saveDebuggerKey);

    // API Key Prompt Modal
    document.getElementById('apiKeyPromptModalClose')?.addEventListener('click', closeApiKeyPrompt);
    document.getElementById('apiKeyPromptCancel')?.addEventListener('click', closeApiKeyPrompt);
    document.getElementById('apiKeyPromptAdd')?.addEventListener('click', () => {
        closeApiKeyPrompt();
        document.getElementById('apiKeyModalOverlay')?.classList.remove('hidden');
        fetchUserKeys();
    });
    document.getElementById('apiKeyPromptModalOverlay')?.addEventListener('click', (e) => {
        if (e.target === e.currentTarget) closeApiKeyPrompt();
    });

    // Custom Delete Confirmation Modal
    document.getElementById('deleteConfirmCancel')?.addEventListener('click', () => {
        document.getElementById('deleteConfirmModalOverlay')?.classList.add('hidden');
        keyToDelete = null;
    });

    document.getElementById('deleteConfirmBtn')?.addEventListener('click', executeDeleteUserKey);

    document.getElementById('deleteConfirmModalOverlay')?.addEventListener('click', (e) => {
        if (e.target === e.currentTarget) {
            document.getElementById('deleteConfirmModalOverlay')?.classList.add('hidden');
            keyToDelete = null;
        }
    });
});

// Make globally available
window.deleteUserKey = deleteUserKey;
window.fetchUserKeys = fetchUserKeys;

// Make renderArchivedList globally available for inline onclick
window.renderArchivedList = renderArchivedList;
window.toggleArchive = toggleArchive;
