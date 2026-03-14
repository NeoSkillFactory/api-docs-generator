/* interactive.js — Client-side logic for API documentation */

function toggleEndpoint(id) {
    var body = document.getElementById('body-' + id);
    if (body) {
        body.style.display = body.style.display === 'none' ? 'block' : 'none';
    }
}

function switchTab(endpointId, lang) {
    var tabs = document.querySelectorAll('#tabs-' + endpointId + ' .tab-btn');
    tabs.forEach(function(btn) {
        btn.classList.remove('active');
        if (btn.textContent === lang) btn.classList.add('active');
    });
    var snippets = document.querySelectorAll('[id^="snippet-' + endpointId + '-"]');
    snippets.forEach(function(s) {
        s.style.display = 'none';
    });
    var active = document.getElementById('snippet-' + endpointId + '-' + lang);
    if (active) active.style.display = 'block';
}

function filterEndpoints() {
    var query = document.getElementById('search-input').value.toLowerCase();
    var endpoints = document.querySelectorAll('.endpoint');
    var navLinks = document.querySelectorAll('.nav-link');

    endpoints.forEach(function(ep) {
        var method = (ep.getAttribute('data-method') || '').toLowerCase();
        var path = (ep.getAttribute('data-path') || '').toLowerCase();
        var tag = (ep.getAttribute('data-tag') || '').toLowerCase();
        var visible = !query || method.indexOf(query) !== -1 || path.indexOf(query) !== -1 || tag.indexOf(query) !== -1;
        ep.style.display = visible ? 'block' : 'none';
    });

    navLinks.forEach(function(link) {
        var text = link.textContent.toLowerCase();
        link.style.display = !query || text.indexOf(query) !== -1 ? 'block' : 'none';
    });
}

function getAuthHeaders() {
    var headers = {};
    var bearerInput = document.getElementById('auth-bearer');
    if (bearerInput && bearerInput.value) {
        headers['Authorization'] = 'Bearer ' + bearerInput.value;
    }
    var apiKeyInput = document.getElementById('auth-apikey');
    if (apiKeyInput && apiKeyInput.value) {
        headers['X-API-Key'] = apiKeyInput.value;
    }
    return headers;
}

function updateAuth() {
    /* Auth values are read dynamically on each request */
}

function sendRequest(endpointId) {
    var ep = document.getElementById('endpoint-' + endpointId);
    if (!ep) return;

    var method = ep.getAttribute('data-method');
    var path = ep.getAttribute('data-path');
    var responseEl = document.getElementById('response-' + endpointId);
    responseEl.textContent = 'Sending request...';

    var baseUrl = document.querySelector('.base-url code');
    var url = (baseUrl ? baseUrl.textContent : '') + path;

    var fetchOpts = {
        method: method,
        headers: Object.assign({'Content-Type': 'application/json'}, getAuthHeaders())
    };

    fetch(url, fetchOpts)
        .then(function(res) {
            return res.text().then(function(text) {
                var status = res.status + ' ' + res.statusText;
                try {
                    var json = JSON.parse(text);
                    responseEl.textContent = status + '\n\n' + JSON.stringify(json, null, 2);
                } catch (e) {
                    responseEl.textContent = status + '\n\n' + text;
                }
            });
        })
        .catch(function(err) {
            responseEl.textContent = 'Error: ' + err.message + '\n\nMake sure the API server or mock server is running.';
        });
}
