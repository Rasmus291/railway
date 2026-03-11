// Tab switching for Amazon / Google search
document.querySelectorAll('.search-tab').forEach(function(tab) {
    tab.addEventListener('click', function() {
        document.querySelectorAll('.search-tab').forEach(function(t) {
            t.classList.remove('active');
        });
        tab.classList.add('active');

        var source = tab.getAttribute('data-source');
        var label = source === 'amazon' ? 'Amazon' : 'Google';
        var sourceEl = document.getElementById('search-source');
        if (sourceEl) sourceEl.textContent = label;
    });
});
