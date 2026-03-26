(function () {
    const publicPages = ['/public/auth.html', '/public/pricing.html'];
    const isPublic = publicPages.some(page => window.location.pathname.endsWith(page));
    const token = localStorage.getItem('auth_token');

    function checkAuth() {
        const hasToken = !!localStorage.getItem('auth_token');
        const currentPath = window.location.pathname.replace(/\/$/, "");

        const isPublic = publicPages.some(page => currentPath.endsWith(page.replace(/\/$/, "")));

        if (!hasToken && !isPublic) {
            // Protected page, no token -> redirect to login
            window.location.replace('/public/auth.html');
        } else if (hasToken && currentPath.endsWith('/public/auth.html')) {
            // Login page, but user already has token -> redirect to dashboard
            window.location.replace('/public/index.html');
        }
    }

    // Initial check
    checkAuth();

    // Handle back button / BFCache
    window.addEventListener('pageshow', (event) => {
        if (event.persisted) {
            checkAuth();
        }
    });

    // Also check on storage changes (e.g. logout in another tab)
    window.addEventListener('storage', (event) => {
        if (event.key === 'auth_token' && !event.newValue) {
            checkAuth();
        }
    });
})();
