// ======================
// ADMIN DASHBOARD JS
// ======================

document.addEventListener('DOMContentLoaded', function() {
    initializeSidebar();
    initializeNavbar();
    initializeModals();
    initializeDropdowns();
    initializeFormElements();
    initializeActionMenus();
});

// ======================
// SIDEBAR FUNCTIONALITY
// ======================

function initializeSidebar() {
    const hamburgerBtn = document.getElementById('hamburgerBtn');
    const sidebarToggle = document.getElementById('sidebarToggle');
    const sidebar = document.querySelector('.admin-sidebar');

    if (hamburgerBtn) {
        hamburgerBtn.addEventListener('click', function() {
            sidebar.classList.toggle('open');
        });
    }

    if (sidebarToggle) {
        sidebarToggle.addEventListener('click', function() {
            sidebar.classList.remove('open');
        });
    }

    // Close sidebar when clicking outside
    document.addEventListener('click', function(e) {
        if (window.innerWidth <= 1024) {
            if (!sidebar.contains(e.target) && !hamburgerBtn.contains(e.target)) {
                sidebar.classList.remove('open');
            }
        }
    });

    // Close sidebar on window resize
    window.addEventListener('resize', function() {
        if (window.innerWidth > 1024) {
            sidebar.classList.remove('open');
        }
    });
}

// ======================
// NAVBAR FUNCTIONALITY
// ======================

function initializeNavbar() {
    const notificationBtn = document.getElementById('notificationBtn');
    const notificationDropdown = document.getElementById('notificationDropdown');
    const profileBtn = document.getElementById('profileBtn');
    const profileDropdown = document.getElementById('profileDropdown');
    const searchInput = document.getElementById('searchInput');

    // Notification dropdown toggle
    if (notificationBtn && notificationDropdown) {
        notificationBtn.addEventListener('click', function(e) {
            e.stopPropagation();
            notificationDropdown.classList.toggle('active');
            if (profileDropdown) {
                profileDropdown.classList.remove('active');
            }
        });
    }

    // Profile dropdown toggle
    if (profileBtn && profileDropdown) {
        profileBtn.addEventListener('click', function(e) {
            e.stopPropagation();
            profileDropdown.classList.toggle('active');
            if (notificationDropdown) {
                notificationDropdown.classList.remove('active');
            }
        });
    }

    // Close dropdowns on outside click
    document.addEventListener('click', function() {
        if (notificationDropdown) {
            notificationDropdown.classList.remove('active');
        }
        if (profileDropdown) {
            profileDropdown.classList.remove('active');
        }
    });

    // Search functionality
    if (searchInput) {
        searchInput.addEventListener('input', function(e) {
            const searchTerm = e.target.value.toLowerCase();
            performSearch(searchTerm);
        });

        searchInput.addEventListener('keypress', function(e) {
            if (e.key === 'Enter') {
                e.preventDefault();
                performSearch(e.target.value);
            }
        });
    }
}

function performSearch(term) {
    console.log('Searching for:', term);
    // Implement search logic here
}

// ======================
// MODAL FUNCTIONALITY
// ======================

function initializeModals() {
    const modals = document.querySelectorAll('.modal');
    
    modals.forEach(modal => {
        const closeBtn = modal.querySelector('.modal-close');
        
        if (closeBtn) {
            closeBtn.addEventListener('click', function() {
                modal.classList.remove('active');
            });
        }

        modal.addEventListener('click', function(e) {
            if (e.target === modal) {
                modal.classList.remove('active');
            }
        });

        // Form submission
        const form = modal.querySelector('form');
        if (form) {
            form.addEventListener('submit', function(e) {
                e.preventDefault();
                handleFormSubmit(this, modal);
            });
        }
    });

    // Add button handlers
    const addProductBtn = document.getElementById('addProductBtn');
    if (addProductBtn) {
        addProductBtn.addEventListener('click', function() {
            const modal = document.getElementById('addProductModal');
            if (modal) {
                modal.classList.add('active');
            }
        });
    }

    const addCouponBtn = document.getElementById('addCouponBtn');
    if (addCouponBtn) {
        addCouponBtn.addEventListener('click', function() {
            const modal = document.getElementById('createCouponModal');
            if (modal) {
                modal.classList.add('active');
            }
        });
    }

    // Cancel buttons
    const cancelBtns = document.querySelectorAll('.btn-secondary[type="button"]');
    cancelBtns.forEach(btn => {
        btn.addEventListener('click', function() {
            const modal = this.closest('.modal');
            if (modal) {
                modal.classList.remove('active');
            }
        });
    });
}

function handleFormSubmit(form, modal) {
    const formData = new FormData(form);
    console.log('Form submitted:', Object.fromEntries(formData));
    
    // Close modal on successful submission
    setTimeout(function() {
        modal.classList.remove('active');
        form.reset();
        showNotification('Success', 'Data saved successfully', 'success');
    }, 500);
}

// ======================
// DROPDOWN FUNCTIONALITY
// ======================

function initializeDropdowns() {
    const dropdownSelects = document.querySelectorAll('.filter-select');
    
    dropdownSelects.forEach(select => {
        select.addEventListener('change', function() {
            console.log('Filter changed:', this.value);
        });
    });
}

// ======================
// ACTION MENUS
// ======================

function initializeActionMenus() {
    const actionBtns = document.querySelectorAll('.action-btn');
    
    actionBtns.forEach(btn => {
        btn.addEventListener('click', function(e) {
            e.stopPropagation();
            const menu = this.nextElementSibling;
            
            if (menu && menu.classList.contains('action-menu')) {
                // Close other menus
                document.querySelectorAll('.action-menu.active').forEach(m => {
                    if (m !== menu) {
                        m.classList.remove('active');
                    }
                });
                menu.classList.toggle('active');
            }
        });
    });

    // Close menus on outside click
    document.addEventListener('click', function() {
        document.querySelectorAll('.action-menu.active').forEach(menu => {
            menu.classList.remove('active');
        });
    });

    // Action menu items
    const actionMenuItems = document.querySelectorAll('.action-menu-item');
    actionMenuItems.forEach(item => {
        item.addEventListener('click', function(e) {
            if (!this.href || this.href === '#') {
                e.preventDefault();
                const text = this.textContent.trim();
                console.log('Action clicked:', text);
                
                if (text === 'Delete' || text.includes('Delete') || text.includes('Cancel')) {
                    if (confirm('Are you sure?')) {
                        console.log('Action confirmed:', text);
                    }
                }
            }
        });
    });
}

// ======================
// FORM ELEMENTS
// ======================

function initializeFormElements() {
    // Select all checkboxes
    const selectAllCheckboxes = document.querySelectorAll('.select-all');
    selectAllCheckboxes.forEach(checkbox => {
        checkbox.addEventListener('change', function() {
            const selectItems = this.closest('table').querySelectorAll('.select-item');
            selectItems.forEach(item => {
                item.checked = this.checked;
            });
        });
    });

    // Individual select items
    const selectItems = document.querySelectorAll('.select-item');
    selectItems.forEach(item => {
        item.addEventListener('change', function() {
            const table = this.closest('table');
            const selectAll = table.querySelector('.select-all');
            const allItems = table.querySelectorAll('.select-item');
            const allChecked = Array.from(allItems).every(i => i.checked);
            
            if (selectAll) {
                selectAll.checked = allChecked;
            }
        });
    });

    // Toggle switches
    const toggleSwitches = document.querySelectorAll('.toggle-switch input');
    toggleSwitches.forEach(toggle => {
        toggle.addEventListener('change', function() {
            console.log('Toggle switched:', this.checked);
        });
    });
}

// ======================
// SETTINGS PAGE
// ======================

document.addEventListener('DOMContentLoaded', function() {
    const settingsLinks = document.querySelectorAll('.settings-link');
    const settingsSections = document.querySelectorAll('.settings-section');

    if (settingsLinks.length > 0) {
        settingsLinks.forEach(link => {
            link.addEventListener('click', function(e) {
                if (this.href && this.href.includes('#')) {
                    e.preventDefault();
                    
                    // Remove active from all
                    settingsLinks.forEach(l => l.classList.remove('active'));
                    settingsSections.forEach(s => s.style.display = 'none');

                    // Add active to clicked
                    this.classList.add('active');

                    // Show section
                    const targetId = this.getAttribute('href').substring(1);
                    const targetSection = document.getElementById(targetId);
                    if (targetSection) {
                        targetSection.style.display = 'block';
                    }
                }
            });
        });
    }
});

// ======================
// FILTER AND SEARCH
// ======================

function filterTable(tableSelector, searchTerm) {
    const table = document.querySelector(tableSelector);
    if (!table) return;

    const rows = table.querySelectorAll('tbody tr');
    rows.forEach(row => {
        const text = row.textContent.toLowerCase();
        row.style.display = text.includes(searchTerm.toLowerCase()) ? '' : 'none';
    });
}

// ======================
// NOTIFICATION SYSTEM
// ======================

function showNotification(title, message, type = 'info') {
    console.log(`[${type.toUpperCase()}] ${title}: ${message}`);
    // Implement toast notification here
}

// ======================
// PAGINATION
// ======================

function initializePagination() {
    const paginationBtns = document.querySelectorAll('.pagination-btn');
    paginationBtns.forEach(btn => {
        btn.addEventListener('click', function() {
            if (!this.disabled) {
                console.log('Page changed');
            }
        });
    });
}

// ======================
// ANALYTICS CHARTS
// ======================

function initializeCharts() {
    const dateRangeBtns = document.querySelectorAll('.date-range-selector .date-btn');
    dateRangeBtns.forEach(btn => {
        btn.addEventListener('click', function() {
            dateRangeBtns.forEach(b => b.classList.remove('active'));
            this.classList.add('active');
            console.log('Date range changed');
        });
    });

    const chartBtns = document.querySelectorAll('.chart-actions .chart-btn');
    chartBtns.forEach(btn => {
        btn.addEventListener('click', function() {
            const container = this.closest('.chart-actions');
            container.querySelectorAll('.chart-btn').forEach(b => b.classList.remove('active'));
            this.classList.add('active');
            console.log('Chart type changed');
        });
    });
}

initializePagination();
initializeCharts();

// ======================
// UTILITY FUNCTIONS
// ======================

function debounce(func, wait) {
    let timeout;
    return function executedFunction(...args) {
        const later = () => {
            clearTimeout(timeout);
            func(...args);
        };
        clearTimeout(timeout);
        timeout = setTimeout(later, wait);
    };
}

function throttle(func, limit) {
    let inThrottle;
    return function(...args) {
        if (!inThrottle) {
            func.apply(this, args);
            inThrottle = true;
            setTimeout(() => inThrottle = false, limit);
        }
    };
}

// ======================
// KEYBOARD SHORTCUTS
// ======================

document.addEventListener('keydown', function(e) {
    // Ctrl/Cmd + K for search
    if ((e.ctrlKey || e.metaKey) && e.key === 'k') {
        e.preventDefault();
        const searchInput = document.getElementById('searchInput');
        if (searchInput) {
            searchInput.focus();
        }
    }

    // Escape to close modals
    if (e.key === 'Escape') {
        document.querySelectorAll('.modal.active').forEach(modal => {
            modal.classList.remove('active');
        });
        document.querySelectorAll('.action-menu.active').forEach(menu => {
            menu.classList.remove('active');
        });
        document.querySelectorAll('.dropdown.active').forEach(dropdown => {
            dropdown.classList.remove('active');
        });
    }
});

// ======================
// SMOOTH SCROLLING
// ======================

document.querySelectorAll('a[href^="#"]').forEach(anchor => {
    anchor.addEventListener('click', function (e) {
        e.preventDefault();
        const target = document.querySelector(this.getAttribute('href'));
        if (target) {
            target.scrollIntoView({
                behavior: 'smooth',
                block: 'start'
            });
        }
    });
});

// ======================
// TABLE SORTING
// ======================

function initializeTableSorting() {
    const headers = document.querySelectorAll('table th');
    headers.forEach(header => {
        header.style.cursor = 'pointer';
        header.addEventListener('click', function() {
            const column = this.cellIndex;
            const table = this.closest('table');
            const tbody = table.querySelector('tbody');
            const rows = Array.from(tbody.querySelectorAll('tr'));

            rows.sort((a, b) => {
                const aValue = a.cells[column].textContent;
                const bValue = b.cells[column].textContent;
                return aValue.localeCompare(bValue);
            });

            tbody.innerHTML = '';
            rows.forEach(row => tbody.appendChild(row));
        });
    });
}

initializeTableSorting();

// ======================
// LOCAL STORAGE
// ======================

function saveUserPreference(key, value) {
    localStorage.setItem(`admin_${key}`, JSON.stringify(value));
}

function getUserPreference(key, defaultValue) {
    const value = localStorage.getItem(`admin_${key}`);
    return value ? JSON.parse(value) : defaultValue;
}

// ======================
// DARK MODE TOGGLE
// ======================

function initializeDarkMode() {
    const savedMode = getUserPreference('darkMode', true);
    if (!savedMode) {
        document.body.classList.add('light-mode');
    }
}

initializeDarkMode();

// ======================
// RESPONSIVE SIDEBAR
// ======================

window.addEventListener('resize', debounce(function() {
    const sidebar = document.querySelector('.admin-sidebar');
    if (window.innerWidth > 1024) {
        sidebar.classList.remove('open');
    }
}, 250));

// ======================
// READY STATE
// ======================

console.log('Admin Dashboard JS Loaded Successfully');
