/**
 * AI Code Review Bot — Dashboard Logic
 */
const API = '';
const reviewBtn = document.getElementById('reviewBtn');
const repoInput = document.getElementById('repoInput');
const prInput = document.getElementById('prInput');
const postToGithub = document.getElementById('postToGithub');
const reviewLoading = document.getElementById('reviewLoading');
const reviewResult = document.getElementById('reviewResult');

document.addEventListener('DOMContentLoaded', () => {
    reviewBtn.addEventListener('click', runReview);
    loadStats();
    loadHistory();
});

async function runReview() {
    const repo = repoInput.value.trim();
    const pr = parseInt(prInput.value);
    if (!repo || !pr) { alert('Enter repo and PR number.'); return; }
    reviewBtn.disabled = true;
    reviewLoading.style.display = 'flex';
    reviewResult.style.display = 'none';
    try {
        const res = await fetch(`${API}/api/review`, {
            method: 'POST', headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ repo, pr_number: pr, post_to_github: postToGithub.checked }),
        });
        if (!res.ok) { const e = await res.json(); throw new Error(e.detail || 'Failed'); }
        displayResult(await res.json());
        loadStats(); loadHistory();
    } catch (err) { alert('Review failed: ' + err.message); }
    reviewBtn.disabled = false;
    reviewLoading.style.display = 'none';
}

function displayResult(data) {
    reviewResult.style.display = 'block';
    const badge = document.getElementById('assessmentBadge');
    badge.textContent = data.overall_assessment.replace('_', ' ').toUpperCase();
    badge.className = `assessment-badge ${data.overall_assessment}`;
    document.getElementById('resultTitle').textContent = `PR #${prInput.value} Review`;
    document.getElementById('resultMeta').textContent = repoInput.value;
    document.getElementById('resultSummary').textContent = data.summary;
    document.getElementById('rCritical').textContent = data.critical;
    document.getElementById('rWarning').textContent = data.warnings;
    document.getElementById('rInfo').textContent = data.info;
    document.getElementById('rTokens').textContent = data.tokens_used.toLocaleString();
    document.getElementById('rCost').textContent = data.estimated_cost;
    const fr = document.getElementById('fileReviews');
    fr.innerHTML = '';
    data.files.forEach(file => {
        const d = document.createElement('div');
        d.className = 'file-review';
        let ch = '';
        file.comments.forEach(c => {
            ch += `<div class="comment-item"><div class="comment-meta">
                <span class="severity-badge ${c.severity}">${c.severity.toUpperCase()}</span>
                <span class="severity-badge" style="background:rgba(255,255,255,0.05)">${c.category.replace('_',' ')}</span>
                <span class="comment-line">Line ${c.line}</span></div>
                <p>${esc(c.message)}</p>
                ${c.suggestion ? `<div class="comment-suggestion">💡 ${esc(c.suggestion)}</div>` : ''}</div>`;
        });
        d.innerHTML = `<div class="file-review-header" onclick="this.nextElementSibling.style.display=this.nextElementSibling.style.display==='none'?'block':'none'">
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/></svg>
            ${esc(file.file)} <span class="lang-badge">${file.language}</span>
            <span class="issue-count">${file.issues} issue${file.issues!==1?'s':''}</span></div>
            <div class="file-comments">${ch||'<p class="comment-item" style="color:var(--success)">✅ No issues</p>'}</div>`;
        fr.appendChild(d);
    });
}

async function loadStats() {
    try {
        const r = await fetch(`${API}/api/stats`);
        if (!r.ok) return;
        const d = (await r.json()).overall;
        document.getElementById('totalReviews').textContent = d.total_reviews||0;
        document.getElementById('totalIssues').textContent = d.total_issues||0;
        document.getElementById('totalCritical').textContent = d.total_critical||0;
        document.getElementById('totalCost').textContent = `$${(d.total_cost||0).toFixed(4)}`;
    } catch(e) {}
}

async function loadHistory() {
    try {
        const r = await fetch(`${API}/api/reviews`);
        if (!r.ok) return;
        const d = await r.json();
        const tb = document.getElementById('historyBody');
        if (!d.reviews.length) { tb.innerHTML='<tr><td colspan="7" class="empty-state">No reviews yet</td></tr>'; return; }
        tb.innerHTML = d.reviews.map(r => {
            const bc = r.overall_assessment==='approve'?'info':r.overall_assessment==='request_changes'?'critical':'warning';
            const dt = r.created_at ? new Date(r.created_at).toLocaleDateString() : '—';
            return `<tr><td style="font-family:var(--font-mono);font-size:0.82rem">${esc(r.repo)}</td>
                <td>#${r.pr_number}</td><td>${esc(r.author)}</td>
                <td><span class="severity-badge ${bc}">${r.overall_assessment.replace('_',' ')}</span></td>
                <td>${r.total_issues}</td><td>$${r.estimated_cost_usd.toFixed(4)}</td>
                <td style="color:var(--text-muted)">${dt}</td></tr>`;
        }).join('');
    } catch(e) {}
}

function esc(s) { const d=document.createElement('div'); d.textContent=s; return d.innerHTML; }
