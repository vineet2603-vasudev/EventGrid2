/**
 * EventGrid Application JavaScript
 * Clean, lightweight, professional UI interactions.
 */

document.addEventListener('DOMContentLoaded', function () {
    // 1. Mobile Sidebar Navigation Toggle
    const sidebarToggle = document.getElementById('sidebarToggle');
    const sidebar = document.getElementById('appSidebar');
    const backdrop = document.getElementById('sidebarBackdrop');

    function openSidebar() {
        if (sidebar) sidebar.classList.add('show');
        if (backdrop) backdrop.classList.add('show');
        document.body.style.overflow = 'hidden';
    }

    function closeSidebar() {
        if (sidebar) sidebar.classList.remove('show');
        if (backdrop) backdrop.classList.remove('show');
        document.body.style.overflow = '';
    }

    if (sidebarToggle) {
        sidebarToggle.addEventListener('click', function (e) {
            e.preventDefault();
            if (sidebar && sidebar.classList.contains('show')) {
                closeSidebar();
            } else {
                openSidebar();
            }
        });
    }

    if (backdrop) {
        backdrop.addEventListener('click', closeSidebar);
    }

    // Close mobile sidebar on window resize if expanded
    window.addEventListener('resize', function () {
        if (window.innerWidth >= 992 && sidebar && sidebar.classList.contains('show')) {
            closeSidebar();
        }
    });

    // 2. Confirmation Dialog for Destructive Actions
    document.querySelectorAll('[data-confirm]').forEach(function (element) {
        element.addEventListener('click', function (e) {
            const message = this.getAttribute('data-confirm') || 'Are you sure you want to proceed with this action?';
            if (!confirm(message)) {
                e.preventDefault();
            }
        });
    });

    // 3. Dynamic Progress Bar Width Resolver (prevents CSS template warnings)
    document.querySelectorAll('.progress-bar[data-progress]').forEach(function (bar) {
        const rate = bar.getAttribute('data-progress');
        if (rate !== null && rate !== '') {
            bar.style.width = rate + '%';
        }
    });

    // 4. Auto-dismiss flash alerts after 5 seconds
    const alerts = document.querySelectorAll('.alert:not(.alert-permanent)');
    alerts.forEach(function (alert) {
        setTimeout(function () {
            const bsAlert = (typeof bootstrap !== 'undefined' && bootstrap.Alert) ? bootstrap.Alert.getInstance(alert) : null;
            if (bsAlert) {
                bsAlert.close();
            } else {
                alert.style.transition = 'opacity 0.3s ease';
                alert.style.opacity = '0';
                setTimeout(function () {
                    if (alert.parentNode) alert.parentNode.removeChild(alert);
                }, 300);
            }
        }, 5000);
    });

    // 5. Click-to-copy for credential pills
    document.querySelectorAll('[data-copy]').forEach(function (pill) {
        pill.style.cursor = 'pointer';
        pill.addEventListener('click', function () {
            const text = this.getAttribute('data-copy');
            if (navigator.clipboard) {
                navigator.clipboard.writeText(text).then(() => {
                    const original = pill.textContent;
                    pill.textContent = 'Copied!';
                    setTimeout(() => { pill.textContent = original; }, 1500);
                }).catch(() => {});
            }
        });
    });

    // 6. Initialize Bootstrap Tooltips if available
    if (typeof bootstrap !== 'undefined' && bootstrap.Tooltip) {
        const tooltipTriggerList = [].slice.call(document.querySelectorAll('[data-bs-toggle="tooltip"]'));
        tooltipTriggerList.map(function (tooltipTriggerEl) {
            return new bootstrap.Tooltip(tooltipTriggerEl);
        });
    }
});
