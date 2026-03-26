// @ts-nocheck
/* ═══════════════════════════════════════════════════════════════════
   Debate AI — Pricing Page JavaScript
   Handles: geo-detection, price rendering, billing toggle,
            conditional UPI display, FAQ accordion, tax notes
   ═══════════════════════════════════════════════════════════════════ */

'use strict';

// ── Price Config ────────────────────────────────────────────────────
// All amounts are in the smallest readable unit (e.g. ₹299, not paise)
// ppp: purchasing-power parity factor relative to USD baseline

const PRICE_CONFIG = {
    IN: {
        label: 'India',
        flag: '🇮🇳',
        currency: 'INR',
        symbol: '₹',
        locale: 'en-IN',
        decimals: 0,
        upiEnabled: true,
        taxNote: '+ 18% GST added at checkout. GST invoice provided.',
        plans: {
            free: { monthly: 0, annual: 0 },
            pro: { monthly: 299, annual: 249 },
            team: { monthly: 799, annual: 649 },
        },
        paymentMethods: ['upi', 'card'],
    },
    US: {
        label: 'United States',
        flag: '🇺🇸',
        currency: 'USD',
        symbol: '$',
        locale: 'en-US',
        decimals: 0,
        upiEnabled: false,
        taxNote: 'Prices shown exclude applicable sales tax, which varies by state.',
        plans: {
            free: { monthly: 0, annual: 0 },
            pro: { monthly: 12, annual: 9 },
            team: { monthly: 29, annual: 24 },
        },
        paymentMethods: ['card'],
    },
    EU: {
        label: 'European Union',
        flag: '🇪🇺',
        currency: 'EUR',
        symbol: '€',
        locale: 'de-DE',
        decimals: 0,
        upiEnabled: false,
        taxNote: 'Prices exclude VAT. VAT is calculated and displayed at checkout based on your EU member state.',
        plans: {
            free: { monthly: 0, annual: 0 },
            pro: { monthly: 10, annual: 8 },
            team: { monthly: 25, annual: 20 },
        },
        paymentMethods: ['card', 'sepa'],
    },
    ROW: {
        label: 'Global',
        flag: '🌍',
        currency: 'USD',
        symbol: '$',
        locale: 'en-US',
        decimals: 0,
        upiEnabled: false,
        taxNote: 'Prices shown in USD. Local taxes may apply depending on your country.',
        plans: {
            free: { monthly: 0, annual: 0 },
            pro: { monthly: 9, annual: 7 },
            team: { monthly: 22, annual: 18 },
        },
        paymentMethods: ['card'],
    },
};

// ── Payment Method Metadata ─────────────────────────────────────────

const PAYMENT_METHOD_META = {
    upi: {
        icon: '📱',
        name: 'UPI',
        desc: 'Google Pay, PhonePe, Paytm, BHIM & all UPI apps',
        badge: 'india',
        badgeText: 'India only',
    },
    card: {
        icon: '💳',
        name: 'Credit / Debit Card',
        desc: 'Visa, Mastercard, Amex, RuPay and more',
        badge: 'global',
        badgeText: 'Global',
    },
    sepa: {
        icon: '🏦',
        name: 'SEPA Bank Transfer',
        desc: 'Direct bank debit for EU accounts',
        badge: 'global',
        badgeText: 'EU',
    },
};

// ── State ───────────────────────────────────────────────────────────

let currentCountry = 'IN';
let currentBilling = 'annual';

// ── DOM References ──────────────────────────────────────────────────

const countrySelect = document.getElementById('countrySelect');
const countryFlag = document.getElementById('countryFlag');
const billingToggle = document.getElementById('billingToggle');
const taxNote = document.getElementById('taxNote');
const paymentGrid = document.getElementById('paymentMethodsGrid');
const paymentSub = document.getElementById('paymentSub');
const footerLocation = document.getElementById('footer-location');

// ── Geo Detection ───────────────────────────────────────────────────

function detectCountry() {
    // 1. Check URL param override first (e.g. ?country=US)
    const urlParams = new URLSearchParams(window.location.search);
    const urlCountry = urlParams.get('country')?.toUpperCase();
    if (urlCountry && PRICE_CONFIG[urlCountry]) return urlCountry;

    // 2. Check localStorage for previous user choice
    const savedCountry = localStorage.getItem('debate_ai_country');
    if (savedCountry && PRICE_CONFIG[savedCountry]) return savedCountry;

    // 3. Try to guess from browser locale
    const lang = navigator.language || 'en-US';
    if (lang.endsWith('-IN')) return 'IN';
    if (lang.endsWith('-US')) return 'US';
    if (['de', 'fr', 'it', 'es', 'nl', 'pl', 'pt-PT', 'sv', 'da', 'fi', 'nb', 'el'].some(l => lang.startsWith(l))) return 'EU';

    // 4. Default fallback
    return 'ROW';

    // ── Production note ─────────────────────────────────────────────
    // In production, replace step 3 with a call to your geo endpoint:
    // const res = await fetch('/api/geo');
    // const { country } = await res.json();
    // Then map to PRICE_CONFIG keys (IN, US, EU, ROW).
}

// ── Render Prices ───────────────────────────────────────────────────

function formatAmount(amount, config) {
    if (amount === 0) return '0';
    return new Intl.NumberFormat(config.locale, {
        minimumFractionDigits: config.decimals,
        maximumFractionDigits: config.decimals,
    }).format(amount);
}

function animatePriceChange(elementId, newValue) {
    const el = document.getElementById(elementId);
    if (!el) return;
    el.closest('.plan-price-wrap')?.classList.add('price-updating');
    setTimeout(() => {
        el.textContent = newValue;
        el.closest('.plan-price-wrap')?.classList.remove('price-updating');
    }, 180);
}

function renderPrices() {
    const config = PRICE_CONFIG[currentCountry];
    const billing = currentBilling;

    // ── Free ────────────────────────────────────────────────────────
    document.getElementById('free-currency').textContent = config.symbol;
    document.getElementById('free-amount').textContent = '0';

    // ── Pro ─────────────────────────────────────────────────────────
    const proPrice = config.plans.pro[billing];
    const proOriginal = config.plans.pro.monthly;

    document.getElementById('pro-currency').textContent = config.symbol;
    animatePriceChange('pro-amount', formatAmount(proPrice, config));

    const proOld = document.getElementById('pro-old-amount');
    if (billing === 'annual' && proOriginal > proPrice) {
        proOld.textContent = formatAmount(proOriginal, config);
        proOld.style.display = 'inline';
    } else {
        proOld.style.display = 'none';
    }

    document.getElementById('pro-period').textContent =
        billing === 'annual' ? '/month, billed annually' : '/month';

    // ── Team ─────────────────────────────────────────────────────────
    const teamPrice = config.plans.team[billing];
    const teamOriginal = config.plans.team.monthly;

    document.getElementById('team-currency').textContent = config.symbol;
    animatePriceChange('team-amount', formatAmount(teamPrice, config));

    const teamOld = document.getElementById('team-old-amount');
    if (billing === 'annual' && teamOriginal > teamPrice) {
        teamOld.textContent = formatAmount(teamOriginal, config);
        teamOld.style.display = 'inline';
    } else {
        teamOld.style.display = 'none';
    }

    document.getElementById('team-period').textContent =
        billing === 'annual' ? '/seat/month, billed annually' : '/seat/month';

    // ── CTA labels ──────────────────────────────────────────────────
    document.getElementById('pro-cta').innerHTML = `
        Get Pro &nbsp;·&nbsp; ${config.symbol}${formatAmount(proPrice, config)}/mo
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
            <path d="M5 12h14M12 5l7 7-7 7"/>
        </svg>`;

    document.getElementById('team-cta').innerHTML = `
        Start Team &nbsp;·&nbsp; ${config.symbol}${formatAmount(teamPrice, config)}/seat
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
            <path d="M5 12h14M12 5l7 7-7 7"/>
        </svg>`;
}

// ── Render Payment Badges on plan cards ────────────────────────────

function renderPaymentBadgesOnCards() {
    const config = PRICE_CONFIG[currentCountry];
    const methods = config.paymentMethods;

    ['pro-payment-badges', 'team-payment-badges'].forEach(id => {
        const container = document.getElementById(id);
        if (!container) return;
        container.innerHTML = methods.map(m => {
            const meta = PAYMENT_METHOD_META[m];
            if (!meta) return '';
            return `<span class="payment-badge ${m}" title="${meta.desc}">${meta.name}</span>`;
        }).join('');
    });
}

// ── Render Payment Methods section ─────────────────────────────────

function renderPaymentSection() {
    const config = PRICE_CONFIG[currentCountry];
    const methods = config.paymentMethods;

    paymentSub.textContent = config.upiEnabled
        ? `We support Credit/Debit Cards and UPI — the most popular payment method in India`
        : `We support secure card payments via Stripe — Visa, Mastercard, and Amex accepted`;

    paymentGrid.innerHTML = '';

    methods.forEach((method, i) => {
        const meta = PAYMENT_METHOD_META[method];
        if (!meta) return;
        const card = document.createElement('div');
        card.className = 'payment-method-card';
        card.style.animationDelay = `${i * 0.1}s`;
        card.innerHTML = `
            <div class="pm-icon">${meta.icon}</div>
            <div class="pm-name">${meta.name}</div>
            <div class="pm-desc">${meta.desc}</div>
            <span class="pm-badge ${meta.badge}">${meta.badgeText}</span>`;
        paymentGrid.appendChild(card);
    });
}

// ── Render Tax Note ─────────────────────────────────────────────────

function renderTaxNote() {
    const config = PRICE_CONFIG[currentCountry];
    taxNote.innerHTML = `<strong>Tax:</strong> ${config.taxNote}`;
}

// ── Footer location line ─────────────────────────────────────────────

function renderFooter() {
    const config = PRICE_CONFIG[currentCountry];
    footerLocation.textContent = `${config.flag} Prices shown in ${config.currency} for ${config.label}`;
}

// ── UPI FAQ visibility ───────────────────────────────────────────────

function renderUPIFaq() {
    const config = PRICE_CONFIG[currentCountry];
    const faqUpi = document.getElementById('faq-upi');
    if (faqUpi) {
        faqUpi.style.display = config.upiEnabled ? '' : 'none';
    }
}

// ── Full re-render ───────────────────────────────────────────────────

function applyCountry(countryCode) {
    currentCountry = countryCode;
    localStorage.setItem('debate_ai_country', countryCode);

    const config = PRICE_CONFIG[countryCode];

    // Update flag in pill
    countryFlag.textContent = config.flag;

    // Sync select
    countrySelect.value = countryCode;

    renderPrices();
    renderPaymentBadgesOnCards();
    renderPaymentSection();
    renderTaxNote();
    renderFooter();
    renderUPIFaq();
}

// ── Billing toggle ───────────────────────────────────────────────────

function applyBilling(billing) {
    currentBilling = billing;

    document.querySelectorAll('.toggle-opt').forEach(btn => {
        btn.classList.toggle('active', btn.dataset.billing === billing);
    });

    renderPrices();
}

// ── FAQ Accordion ────────────────────────────────────────────────────

function toggleFaq(id) {
    const item = document.getElementById(id);
    if (!item) return;
    const isOpen = item.classList.contains('open');
    // Close all
    document.querySelectorAll('.faq-item.open').forEach(el => el.classList.remove('open'));
    // Open clicked (toggle)
    if (!isOpen) item.classList.add('open');
}

// Make toggleFaq available globally (called from inline onclick)
window.toggleFaq = toggleFaq;

// ── Nav scroll effect ────────────────────────────────────────────────

window.addEventListener('scroll', () => {
    const nav = document.getElementById('mainNav');
    if (window.scrollY > 20) {
        nav.style.borderBottomColor = 'rgba(255,255,255,0.1)';
    } else {
        nav.style.borderBottomColor = '';
    }
}, { passive: true });

// ── Event Listeners ──────────────────────────────────────────────────

// Country select change
countrySelect.addEventListener('change', (e) => {
    applyCountry(e.target.value);
});

// Billing toggle
billingToggle.addEventListener('click', (e) => {
    const btn = e.target.closest('.toggle-opt');
    if (!btn) return;
    const billing = btn.dataset.billing;
    if (billing) applyBilling(billing);
});

// Smooth scroll for anchor links
document.querySelectorAll('a[href^="#"]').forEach(link => {
    link.addEventListener('click', (e) => {
        const target = document.querySelector(link.getAttribute('href'));
        if (target) {
            e.preventDefault();
            target.scrollIntoView({ behavior: 'smooth', block: 'start' });
        }
    });
});

// ── Auth Handling ───────────────────────────────────────────────────

function isLoggedIn() {
    return localStorage.getItem('auth_token') !== null;
}

function checkAuthUI() {
    if (isLoggedIn()) {
        const navLogin = document.getElementById('navLogin');
        const navSignup = document.getElementById('navSignup');
        const finalCtaStart = document.getElementById('finalCtaStart');
        const freeCta = document.getElementById('free-cta');

        if (navLogin) navLogin.style.display = 'none';

        if (navSignup) {
            navSignup.textContent = 'Go to Dashboard';
            navSignup.href = '/public/index.html';
        }

        if (finalCtaStart) {
            finalCtaStart.textContent = 'Go to Dashboard';
            finalCtaStart.href = '/public/index.html';
        }

        if (freeCta) {
            freeCta.href = '/public/index.html';
            freeCta.innerHTML = `
                Go to Dashboard
                <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                    <path d="M5 12h14M12 5l7 7-7 7" />
                </svg>`;
        }
    }
}

// ── Init ─────────────────────────────────────────────────────────────

(function init() {
    const detected = detectCountry();
    applyCountry(detected);
    applyBilling('annual');
    checkAuthUI();

    // Open first FAQ by default
    const firstFaq = document.querySelector('.faq-item');
    if (firstFaq) firstFaq.classList.add('open');
})();
