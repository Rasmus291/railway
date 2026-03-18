// Filter Presets — save and restore named filter configurations per page
// Usage: each page exposes window.pageFilterSetup = { getFilters(), applyFilters(obj) }
// A "💾 Preset speichern" button calls window.saveCurrentFilterPreset()
(function () {
    var STORAGE_KEY = 'marketradar_filter_presets';
    var PENDING_KEY = 'marketradar_filter_pending';

    // ── Storage helpers ──
    function getPresets() {
        try { return JSON.parse(localStorage.getItem(STORAGE_KEY) || '[]'); }
        catch (e) { return []; }
    }
    function savePresets(presets) {
        localStorage.setItem(STORAGE_KEY, JSON.stringify(presets));
    }
    function generateId() {
        return Date.now().toString(36) + Math.random().toString(36).slice(2, 7);
    }
    function currentPath() {
        return window.location.pathname;
    }

    function isProductsPage() {
        return currentPath() === '/products/';
    }

    // ── Render presets into products page sidebar ──
    function renderSidebar() {
        var pageContainer = document.getElementById('page-filter-presets-list');
        var container = pageContainer;
        if (!container) return;

        var presets = getPresets();
        presets = presets.filter(function (preset) { return preset.page === currentPath(); });

        if (presets.length === 0) {
            var emptyStyle = 'padding:0.25rem 0.25rem;font-size:0.78rem;color:#888;font-style:italic;';
            container.innerHTML =
                '<div style="' + emptyStyle + '">' +
                    'Noch keine Presets gespeichert' +
                '</div>';
            return;
        }

        container.innerHTML = '';
        presets.forEach(function (preset) {
            var item = document.createElement('div');
            item.className = 'sidebar-preset-item';

            // Icon based on page
            var icon = '📌';
            if (preset.page && preset.page.indexOf('explorer') !== -1) icon = '🔎';
            else if (preset.page && preset.page.indexOf('products') !== -1) icon = '📦';

            var link = document.createElement('span');
            link.className = 'sidebar-preset-link';
            link.textContent = icon + ' ' + preset.name;

            // Build tooltip from filters
            var filterSummary = Object.entries(preset.filters || {})
                .filter(function (kv) { return kv[1]; })
                .map(function (kv) { return kv[1]; })
                .join(' · ');
            link.title = (preset.page || '') + (filterSummary ? '\n' + filterSummary : '');

            var delBtn = document.createElement('button');
            delBtn.className = 'sidebar-preset-delete';
            delBtn.textContent = '×';
            delBtn.title = 'Preset löschen';

            item.appendChild(link);
            item.appendChild(delBtn);
            container.appendChild(item);

            link.addEventListener('click', function () { applyPreset(preset); });
            delBtn.addEventListener('click', function (e) {
                e.stopPropagation();
                if (confirm('Preset "' + preset.name + '" löschen?')) {
                    deletePreset(preset.id);
                }
            });
        });
    }

    // ── Apply a preset ──
    function applyPreset(preset) {
        if (currentPath() === preset.page) {
            applyFiltersNow(preset);
        } else {
            // Store pending preset, navigate to target page
            localStorage.setItem(PENDING_KEY, JSON.stringify({ id: preset.id }));
            window.location.pathname = preset.page;
        }
    }

    function applyFiltersNow(preset) {
        var setup = window.pageFilterSetup;
        if (setup && typeof setup.applyFilters === 'function') {
            setup.applyFilters(preset.filters || {});
        } else {
            // Generic fallback: set each element by ID
            Object.keys(preset.filters || {}).forEach(function (id) {
                var el = document.getElementById(id);
                if (el) el.value = preset.filters[id];
            });
        }
    }

    // ── Save current filters ──
    window.saveCurrentFilterPreset = function () {
        if (!isProductsPage()) {
            alert('Filter-Presets sind aktuell nur auf der Produkte-Seite verfügbar.');
            return;
        }
        var setup = window.pageFilterSetup;
        if (!setup || typeof setup.getFilters !== 'function') {
            alert('Auf dieser Seite sind keine speicherbaren Filter verfügbar.');
            return;
        }
        var suggested = 'Filter ' + new Date().toLocaleDateString('de-DE');
        var name = prompt('Name für diesen Filter-Preset:', suggested);
        if (!name || !name.trim()) return;

        var filters = setup.getFilters();
        // Skip empty values for cleaner storage
        var cleanFilters = {};
        Object.keys(filters).forEach(function (k) {
            if (filters[k] !== '' && filters[k] !== null && filters[k] !== undefined) {
                cleanFilters[k] = filters[k];
            }
        });

        var presets = getPresets();
        presets.unshift({
            id: generateId(),
            name: name.trim(),
            page: currentPath(),
            filters: cleanFilters,
            created: new Date().toISOString().slice(0, 10)
        });
        savePresets(presets);
        renderSidebar();

        // Brief visual feedback on the sidebar item
        var list = document.getElementById('page-filter-presets-list');
        if (list && list.firstChild) {
            list.firstChild.style.background = 'rgba(208,120,33,0.3)';
            setTimeout(function () {
                if (list.firstChild) list.firstChild.style.background = '';
            }, 800);
        }
    };

    // ── Delete preset ──
    function deletePreset(id) {
        var presets = getPresets().filter(function (p) { return p.id !== id; });
        savePresets(presets);
        renderSidebar();
    }

    // ── Check for pending preset (after cross-page navigation) ──
    function checkPendingPreset() {
        var pending = null;
        try { pending = JSON.parse(localStorage.getItem(PENDING_KEY)); }
        catch (e) {}
        if (!pending) return;
        localStorage.removeItem(PENDING_KEY);

        var presets = getPresets();
        var preset = presets.find(function (p) { return p.id === pending.id; });
        if (!preset) return;

        // Wait for the page to finish initializing its filter dropdowns
        setTimeout(function () {
            applyFiltersNow(preset);
        }, 500);
    }

    // ── Init ──
    document.addEventListener('DOMContentLoaded', function () {
        renderSidebar();
        checkPendingPreset();
    });
})();
