/* DevSecOps Arena — main.js */

// ── Auto-dismiss flash messages ─────────────────────────────────────────────
document.querySelectorAll('.flash').forEach(el => {
    setTimeout(() => el.style.opacity = '0', 4000);
    setTimeout(() => el.remove(), 4500);
});

// ── Navbar scroll shadow ─────────────────────────────────────────────────────
const nav = document.getElementById('main-nav');
if (nav) {
    window.addEventListener('scroll', () => {
        nav.style.boxShadow = window.scrollY > 10
            ? '0 4px 24px rgba(0,0,0,0.4)'
            : 'none';
    }, { passive: true });
}

// ── Animate stat values on scroll ────────────────────────────────────────────
function animateValue(el, end, duration = 800) {
    const start = 0;
    const range = end - start;
    const startTime = performance.now();
    const update = (currentTime) => {
        const elapsed = currentTime - startTime;
        const progress = Math.min(elapsed / duration, 1);
        const eased = 1 - Math.pow(1 - progress, 3);
        el.textContent = Math.round(start + range * eased);
        if (progress < 1) requestAnimationFrame(update);
    };
    requestAnimationFrame(update);
}

const statObserver = new IntersectionObserver((entries) => {
    entries.forEach(entry => {
        if (entry.isIntersecting) {
            const el = entry.target;
            const val = parseFloat(el.textContent.replace(/[^0-9.]/g, ''));
            if (!isNaN(val) && val > 0) animateValue(el, Math.round(val));
            statObserver.unobserve(el);
        }
    });
}, { threshold: 0.5 });

document.querySelectorAll('.stat-value').forEach(el => statObserver.observe(el));

// ── XP progress bar entrance animation ───────────────────────────────────────
window.addEventListener('DOMContentLoaded', () => {
    const xpBar = document.getElementById('xp-bar');
    if (xpBar) {
        const target = xpBar.style.width;
        xpBar.style.width = '0%';
        setTimeout(() => { xpBar.style.width = target; }, 200);
    }
});

// ── Make scenario cards clickable ─────────────────────────────────────────────
document.addEventListener('DOMContentLoaded', () => {
    document.querySelectorAll('.scenario-card').forEach(card => {
        card.addEventListener('click', (e) => {
            // Find the Play button link inside the card
            const playBtn = card.querySelector('.btn-primary[href*="/game/play/"]');
            if (playBtn) {
                window.location.href = playBtn.href;
            }
        });
    });
});
