// @ts-nocheck
/* ═══════════════════════════════════════════════════════════════════
   Debate AI — Auth Page Logic
   ═══════════════════════════════════════════════════════════════════ */

const API_BASE = '';

// ── DOM Elements ───────────────────────────────────────────────────

const loginForm = document.getElementById('loginForm');
const signupForm = document.getElementById('signupForm');
const forgotForm = document.getElementById('forgotForm');
const loginTab = document.getElementById('loginTab');
const signupTab = document.getElementById('signupTab');
const authTabs = document.getElementById('authTabs');
const forgotPasswordLink = document.getElementById('forgotPasswordLink');
const backToLogin = document.getElementById('backToLogin');

// ── Check if already logged in ─────────────────────────────────────

document.addEventListener('DOMContentLoaded', () => {
    // Restore theme
    initTheme();

    const token = localStorage.getItem('auth_token');
    if (token) {
        // Verify token is still valid
        fetch(`${API_BASE}/auth/me`, {
            headers: { 'Authorization': `Bearer ${token}` },
        })
            .then(res => {
                if (res.ok) {
                    window.location.replace('/public/index.html');
                } else if (res.status === 401) {
                    localStorage.removeItem('auth_token');
                    localStorage.removeItem('auth_user');
                }
            })
            .catch(() => { });
    }
    setupEventListeners();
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

// ── Event Listeners ─────────────────────────────────────────────────

function setupEventListeners() {
    // Tab switching
    loginTab.addEventListener('click', () => switchTab('login'));
    signupTab.addEventListener('click', () => switchTab('signup'));

    // Forgot password
    forgotPasswordLink.addEventListener('click', showForgotPassword);
    backToLogin.addEventListener('click', () => switchTab('login'));

    // Form submissions
    loginForm.addEventListener('submit', handleLogin);
    signupForm.addEventListener('submit', handleSignup);
    forgotForm.addEventListener('submit', handleForgotPassword);

    // Theme toggle
    const themeToggle = document.getElementById('themeToggle');
    if (themeToggle) {
        themeToggle.addEventListener('click', toggleTheme);
    }
}

// ── Tab Switching ───────────────────────────────────────────────────

function switchTab(tab) {
    // Hide forgot form, show tabs
    authTabs.classList.remove('hidden');
    forgotForm.classList.add('hidden');

    // Clear errors
    clearErrors();

    if (tab === 'login') {
        loginTab.classList.add('active');
        signupTab.classList.remove('active');
        loginForm.classList.remove('hidden');
        signupForm.classList.add('hidden');
    } else {
        signupTab.classList.add('active');
        loginTab.classList.remove('active');
        signupForm.classList.remove('hidden');
        loginForm.classList.add('hidden');
    }
}

function showForgotPassword() {
    authTabs.classList.add('hidden');
    loginForm.classList.add('hidden');
    signupForm.classList.add('hidden');
    forgotForm.classList.remove('hidden');
    clearErrors();
}

// ── Login ───────────────────────────────────────────────────────────

async function handleLogin(e) {
    e.preventDefault();
    const email = document.getElementById('loginEmail').value.trim();
    const password = document.getElementById('loginPassword').value;
    const btn = document.getElementById('loginSubmitBtn');
    const errorEl = document.getElementById('loginError');

    clearErrors();
    setLoading(btn, true);

    try {
        const res = await fetch(`${API_BASE}/auth/login`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ email, password }),
        });

        const data = await res.json();

        if (!res.ok) {
            throw new Error(data.detail || 'Login failed');
        }

        // Save token and user info
        localStorage.setItem('auth_token', data.access_token);
        localStorage.setItem('auth_user', JSON.stringify(data.user));

        // Redirect to main app
        window.location.replace('/public/index.html');

    } catch (err) {
        showError(errorEl, err.message);
    } finally {
        setLoading(btn, false);
    }
}

// ── Signup ──────────────────────────────────────────────────────────

async function handleSignup(e) {
    e.preventDefault();
    const username = document.getElementById('signupUsername').value.trim();
    const email = document.getElementById('signupEmail').value.trim();
    const password = document.getElementById('signupPassword').value;
    const confirmPassword = document.getElementById('signupConfirmPassword').value;
    const securityQuestion = document.getElementById('securityQuestion').value;
    const securityAnswer = document.getElementById('securityAnswer').value.trim();
    const btn = document.getElementById('signupSubmitBtn');
    const errorEl = document.getElementById('signupError');

    clearErrors();

    // Client-side validation
    if (password !== confirmPassword) {
        showError(errorEl, 'Passwords do not match');
        return;
    }

    if (password.length < 6) {
        showError(errorEl, 'Password must be at least 6 characters');
        return;
    }

    setLoading(btn, true);

    try {
        const res = await fetch(`${API_BASE}/auth/register`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                username,
                email,
                password,
                security_question: securityQuestion,
                security_answer: securityAnswer,
            }),
        });

        const data = await res.json();

        if (!res.ok) {
            throw new Error(data.detail || 'Registration failed');
        }

        // Auto-login after signup
        localStorage.setItem('auth_token', data.access_token);
        localStorage.setItem('auth_user', JSON.stringify(data.user));

        window.location.replace('/public/index.html');

    } catch (err) {
        showError(errorEl, err.message);
    } finally {
        setLoading(btn, false);
    }
}

// ── Forgot Password ────────────────────────────────────────────────

let resetToken = null;

async function handleForgotPassword(e) {
    e.preventDefault();
    const email = document.getElementById('forgotEmail').value.trim();
    const securityAnswer = document.getElementById('forgotAnswer').value.trim();
    const btn = document.getElementById('forgotSubmitBtn');
    const errorEl = document.getElementById('forgotError');
    const successEl = document.getElementById('forgotSuccess');
    const newPasswordGroup = document.getElementById('newPasswordGroup');

    clearErrors();

    // Step 1: Verify security answer and get reset token
    if (!resetToken) {
        setLoading(btn, true);
        try {
            const res = await fetch(`${API_BASE}/auth/forgot-password`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ email, security_answer: securityAnswer }),
            });

            const data = await res.json();

            if (!res.ok) {
                throw new Error(data.detail || 'Verification failed');
            }

            resetToken = data.reset_token;
            newPasswordGroup.classList.remove('hidden');
            document.getElementById('newPassword').required = true;
            btn.querySelector('.btn-text').textContent = 'Set New Password';
            showSuccess(successEl, 'Security answer verified! Enter your new password.');

        } catch (err) {
            showError(errorEl, err.message);
        } finally {
            setLoading(btn, false);
        }
    }
    // Step 2: Reset password with the token
    else {
        const newPassword = document.getElementById('newPassword').value;
        if (!newPassword || newPassword.length < 6) {
            showError(errorEl, 'Password must be at least 6 characters');
            return;
        }

        setLoading(btn, true);
        try {
            const res = await fetch(`${API_BASE}/auth/reset-password`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ token: resetToken, new_password: newPassword }),
            });

            const data = await res.json();

            if (!res.ok) {
                throw new Error(data.detail || 'Reset failed');
            }

            showSuccess(successEl, 'Password reset successfully! Redirecting to login...');
            resetToken = null;

            setTimeout(() => {
                switchTab('login');
            }, 2000);

        } catch (err) {
            showError(errorEl, err.message);
        } finally {
            setLoading(btn, false);
        }
    }
}

// ── Utilities ───────────────────────────────────────────────────────

function togglePassword(inputId, btn) {
    const input = document.getElementById(inputId);
    if (input.type === 'password') {
        input.type = 'text';
        btn.innerHTML = '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M17.94 17.94A10.07 10.07 0 0112 20c-7 0-11-8-11-8a18.45 18.45 0 015.06-5.94M9.9 4.24A9.12 9.12 0 0112 4c7 0 11 8 11 8a18.5 18.5 0 01-2.16 3.19m-6.72-1.07a3 3 0 11-4.24-4.24"/><line x1="1" y1="1" x2="23" y2="23"/></svg>';
    } else {
        input.type = 'password';
        btn.innerHTML = '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z"/><circle cx="12" cy="12" r="3"/></svg>';
    }
}

function setLoading(btn, loading) {
    const text = btn.querySelector('.btn-text');
    const loader = btn.querySelector('.btn-loader');
    if (loading) {
        text.style.display = 'none';
        loader.style.display = 'inline-block';
        btn.disabled = true;
    } else {
        text.style.display = 'inline';
        loader.style.display = 'none';
        btn.disabled = false;
    }
}

function showError(el, message) {
    el.textContent = message;
    el.classList.add('visible');
}

function showSuccess(el, message) {
    el.textContent = message;
    el.classList.remove('hidden');
    el.classList.add('visible');
}

function clearErrors() {
    document.querySelectorAll('.auth-error').forEach(el => {
        el.textContent = '';
        el.classList.remove('visible');
    });
    document.querySelectorAll('.auth-success').forEach(el => {
        el.textContent = '';
        el.classList.add('hidden');
        el.classList.remove('visible');
    });
}
