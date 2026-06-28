/* ============================================
   2026美加墨世界杯预测系统 - 前端脚本
   优化版 v1.1
   优化点：
   - 结构化展示预测结果（比分/胜平负/理由分开）
   - 加载进度动画
   - 赛程智能排序（今天优先）
   - 本地缓存减少请求
   - 更好的错误提示
   ============================================ */

const API_BASE = '';

// ===================== 工具函数 =====================

async function apiGet(path) {
  const res = await fetch(`${API_BASE}${path}`);
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail?.message || err.message || `HTTP ${res.status}`);
  }
  return res.json();
}

async function apiPost(path, data = {}) {
  const headers = { 'Content-Type': 'application/json' };
  const csrf = getCsrfToken();
  if (csrf) headers['X-CSRF-Token'] = csrf;
  
  const res = await fetch(`${API_BASE}${path}`, {
    method: 'POST',
    headers: headers,
    body: JSON.stringify(data)
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail?.message || err.message || `HTTP ${res.status}`);
  }
  return res.json();
}

// CSRF Token 读取（从cookie中）
function getCsrfToken() {
  const match = document.cookie.match(/(?:^|;\s*)csrf_token=([^;]*)/);
  return match ? match[1] : '';
}

function $(id) { return document.getElementById(id); }

function showLoading(containerId, msg = '加载中...') {
  const el = $(containerId);
  if (el) el.innerHTML = `
    <div class="loading">
      <div class="spinner"></div>
      <p>${msg}</p>
    </div>
  `;
}

function showError(containerId, msg) {
  const el = $(containerId);
  if (el) el.innerHTML = `<div class="error-message show">⚠️ ${escapeHtml(msg)}</div>`;
}

function getFlag(teamName) {
  const flagMap = window._teamFlags || {};
  return flagMap[teamName] || '🏳️';
}

function getStageName(stage) {
  const map = { 'R32': '32强', 'R16': '16强', 'QF': '8强', 'SF': '半决赛', '3rd': '三四名', 'Final': '决赛' };
  return map[stage] || stage;
}

function localCache(key, ttl = 120) {
  const raw = localStorage.getItem(`wc_${key}`);
  if (raw) {
    try {
      const parsed = JSON.parse(raw);
      if (Date.now() - parsed.time < ttl * 1000) return parsed.data;
    } catch(e) {}
  }
  return null;
}

function localCacheSet(key, data) {
  try {
    localStorage.setItem(`wc_${key}`, JSON.stringify({ time: Date.now(), data }));
  } catch(e) {}
}

// ===================== 导航切换 =====================

function switchTab(tabName) {
  document.querySelectorAll('.nav-tab').forEach(t => t.classList.remove('active'));
  document.querySelector(`.nav-tab[data-tab="${tabName}"]`)?.classList.add('active');
  
  document.querySelectorAll('.page-section').forEach(s => s.classList.remove('active'));
  const section = $(`page-${tabName}`);
  if (section) {
    section.classList.add('active');
    const loadFn = window[`load_${tabName}`];
    if (loadFn && !section.dataset.loaded) {
      section.dataset.loaded = 'true';
      loadFn();
    }
  }
  
  // 滚动到顶部
  window.scrollTo({ top: 0, behavior: 'smooth' });
}

// ===================== 1. 实时赛程（优化版） =====================

async function load_schedule() {
  const container = $('schedule-content');
  showLoading('schedule-content', '⏳ 加载赛程数据...');
  
  try {
    const [scheduleRes, liveRes] = await Promise.all([
      apiGet('/api/schedule'),
      apiGet('/api/live/matches')
    ]);
    
    const allMatches = scheduleRes.data || [];
    const liveData = liveRes.data || {};
    // 使用本地时间（解决UTC跨日问题）
    const _now = new Date();
    const todayStr = `${_now.getFullYear()}-${String(_now.getMonth()+1).padStart(2,'0')}-${String(_now.getDate()).padStart(2,'0')}`;
    
    // 按日期分组，今天优先
    const grouped = {};
    const todayMatches = [];
    const otherMatches = [];
    
    allMatches.forEach(m => {
      if (m.date === todayStr) todayMatches.push(m);
      else otherMatches.push(m);
    });
    
    // 先放今天的比赛
    if (todayMatches.length > 0) {
      grouped[todayStr] = todayMatches;
    }
    // 再按日期排序其他比赛
    const otherDates = [...new Set(otherMatches.map(m => m.date))].sort();
    otherDates.forEach(d => {
      grouped[d] = allMatches.filter(m => m.date === d);
    });
    
    const sortedDates = Object.keys(grouped);
    
    let html = `
      <div style="display:flex;gap:12px;margin-bottom:16px;flex-wrap:wrap;">
        <select id="schedule-filter-date" onchange="filterSchedule()" style="padding:8px 14px;border:2px solid var(--border);border-radius:8px;font-size:13px;">
          <option value="">全部日期</option>
          ${sortedDates.map(d => {
            const isToday = d === todayStr;
            return `<option value="${d}">${d} ${isToday ? '(今天📍)' : ''}</option>`;
          }).join('')}
        </select>
        <select id="schedule-filter-group" onchange="filterSchedule()" style="padding:8px 14px;border:2px solid var(--border);border-radius:8px;font-size:13px;">
          <option value="">全部阶段</option>
          <optgroup label="小组赛">
            ${'ABCDEFGHIJKL'.split('').map(g => `<option value="${g}">${g}组</option>`).join('')}
          </optgroup>
          <optgroup label="淘汰赛">
            <option value="R32">32强</option>
            <option value="R16">16强</option>
            <option value="QF">8强</option>
            <option value="SF">半决赛</option>
            <option value="3rd">三四名</option>
            <option value="Final">决赛</option>
          </optgroup>
        </select>
        <span style="font-size:12px;color:var(--text-light);align-self:center;">
          ${liveData.live?.length > 0 ? `⚡ ${liveData.live.length}场进行中` : '📋 共加载 ' + allMatches.length + ' 场比赛'}
        </span>
      </div>
      <div class="schedule-container" id="schedule-list">
    `;
    
    sortedDates.forEach((date, dateIdx) => {
      const matches = grouped[date];
      const dateObj = new Date(date);
      const weekDays = ['日', '一', '二', '三', '四', '五', '六'];
      const weekDay = weekDays[dateObj.getDay()];
      const isToday = date === todayStr;
      
      html += `
        <div class="schedule-date-group" data-date="${date}" style="${dateIdx === 0 ? '' : ''}">
          <div style="display:flex;align-items:center;gap:8px;margin:${dateIdx === 0 ? '0 0 8px' : '16px 0 8px'};padding:0 4px;">
            <span style="font-size:16px;font-weight:700;color:var(--primary);">
              ${isToday ? '📍 ' : ''}${date} 周${weekDay}
            </span>
            ${isToday ? '<span style="background:var(--accent);color:white;font-size:11px;padding:2px 12px;border-radius:10px;font-weight:600;">今天</span>' : ''}
            <span style="font-size:11px;color:var(--text-light);">${matches.length}场比赛</span>
          </div>
      `;
      
      matches.forEach(m => {
        const isLive = liveData.live && liveData.live.some(l => l.home_team === m.home_team);
        const isFinished = m.status === 'finished';
        // past: 后端返回的past数组 或 比赛日期已过且状态不是finished
        const inPastArr = liveData.past && liveData.past.some(p => p.home_team === m.home_team && p.away_team === m.away_team);
        const isPastDate = m.date < todayStr;
        const isPast = !isFinished && (inPastArr || isPastDate);
        
        let cardClass = m.status;
        if (isLive) cardClass = 'live';
        if (isPast) cardClass = 'past';
        
        let scoreHtml;
        if (isFinished) {
          scoreHtml = `<span class="score-badge finished"><strong>${m.home_score}</strong> - <strong>${m.away_score}</strong></span>`;
        } else if (isLive) {
          const liveMatch = liveData.live.find(l => l.home_team === m.home_team);
          scoreHtml = `<span class="score-badge live">${liveMatch.live_status || '⚡ 进行中'}</span>`;
        } else if (isPast) {
          scoreHtml = '<span class="score-badge past">? : ?</span>';
        } else {
          scoreHtml = '<span class="score-badge scheduled">VS</span>';
        }
        
        const clickAttr = `class="match-card-inner" data-home="${escapeHtml(m.home_team)}" data-away="${escapeHtml(m.away_team)}" style="cursor:pointer;"`;
        
        const editBtn = isFinished
          ? `<span class="score-edit" data-home="${escapeHtml(m.home_team)}" data-away="${escapeHtml(m.away_team)}" data-hs="${m.home_score}" data-as="${m.away_score}" title="修改比分">✏️</span>`
          : isPast
            ? `<span class="score-edit" data-home="${escapeHtml(m.home_team)}" data-away="${escapeHtml(m.away_team)}" data-hs="0" data-as="0" title="手动录入缺失比分">📝</span>`
            : `<span class="score-edit" data-home="${escapeHtml(m.home_team)}" data-away="${escapeHtml(m.away_team)}" data-hs="0" data-as="0" title="记录比分">📝</span>`;
        
        const labelText = isFinished ? '✅ 已结束' : isLive ? '⚡ 进行中' : isPast ? '⚠️ 待更新' : '⏳ 未开始';
        
        html += `
          <div class="match-card ${cardClass}" ${clickAttr}>
            <div class="match-time">
              <div class="date">${m.date.slice(5)}</div>
              <div class="time">${m.time}</div>
              <div class="label">${labelText}</div>
            </div>
            <div class="match-teams">
              <div class="team-display">
                <div class="flag">${getFlag(m.home_team)}</div>
                <div class="name">${escapeHtml(m.home_team)}</div>
              </div>
              <div class="match-vs">${isFinished ? ':' : 'VS'}</div>
              <div class="team-display">
                <div class="flag">${getFlag(m.away_team)}</div>
                <div class="name">${escapeHtml(m.away_team)}</div>
              </div>
            </div>
            <div class="match-score">${scoreHtml} ${editBtn}</div>
            <div class="match-group">${m.stage && m.stage !== 'group' ? getStageName(m.stage) : (m.group ? escapeHtml(m.group) + '组' : '')}</div>
          </div>
        `;
      });
      
      html += '</div>';
    });
    
    html += '</div>';
    
    // 底部提示
    html += `
      <div style="text-align:center;margin-top:16px;padding:14px;background:linear-gradient(135deg,#e3f2fd,#f3e5f5);border-radius:12px;font-size:13px;color:#1565c0;">
        💡 <strong>点击任意比赛卡片</strong>，查看详细信息、实时比分或进行AI预测
      </div>
    `;
    
    container.innerHTML = html;
    window._allSchedule = allMatches;
    
    // 绑定事件（用 addEventListener 替代内联 onclick，防止 XSS）
    container.querySelectorAll('.match-card-inner').forEach(card => {
      card.onclick = function(e) {
        // 如果点击的是编辑按钮，不触发
        if (e.target.closest('.score-edit')) return;
        const home = card.getAttribute('data-home');
        const away = card.getAttribute('data-away');
        showMatchDetail(home, away);
      };
    });
    container.querySelectorAll('.score-edit').forEach(btn => {
      btn.onclick = function(e) {
        e.stopPropagation();
        const home = btn.getAttribute('data-home');
        const away = btn.getAttribute('data-away');
        const hs = parseInt(btn.getAttribute('data-hs')) || 0;
        const as = parseInt(btn.getAttribute('data-as')) || 0;
        openScoreModal(home, away, hs, as);
      };
    });
    
  } catch (e) {
    showError('schedule-content', '加载赛程失败，请稍后重试');
  }
}

function filterSchedule() {
  const dateFilter = $('schedule-filter-date')?.value;
  const stageFilter = $('schedule-filter-group')?.value; // 改名：实际是阶段筛选

  document.querySelectorAll('.schedule-date-group').forEach(dg => {
    const date = dg.dataset.date;
    let show = true;
    if (dateFilter && date !== dateFilter) show = false;

    dg.querySelectorAll('.match-card').forEach(card => {
      // 从 data 属性获取原始数据来匹配
      const home = card.querySelector('.match-card-inner')?.dataset?.home || '';
      const match = (window._allSchedule || []).find(m => m.home_team === home);
      if (!match) { card.style.display = ''; return; }

      // 匹配：小组赛用 group，淘汰赛用 stage
      let matched = !stageFilter;
      if (stageFilter && 'R32R16QFSF3rdFinal'.includes(stageFilter)) {
        // 淘汰赛阶段
        matched = (match.stage === stageFilter);
      } else if (stageFilter) {
        // 小组赛
        matched = (match.group === stageFilter);
      }
      card.style.display = matched ? '' : 'none';
    });

    const hasVisible = Array.from(dg.querySelectorAll('.match-card')).some(c => c.style.display !== 'none');
    dg.style.display = (show && hasVisible) ? 'block' : 'none';
  });
}

function quickPredict(home, away) {
  // 检查比赛是否已完结
  const allMatches = window._allSchedule || [];
  const match = allMatches.find(m => m.home_team === home && m.away_team === away);
  if (match && match.status === 'finished') {
    // 已完结：跳转到预测页但不自动预测，显示提示
    $('predict-home').value = home;
    $('predict-away').value = away;
    switchTab('predict');
    setTimeout(() => {
      $('predict-error').textContent = '⚠️ 完结的比赛不能进行预测（下方显示最终比分）';
      $('predict-error').classList.add('show');
      // 手动触发一次doPredict来显示比分结果
      doPredict();
    }, 400);
    return;
  }
  $('predict-home').value = home;
  $('predict-away').value = away;
  switchTab('predict');
  setTimeout(() => doPredict(), 400);
}

// ===================== 比赛详情弹窗 =====================

function showMatchDetail(home, away) {
  // 从所有比赛数据中找这场
  const allMatches = window._allSchedule || [];
  const match = allMatches.find(m => m.home_team === home && m.away_team === away);
  if (!match) return;
  
  const isFinished = match.status === 'finished';
  const isScheduled = match.status === 'scheduled';
  const todayStr2 = `${new Date().getFullYear()}-${String(new Date().getMonth()+1).padStart(2,'0')}-${String(new Date().getDate()).padStart(2,'0')}`;
  const isPast = !isFinished && match.date < todayStr2; // 已过日期但未完结
  const flag_h = getFlag(home);
  const flag_a = getFlag(away);
  
  // 获取球队积分信息
  let standingsHtml = '';
  try {
    const standingsCards = document.querySelectorAll('.standings-table');
    standingsCards.forEach(card => {
      const rows = card.querySelectorAll('tr');
      rows.forEach(row => {
        const teamCell = row.querySelector('td:first-child');
        if (teamCell && (teamCell.textContent.includes(home) || teamCell.textContent.includes(away))) {
          const cells = row.querySelectorAll('td');
          if (cells.length >= 8) {
            standingsHtml += `<div style="font-size:12px;color:var(--text-light);margin-top:4px;">${teamCell.textContent.trim()} — 赛${cells[1].textContent} 胜${cells[2].textContent} 平${cells[3].textContent} 负${cells[4].textContent} 进${cells[5].textContent} 分${cells[7].textContent}</div>`;
          }
        }
      });
    });
  } catch(e) {}
  
  // 构建详情内容
  let statusBadge, scoreDisplay, infoLines;
  
  if (isFinished) {
    statusBadge = '<span style="background:#4caf50;color:white;padding:4px 16px;border-radius:20px;font-size:13px;font-weight:600;">✅ 已结束</span>';
    scoreDisplay = `
      <div style="font-size:48px;font-weight:800;text-align:center;margin:16px 0;color:var(--primary);">
        ${match.home_score} : ${match.away_score}
      </div>
    `;
    const homeWin = match.home_score > match.away_score;
    const awayWin = match.away_score > match.home_score;
    const resultText = homeWin ? `${flag_h} ${home} 胜` : awayWin ? `${flag_a} ${away} 胜` : '🤝 平局';
    infoLines = `
      <div style="font-size:14px;text-align:center;color:var(--text-light);">${resultText}</div>
      <div style="font-size:12px;text-align:center;color:var(--text-light);margin-top:4px;">${match.group}组 · ${match.venue || ''}</div>
      ${standingsHtml}
    `;
  } else if (isPast) {
    // 过去日期的比赛，但结果尚未更新
    statusBadge = '<span style="background:#ff9800;color:white;padding:4px 16px;border-radius:20px;font-size:13px;font-weight:600;">⚠️ 结果待更新</span>';
    scoreDisplay = `
      <div style="font-size:36px;font-weight:300;text-align:center;margin:16px 0;color:#ff9800;">
        ? : ?
      </div>
    `;
    infoLines = `
      <div style="font-size:13px;text-align:center;color:#e65100;margin-bottom:4px;">该比赛已于 ${match.date} 进行，比分数据暂未获取</div>
      <div style="font-size:12px;text-align:center;color:var(--text-light);">${match.group}组 · ${match.venue || ''}</div>
      <div style="font-size:11px;text-align:center;color:var(--text-light);margin-top:4px;">💡 系统将自动重试获取，也可手动录入比分</div>
      ${standingsHtml}
    `;
  } else if (!isFinished && !isScheduled) {
    // Live
    statusBadge = '<span style="background:#f44336;color:white;padding:4px 16px;border-radius:20px;font-size:13px;font-weight:600;animation:pulse 2s infinite;">⚡ 进行中</span>';
    scoreDisplay = `
      <div style="font-size:48px;font-weight:800;text-align:center;margin:16px 0;color:#f44336;">
        ${match.home_score ?? '?'} : ${match.away_score ?? '?'}
      </div>
    `;
    infoLines = `<div style="font-size:12px;text-align:center;color:var(--text-light);">${match.group}组 · ${match.venue || ''}</div>`;
  } else {
    statusBadge = '<span style="background:#1565c0;color:white;padding:4px 16px;border-radius:20px;font-size:13px;font-weight:600;">⏳ 未开始</span>';
    scoreDisplay = `
      <div style="font-size:40px;font-weight:300;text-align:center;margin:16px 0;color:var(--text-light);">
        VS
      </div>
    `;
    infoLines = `
      <div style="font-size:14px;text-align:center;color:var(--text-light);">${match.date} ${match.time} · ${match.venue || ''}</div>
      <div style="font-size:12px;text-align:center;color:var(--text-light);">${match.group}组</div>
      ${standingsHtml}
    `;
  }
  
  const modalHtml = `
    <div id="match-detail-overlay" style="position:fixed;top:0;left:0;right:0;bottom:0;background:rgba(0,0,0,0.5);z-index:999;display:flex;justify-content:center;align-items:center;" onclick="if(event.target===this)closeMatchDetail()">
      <div style="background:var(--card-bg);border-radius:16px;padding:28px;width:380px;max-width:90vw;box-shadow:0 8px 40px rgba(0,0,0,0.2);position:relative;">
        <button onclick="closeMatchDetail()" style="position:absolute;top:12px;right:16px;border:none;background:none;font-size:20px;cursor:pointer;color:var(--text-light);">✕</button>
        
        <div style="text-align:center;margin-bottom:8px;">${statusBadge}</div>
        
        <div style="text-align:center;font-size:18px;font-weight:700;margin-bottom:4px;">
          ${flag_h} ${escapeHtml(home)} vs ${flag_a} ${escapeHtml(away)}
        </div>
        
        ${scoreDisplay}
        ${infoLines}
        
        <div style="display:flex;gap:8px;margin-top:20px;">
          <button id="md-btn-close" style="flex:1;padding:10px;border:2px solid var(--border);border-radius:10px;background:transparent;font-size:14px;cursor:pointer;">关闭</button>
          ${(!isFinished && !isPast) ? `<button id="md-btn-predict" style="flex:1;padding:10px;border:none;border-radius:10px;background:linear-gradient(135deg,#1a237e,#283593);color:white;font-size:14px;font-weight:600;cursor:pointer;">🔮 AI预测</button>` : ''}
          <button id="md-btn-score" style="padding:10px;border:1.5px solid var(--border);border-radius:10px;background:transparent;font-size:14px;cursor:pointer;width:44px;" title="更新比分">📝</button>
        </div>
      </div>
    </div>
  `;
  
  // 添加到页面
  const existing = document.getElementById('match-detail-overlay');
  if (existing) existing.remove();
  document.body.insertAdjacentHTML('beforeend', modalHtml);
  
  // 绑定事件（用 addEventListener 替代内联 onclick，防止 XSS）
  const closeBtn = document.getElementById('md-btn-close');
  if (closeBtn) closeBtn.onclick = closeMatchDetail;
  
  const predictBtn = document.getElementById('md-btn-predict');
  if (predictBtn) predictBtn.onclick = function() { quickPredictFromDetail(home, away); };
  
  const scoreBtn = document.getElementById('md-btn-score');
  if (scoreBtn) scoreBtn.onclick = function(e) { e.stopPropagation(); openScoreModal(home, away, match.home_score ?? 0, match.away_score ?? 0); };
}

function closeMatchDetail() {
  const el = document.getElementById('match-detail-overlay');
  if (el) el.remove();
}

function quickPredictFromDetail(home, away) {
  closeMatchDetail();
  quickPredict(home, away);
}

// ===================== 比分更新 =====================

let _scoreUpdateMatch = null;

function openScoreModal(home, away, homeScore, awayScore) {
  _scoreUpdateMatch = { home, away };
  const modal = $('score-update-modal');
  const teamsEl = $('score-modal-teams');
  const homeInput = $('score-modal-home');
  const awayInput = $('score-modal-away');
  
  if (teamsEl) teamsEl.innerHTML = `${getFlag(home)} ${escapeHtml(home)} vs ${getFlag(away)} ${escapeHtml(away)}`;
  if (homeInput) homeInput.value = homeScore;
  if (awayInput) awayInput.value = awayScore;
  if (modal) {
    modal.style.display = 'flex';
    if (homeInput) homeInput.focus();
  }
}

function closeScoreModal() {
  const modal = $('score-update-modal');
  if (modal) modal.style.display = 'none';
  _scoreUpdateMatch = null;
}

async function confirmScoreUpdate() {
  if (!_scoreUpdateMatch) return;
  
  const homeScore = parseInt($('score-modal-home')?.value);
  const awayScore = parseInt($('score-modal-away')?.value);
  
  if (isNaN(homeScore) || isNaN(awayScore)) {
    alert('请输入有效的比分');
    return;
  }
  
  const btn = $('score-modal-confirm');
  if (btn) {
    btn.textContent = '⏳ 更新中...';
    btn.disabled = true;
  }
  
  try {
    const res = await apiPost('/api/match/update', {
      home_team: _scoreUpdateMatch.home,
      away_team: _scoreUpdateMatch.away,
      home_score: homeScore,
      away_score: awayScore
    });
    
    closeScoreModal();
    
    // 重新加载赛程、积分榜、数据统计
    load_schedule();
    if ($('page-standings')?.classList.contains('active')) load_standings();
    if ($('page-dashboard')?.classList.contains('active')) load_dashboard();
    
    // 触发自动更新（比赛全部完结时）
    apiGet('/api/summary/today/status').catch(() => {});
    
  } catch (e) {
    alert('更新失败，请稍后重试');
  } finally {
    if (btn) {
      btn.textContent = '✅ 确认更新';
      btn.disabled = false;
    }
  }
}

// ===================== 2. 积分榜 =====================

async function load_standings() {
  const container = $('standings-content');
  showLoading('standings-content', '⏳ 加载积分榜...');
  
  try {
    const res = await apiGet('/api/standings');
    const data = res.data || {};
    
    let html = '<div class="standings-grid">';
    
    Object.keys(data).sort().forEach(group => {
      const teams = data[group];
      
      html += `
        <div class="group-card">
          <div class="group-title">
            <span>🏆 ${group}组</span>
            <span style="font-size:12px;opacity:0.8;">前2名晋级</span>
          </div>
          <table class="standings-table">
            <thead>
              <tr>
                <th style="text-align:left;padding-left:12px;width:110px;">球队</th>
                <th>赛</th>
                <th>胜</th>
                <th>平</th>
                <th>负</th>
                <th>进/失</th>
                <th>净胜</th>
                <th style="width:40px;">分</th>
              </tr>
            </thead>
            <tbody>
      `;
      
      teams.forEach((t, i) => {
        const highlight = i < 2;
        html += `
          <tr${highlight ? ' style="font-weight:600;"' : ''}>
            <td style="text-align:left;padding-left:12px;">${getFlag(t.team)} ${t.team}</td>
            <td>${t.played}</td>
            <td>${t.win}</td>
            <td>${t.draw}</td>
            <td>${t.loss}</td>
            <td>${t.goals_for}:${t.goals_against}</td>
            <td style="color:${t.goal_diff > 0 ? '#2e7d32' : t.goal_diff < 0 ? '#c62828' : 'inherit'}">${t.goal_diff > 0 ? '+' : ''}${t.goal_diff}</td>
            <td><span class="points-badge">${t.points}</span></td>
          </tr>
        `;
      });
      
      html += `
            </tbody>
          </table>
        </div>
      `;
    });
    
    html += '</div>';
    
    // 排名规则
    html += `
      <div style="margin-top:20px;padding:16px;background:linear-gradient(135deg,#fff8e1,#fff3e0);border-radius:12px;font-size:13px;color:#795548;line-height:1.8;">
        <strong>📋 2026世界杯晋级规则</strong><br>
        12个小组的 <strong>前2名</strong>（绿色行）直接晋级（24支）+ <strong>8个成绩最好的小组第3名</strong> 晋级（8支）<br>
        共32支球队进入淘汰赛。排名规则：积分 → 净胜球 → 进球数 → 相互战绩。
      </div>
    `;
    
    container.innerHTML = html;
    
  } catch (e) {
    showError('standings-content', '加载积分榜失败，请稍后重试');
  }
}


// ===================== 3.5 淘汰赛晋级图（紧凑型锦标赛树） =====================

async function load_knockout() {
  const container = document.getElementById('knockout-bracket');
  if (!container) return;
  container.innerHTML = '<div class="loading"><div class="spinner"></div><p>加载淘汰赛数据...</p></div>';

  try {
    const res = await apiGet('/api/knockout');
    const matches = (res.data && res.data.bracket) || res.data || [];
    if (matches.length === 0) {
      container.innerHTML = '<div style="text-align:center;padding:40px;color:var(--text-light);">暂无淘汰赛数据</div>';
      return;
    }

    // 建立 id -> match 映射
    const map = {};
    matches.forEach(m => { map[m.id] = m; });

    // 国旗映射
    const FLAGS = {
      '南非':'🇿🇦','加拿大':'🇨🇦','德国':'🇩🇪','巴拉圭':'🇵🇾','荷兰':'🇳🇱',
      '摩洛哥':'🇲🇦','巴西':'🇧🇷','日本':'🇯🇵','法国':'🇫🇷','瑞典':'🇸🇪',
      '科特迪瓦':'🇨🇮','挪威':'🇳🇴','墨西哥':'🇲🇽','厄瓜多尔':'🇪🇨','英格兰':'🏴󠁧󠁢󠁥󠁮󠁧󠁿',
      '刚果(金)':'🇨🇩','美国':'🇺🇸','波黑':'🇧🇦','比利时':'🇧🇪','塞内加尔':'🇸🇳',
      '葡萄牙':'🇵🇹','克罗地亚':'🇭🇰','西班牙':'🇪🇸','奥地利':'🇦🇹','瑞士':'🇨🇭',
      '阿尔及利亚':'🇩🇿','阿根廷':'🇦🇷','佛得角':'🇨🇻','哥伦比亚':'🇨🇴','加纳':'🇬🇭',
      '澳大利亚':'🇦🇺','埃及':'🇪🇬'
    };
    function getFlag(name) { return FLAGS[name] || '🏳'; }

    // 获取球队名（R32直接取，R16+查home_from/away_from）
    function getTeamName(match, isHome) {
      if (match.round === 'R32') {
        return isHome ? match.home_team : match.away_team;
      }
      const srcId = isHome ? match.home_from : match.away_from;
      const src = map[srcId];
      if (!src) return '待定';
      if (src.status === 'finished' && src.home_score !== null && src.away_score !== null) {
        const w = src.home_score > src.away_score ? src.home_team :
                  src.away_score > src.home_score ? src.away_team : null;
        return w || '待定';
      }
      return 'M' + srcId + '胜者';
    }

    // 渲染单个比赛卡片
    function renderMatch(m) {
      const isFinished = m.status === 'finished' && m.home_score !== null;
      const isLive = m.status === 'live';
      let homeName, awayName, homeScore, awayScore;

      if (m.round === 'R32') {
        homeName = m.home_team;
        awayName = m.away_team;
      } else {
        homeName = getTeamName(m, true);
        awayName = getTeamName(m, false);
      }
      homeScore = m.home_score ?? '-';
      awayScore = m.away_score ?? '-';

      // 判断胜者
      let winner = null;
      if (isFinished) {
        winner = m.home_score > m.away_score ? 'home' :
                 (m.away_score > m.home_score ? 'away' : null);
      }

      const cardCls = isFinished ? 'match-card-sm finished' : (isLive ? 'match-card-sm live' : 'match-card-sm');
      const winnerCls = (w) => winner === w ? 'winner' : (winner && winner !== w ? 'loser' : '');
      return `
        <div class="${cardCls}">
          <div class="team-row ${winnerCls('home')}">
            <span class="flag">${getFlag(homeName)}</span>
            <span class="tname" title="${homeName}">${homeName}</span>
            <span class="tscore">${homeScore}</span>
          </div>
          <div class="team-row ${winnerCls('away')}">
            <span class="flag">${getFlag(awayName)}</span>
            <span class="tname" title="${awayName}">${awayName}</span>
            <span class="tscore">${awayScore}</span>
          </div>
        </div>
      `;
    }

    // 渲染一轮（R32/R16/QF/SF）
    function renderRound(roundMatches, roundName) {
      if (!roundMatches || roundMatches.length === 0) return '';
      let html = `<div class="bracket-round"><div class="round-header">${roundName}</div>`;
      roundMatches.forEach(m => { html += renderMatch(m); });
      html += '</div>';
      return html;
    }

    // 按轮次分组
    const byRound = {};
    matches.forEach(m => {
      if (!byRound[m.round]) byRound[m.round] = [];
      byRound[m.round].push(m);
    });
    const r32 = (byRound['R32'] || []).sort((a,b) => a.id - b.id);
    const r16 = (byRound['R16'] || []).sort((a,b) => a.id - b.id);
    const qf  = (byRound['QF']  || []).sort((a,b) => a.id - b.id);
    const sf  = (byRound['SF']  || []).sort((a,b) => a.id - b.id);
    const m3rd = byRound['3rd'] ? byRound['3rd'][0] : null;
    const final = byRound['Final'] ? byRound['Final'][0] : null;

    // 获取某个1/4区的比赛
    function getQuarterMatches(qIdx) {
      // qIdx: 0=Q1(左上), 1=Q2(左下), 2=Q3(右上), 3=Q4(右下)
      let r32q=[], r16q=[], qfq=[], sfq=null;
      if (qIdx===0) {
        r32q = r32.filter(m => [73,75,74,77].includes(m.id));
        r16q = r16.filter(m => [89,90].includes(m.id));
        qfq  = qf.filter(m => [97].includes(m.id));
        sfq  = sf.filter(m => [101].includes(m.id));
      } else if (qIdx===1) {
        r32q = r32.filter(m => [83,84,76,78].includes(m.id));
        r16q = r16.filter(m => [93,91].includes(m.id));
        qfq  = qf.filter(m => [99].includes(m.id));
        sfq  = sf.filter(m => [102].includes(m.id));
      } else if (qIdx===2) {
        r32q = r32.filter(m => [86,88,85,87].includes(m.id));
        r16q = r16.filter(m => [95,96].includes(m.id));
        qfq  = qf.filter(m => [100].includes(m.id));
        sfq  = sf.filter(m => [102].includes(m.id));
      } else if (qIdx===3) {
        r32q = r32.filter(m => [81,82,79,80].includes(m.id));
        r16q = r16.filter(m => [94,92].includes(m.id));
        qfq  = qf.filter(m => [98].includes(m.id));
        sfq  = sf.filter(m => [101].includes(m.id));
      }
      return { r32: r32q, r16: r16q, qf: qfq, sf: sfq };
    }

    function renderQuarter(qIdx) {
      const q = getQuarterMatches(qIdx);
      let html = '<div class="bracket-quarter">';
      html += renderRound(q.r32, '32强');
      html += renderRound(q.r16, '16强');
      html += renderRound(q.qf,  '8强');
      html += renderRound(q.sf,   '半决赛');
      html += '</div>';
      return html;
    }

    function renderCenter() {
      let html = '<div class="bracket-center">';
      html += '<div class="trophy-icon">🏆</div>';
      html += '<div class="champion-label">2026冠军</div>';
      if (final) {
        html += '<div class="center-match-label">决赛</div>';
        html += renderMatch(final).replace(/match-card-sm/g, 'match-card-sm final-match-card');
      }
      if (m3rd) {
        html += '<div class="center-match-label" style="margin-top:8px;">三四名</div>';
        html += renderMatch(m3rd).replace(/match-card-sm/g, 'match-card-sm third-match-card');
      }
      html += '</div>';
      return html;
    }

    // 组装HTML
    let html = '<div class="bracket-main">';
    // 左半区
    html += '<div class="bracket-half" style="flex-direction:column;gap:2px;">';
    html += '<div class="half-label">左半区</div>';
    html += '<div style="display:flex;gap:2px;">';
    html += renderQuarter(0); // Q1
    html += renderQuarter(1); // Q2
    html += '</div></div>';
    // 中央冠军区
    html += renderCenter();
    // 右半区
    html += '<div class="bracket-half" style="flex-direction:column;gap:2px;">';
    html += '<div class="half-label">右半区</div>';
    html += '<div style="display:flex;gap:2px;">';
    html += renderQuarter(2); // Q3
    html += renderQuarter(3); // Q4
    html += '</div></div>';
    html += '</div>';

    container.innerHTML = html;

  } catch (e) {
    console.error('加载淘汰赛失败:', e);
    container.innerHTML = '<div style="text-align:center;padding:40px;color:#ef4444;">加载失败：' + e.message + '</div>';
  }
}


// ===================== 3.5 淘汰赛晋级图（紧凑型锦标赛树） =====================

// ===================== 3. 单场预测（优化版 - 结构化展示） =====================

async function load_predict() {
  try {
    // 加载球队数据
    let teamsData = localCache('teams', 600);
    if (!teamsData) {
      const res = await apiGet('/api/teams');
      teamsData = res.data || {};
      localCacheSet('teams', teamsData);
    }
    
    let options = '<option value="">-- 请选择球队 --</option>';
    Object.keys(teamsData).sort().forEach(g => {
      const teams = teamsData[g];
      teams.forEach(t => {
        options += `<option value="${t.name}" data-group="${g}">${t.flag} ${t.name}</option>`;
      });
    });
    
    $('predict-home').innerHTML = options;
    $('predict-away').innerHTML = options;
    
    const flagMap = {};
    Object.values(teamsData).flat().forEach(t => { flagMap[t.name] = t.flag; });
    window._teamFlags = flagMap;
    
    // 加载赛程生成日期按钮
    const scheduleRes = await apiGet('/api/schedule');
    const allMatches = scheduleRes.data || [];
    window._allSchedule = allMatches;
    
    const dates = [...new Set(allMatches.map(m => m.date))].sort();
    const now = new Date();
    const todayStr = `${now.getFullYear()}-${String(now.getMonth()+1).padStart(2,'0')}-${String(now.getDate()).padStart(2,'0')}`;
    
    let dateHtml = '';
    dates.forEach(d => {
      const isToday = d === todayStr;
      const dayMatches = allMatches.filter(m => m.date === d);
      const finished = dayMatches.filter(m => m.status === 'finished').length;
      dateHtml += `
        <button class="predict-date-btn" data-date="${d}" style="padding:6px 14px;border:2px solid var(--border);border-radius:8px;background:${isToday ? 'var(--primary)' : 'transparent'};color:${isToday ? 'white' : 'var(--text)'};font-size:12px;cursor:pointer;transition:all 0.2s;">
          ${d.slice(5)}${isToday ? ' 📍' : ''}
          <span style="font-size:10px;opacity:0.7;display:block;">${finished}/${dayMatches.length}场</span>
        </button>
      `;
    });
    $('predict-date-buttons').innerHTML = dateHtml;
    // 绑定事件
    document.querySelectorAll('.predict-date-btn').forEach(btn => {
      btn.onclick = function() { selectPredictDate(btn.getAttribute('data-date')); };
    });
    
    // 默认选中今天
    selectPredictDate(todayStr);
    
  } catch (e) {
    console.error('加载数据失败:', e);
  }
}

function selectPredictDate(dateStr) {
  // 高亮选中
  document.querySelectorAll('.predict-date-btn').forEach(btn => {
    const isActive = btn.dataset.date === dateStr;
    btn.style.background = isActive ? 'var(--primary)' : 'transparent';
    btn.style.color = isActive ? 'white' : 'var(--text)';
    btn.style.borderColor = isActive ? 'var(--primary)' : 'var(--border)';
  });
  
  // 显示该日比赛
  const allMatches = window._allSchedule || [];
  const dayMatches = allMatches.filter(m => m.date === dateStr);
  const flag = (name) => getFlag(name);
  
  // 判断是否为过去日期
  const _now2 = new Date();
  const todayStr2 = `${_now2.getFullYear()}-${String(_now2.getMonth()+1).padStart(2,'0')}-${String(_now2.getDate()).padStart(2,'0')}`;
  const isPastDate = dateStr < todayStr2;
  
  if (dayMatches.length === 0) {
    $('predict-date-matches').innerHTML = '<div style="font-size:13px;color:var(--text-light);text-align:center;padding:16px;">该日暂无比赛</div>';
    return;
  }
  
  let html = '<div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(160px,1fr));gap:6px;">';
  dayMatches.forEach(m => {
    const isFinished = m.status === 'finished';
    const isPast = !isFinished && isPastDate;
    const nonPredictable = isFinished || isPast;
    const scoreText = isFinished ? `${m.home_score}-${m.away_score}` : (isPast ? '? : ?' : 'VS');
    const finishedStyle = isFinished ? 'opacity:0.6;border-color:#4caf50;background:linear-gradient(135deg,#e8f5e9,#f1f8e9);' : '';
    const pastStyle = isPast ? 'opacity:0.6;border-color:#ff9800;background:linear-gradient(135deg,#fff8e1,#fff3e0);' : '';
    const finishedBadge = isFinished ? '<div style="font-size:9px;color:#2e7d32;font-weight:700;margin-top:2px;">✅ 已完结</div>' : '';
    const pastBadge = isPast ? '<div style="font-size:9px;color:#e65100;font-weight:700;margin-top:2px;">⚠️ 待更新</div>' : '';
    const style = isFinished ? finishedStyle : (isPast ? pastStyle : '');
    html += `
      <div class="predict-match-card" data-home="${escapeHtml(m.home_team)}" data-away="${escapeHtml(m.away_team)}" data-finished="${nonPredictable}" style="padding:8px 10px;border:1.5px solid var(--border);border-radius:8px;cursor:pointer;text-align:center;font-size:12px;transition:all 0.2s;background:var(--card-bg);${style}"
           onmouseover="this.style.borderColor='${isFinished ? '#4caf50' : (isPast ? '#ff9800' : 'var(--primary)')}';this.style.transform='translateY(-1px)'"
           onmouseout="this.style.borderColor='var(--border)';this.style.transform='none'">
        <div style="font-weight:600;">${flag(m.home_team)} ${escapeHtml(m.home_team)}</div>
        <div style="font-size:14px;font-weight:800;color:${isFinished ? '#2e7d32' : (isPast ? '#e65100' : 'var(--text-light)')};margin:2px 0;">${scoreText}</div>
        <div style="font-weight:600;">${flag(m.away_team)} ${escapeHtml(m.away_team)}</div>
        <div style="font-size:10px;color:var(--text-light);margin-top:2px;">${m.time} · ${escapeHtml(m.group)}组</div>
        ${finishedBadge}${pastBadge}
      </div>
    `;
  });
  html += '</div>';
  $('predict-date-matches').innerHTML = html;
  // 绑定事件（用 data 属性替代内联 onclick，防止 XSS）
  document.querySelectorAll('.predict-match-card').forEach(card => {
    card.onclick = function() {
      quickSelectMatch(
        card.getAttribute('data-home'),
        card.getAttribute('data-away'),
        card.getAttribute('data-finished') === 'true'
      );
    };
  });
}

function quickSelectMatch(home, away, isFinished = false) {
  $('predict-home').value = home;
  $('predict-away').value = away;
  // 如果是已完结的比赛，显示提示
  if (isFinished) {
    $('predict-error').textContent = '⚠️ 该比赛已完结，无法进行AI预测（点击预测按钮查看最终比分）';
    $('predict-error').classList.add('show');
  } else {
    $('predict-error').classList.remove('show');
  }
}

async function doPredict() {
  const home = $('predict-home').value;
  const away = $('predict-away').value;
  const btn = $('predict-btn');
  const resultDiv = $('predict-result');
  const placeholder = $('predict-placeholder');

  // 验证
  if (!home || !away) {
    $('predict-error').textContent = '⚠️ 请选择主队和客队';
    $('predict-error').classList.add('show');
    return;
  }
  if (home === away) {
    $('predict-error').textContent = '⚠️ 主队和客队不能相同';
    $('predict-error').classList.add('show');
    return;
  }

  // 检查是否为已完结或已过去的比赛
  const allMatches = window._allSchedule || [];
  const selectedMatch = allMatches.find(m =>
    m.home_team === home && m.away_team === away
  );
  const _now3 = new Date();
  const todayStr3 = `${_now3.getFullYear()}-${String(_now3.getMonth()+1).padStart(2,'0')}-${String(_now3.getDate()).padStart(2,'0')}`;
  const isMatchFinished = selectedMatch && selectedMatch.status === 'finished';
  const isMatchPast = selectedMatch && selectedMatch.status !== 'finished' && selectedMatch.date < todayStr3;
  if (isMatchFinished || isMatchPast) {
    const msg = isMatchFinished ? '完结的比赛不能进行预测' : '该比赛已进行，等待比分更新中，暂不支持预测';
    $('predict-error').textContent = '⚠️ ' + msg;
    $('predict-error').classList.add('show');
    if (isMatchFinished) {
      resultDiv.innerHTML = `
        <div class="predict-result show" style="padding:16px;border:none;">
          <div style="text-align:center;padding:20px;background:linear-gradient(135deg,#fff8e1,#ffecb3);border-radius:12px;border:2px solid #ffc107;">
            <div style="font-size:40px;margin-bottom:8px;">🚫</div>
            <div style="font-size:16px;font-weight:700;color:#f57c00;margin-bottom:8px;">完结的比赛不能进行预测</div>
            <div style="font-size:14px;color:var(--text-light);margin-bottom:12px;">这场比赛已经结束，以下是最终比分：</div>
            <div style="font-size:28px;font-weight:900;color:var(--primary);letter-spacing:4px;">
              ${getFlag(home)} ${home} <strong>${selectedMatch.home_score}</strong> : <strong>${selectedMatch.away_score}</strong> ${getFlag(away)} ${away}
            </div>
          </div>
        </div>
      `;
    } else {
      resultDiv.innerHTML = `
        <div class="predict-result show" style="padding:16px;border:none;">
          <div style="text-align:center;padding:20px;background:linear-gradient(135deg,#fff8e1,#ffe0b2);border-radius:12px;border:2px solid #ff9800;">
            <div style="font-size:40px;margin-bottom:8px;">⏳</div>
            <div style="font-size:16px;font-weight:700;color:#e65100;margin-bottom:8px;">比赛结果待更新</div>
            <div style="font-size:14px;color:var(--text-light);margin-bottom:12px;">${selectedMatch.date} ${selectedMatch.time} 的比赛数据暂未获取</div>
            <div style="font-size:13px;color:var(--text-light);">系统正在自动重试获取，请稍后再来查看 🕐</div>
          </div>
        </div>
      `;
    }
    resultDiv.classList.add('show');
    if (placeholder) placeholder.style.display = 'none';
    return;
  }

  $('predict-error').classList.remove('show');
  btn.disabled = true;
  btn.innerHTML = '🔄 AI正在深度分析中...';
  resultDiv.classList.remove('show');
  if (placeholder) placeholder.style.display = 'none';
  
  // 显示加载动画
  resultDiv.innerHTML = `
    <div style="text-align:center;padding:20px;">
      <div class="spinner" style="width:36px;height:36px;margin:0 auto 12px;"></div>
      <p style="color:var(--text-light);">AI正在基于实时数据进行分析...</p>
      <p style="font-size:12px;color:var(--text-light);margin-top:4px;">分析维度：积分形势 · 球队状态 · 历史数据 · 战术风格</p>
    </div>
  `;
  
  try {
    const res = await apiPost('/api/predict/match', { home_team: home, away_team: away });
    const data = res.data;
    
    // 构建结构化展示
    let structuredHtml = '';

    // === AI失败时的友好提示（不再抛500，而是200+error字段）===
    if (data.error) {
      const errStr = String(data.error);
      let errHint = 'AI服务暂时繁忙';
      if (errStr.includes('timeout') || errStr.includes('超时')) errHint = 'AI模型响应超时（可能负载较高）';
      else if (errStr.includes('rate') || errStr.includes('limit') || errStr.includes('频率')) errHint = '请求过于频繁';
      else if (errStr.includes('network') || errStr.includes('连接')) errHint = '网络连接异常';
      else if (errStr.includes('key') || errStr.includes('auth') || errStr.includes('API')) errHint = 'AI服务配置异常';

      structuredHtml = `
        <div class="predict-result show" style="padding:0;border:none;">
          <div style="text-align:center;padding:24px 16px;background:linear-gradient(135deg,#fff3e0,#ffe0b2);border-radius:12px;border:2px solid #ff9800;">
            <div style="font-size:36px;margin-bottom:10px;">⚠️</div>
            <div style="font-size:15px;font-weight:700;color:#e65100;margin-bottom:8px;">AI预测暂时不可用</div>
            <div style="font-size:13px;color:#bf360c;margin-bottom:12px;">原因：${errHint}</div>
            <div style="font-size:12px;color:#546e7a;">请稍后重试（约30秒~1分钟后）</div>
            ${data.raw_text ? `<div style="margin-top:8px;font-size:11px;color:#999;word-break:break-all;">详情: ${escapeHtml(String(data.raw_text).slice(0,120))}</div>` : ''}
          </div>
        </div>`;
    } else if (data.structured && data.structured.prediction) {
      const p = data.structured.prediction;
      const analysis = data.structured.analysis || {};
      
      const resultColors = {
        '主胜': '#2e7d32',
        '客胜': '#c62828',
        '平局': '#e65100'
      };
      const resultColor = resultColors[p.result] || '#1a237e';
      
      structuredHtml = `
        <div class="predict-result show" style="padding:0;border:none;">
          <div style="background:linear-gradient(135deg, #e8eaf6, #f3e5f5);border-radius:12px;padding:20px;border:2px solid #c5cae9;">
            <div style="text-align:center;margin-bottom:16px;">
              <div style="font-size:20px;font-weight:800;margin-bottom:8px;color:#1a237e;">
                ${getFlag(data.home_team)} ${data.home_team} VS ${getFlag(data.away_team)} ${data.away_team}
              </div>
              <div style="font-size:36px;font-weight:900;margin:12px 0;letter-spacing:4px;color:#1a237e;text-shadow:0 3px 8px rgba(0,0,0,0.25), 0 0 20px rgba(26,35,126,0.15);">
                ${p.home_score} : ${p.away_score}
              </div>
              <div style="display:inline-block;background:${resultColor};color:white;padding:6px 24px;border-radius:20px;font-size:16px;font-weight:700;">
                🏆 ${p.result}
              </div>
              ${analysis.confidence ? `
                <div style="margin-top:8px;font-size:12px;color:#455a64;font-weight:700;">
                  信心指数：${analysis.confidence === '高' ? '🟢' : analysis.confidence === '中' ? '🟡' : '🔴'} ${analysis.confidence}
                </div>
              ` : ''}
            </div>
            
            ${p.score_probabilities && p.score_probabilities.length >= 2 ? `
              <div style="margin-bottom:14px;">
                <div style="display:flex;gap:12px;margin-bottom:6px;flex-wrap:wrap;justify-content:center;">
                  ${p.score_probabilities.map((sp, i) => {
                    const colors = ['#4caf50', '#ff9800'];
                    const labels = ['🎯 首选', '🔄 次选'];
                    return `
                      <div style="text-align:center;">
                        <span style="font-size:13px;color:#455a64;font-weight:600;">${labels[i]}</span>
                        <div style="font-size:24px;font-weight:800;color:${colors[i]};margin:2px 0;">
                          ${sp.score || '-'}
                        </div>
                        <div style="background:#e0e0e0;border-radius:10px;height:18px;width:100px;overflow:hidden;position:relative;">
                          <div style="background:${colors[i]};width:${sp.probability || 50}%;height:100%;border-radius:10px;transition:width 0.5s ease;"></div>
                          <span style="position:absolute;top:0;left:0;right:0;text-align:center;font-size:10px;line-height:18px;font-weight:700;color:white;">
                            ${sp.probability || '?'}%
                          </span>
                        </div>
                      </div>
                    `;
                  }).join('')}
                </div>
                <div style="text-align:center;font-size:11px;color:#546e7a;font-weight:500;">
                  两个比分概率之和 = ${p.score_probabilities.reduce((s, sp) => s + (sp.probability || 0), 0)}% ✓
                </div>
              </div>
              ${p.reasoning ? `
                <div style="margin-bottom:12px;background:#e3f2fd;padding:10px 16px;border-radius:8px;font-size:13px;color:#0d47a1;font-weight:700;text-shadow:0 1px 2px rgba(13,71,161,0.15);text-align:center;line-height:1.6;">
                  💡 ${escapeHtml(p.reasoning)}
                </div>
              ` : ''}
            ` : ''}
            
            ${data.home_profile ? `
              <div style="display:flex;gap:12px;margin-bottom:12px;flex-wrap:wrap;">
                <div style="flex:1;min-width:120px;background:#f5f5f5;padding:8px 12px;border-radius:8px;font-size:12px;color:#000000;font-weight:600;">
                  <strong>🏠 ${data.home_team}</strong><br>${data.home_profile}
                </div>
                <div style="flex:1;min-width:120px;background:#f5f5f5;padding:8px 12px;border-radius:8px;font-size:12px;color:#000000;font-weight:600;">
                  <strong>✈️ ${data.away_team}</strong><br>${data.away_profile}
                </div>
              </div>
            ` : ''}
            
            ${analysis.key_factors && analysis.key_factors.length > 0 ? `
              <div style="margin-top:12px;">
                <div style="font-weight:700;margin-bottom:8px;font-size:14px;color:#000000;">📊 核心分析理由</div>
                <div style="display:flex;flex-direction:column;gap:6px;">
                  ${analysis.key_factors.map((f, i) => `
                    <div style="background:#fafafa;padding:10px 14px;border-radius:8px;font-size:13px;line-height:1.6;border-left:3px solid ${['#1a237e','#4caf50','#ff9800','#f44336'][i%4]};color:#000000;font-weight:600;">
                      <strong>${i+1}.</strong> ${escapeHtml(f)}
                    </div>
                  `).join('')}
                </div>
              </div>
            ` : ''}

            /* ========== 四维深度分析（v5.1新增） ========== */
            <div style="margin-top:16px;">
              <div style="font-weight:700;margin-bottom:10px;font-size:14px;display:flex;align-items:center;gap:6px;color:#000000;">
                🔬 AI深度四维分析
              </div>

              <!-- 维度1：小组赛回顾 -->
              ${analysis.group_stage_review ? `
                <details open style="margin-bottom:8px;">
                  <summary style="background:linear-gradient(135deg,rgba(91,108,247,0.15),rgba(91,108,247,0.05));border:1px solid rgba(91,108,247,0.25);padding:12px 16px;border-radius:10px;font-size:13.5px;font-weight:600;color:#3949ab;cursor:pointer;display:flex;align-items:center;gap:8px;list-style:none;">
                    📋 小组赛回顾
                    <span style="margin-left:auto;font-size:11px;background:rgba(91,108,247,0.15);padding:2px 10px;border-radius:10px;">维度1</span>
                  </summary>
                  <div style="padding:12px 16px;font-size:13px;line-height:1.9;color:#1a1a2e;font-weight:500;background:rgba(91,108,247,0.04);border-radius:0 0 10px 10px;border:1px solid rgba(91,108,247,0.1);border-top:none;">${escapeHtml(analysis.group_stage_review)}</div>
                </details>
              ` : ''}

              <!-- 维度2：赔率与数据 -->
              ${analysis.odds_and_data ? `
                <details open style="margin-bottom:8px;">
                  <summary style="background:linear-gradient(135deg,rgba(16,185,129,0.15),rgba(16,185,129,0.05));border:1px solid rgba(16,185,129,0.25);padding:12px 16px;border-radius:10px;font-size:13.5px;font-weight:600;color:#2e7d32;cursor:pointer;display:flex;align-items:center;gap:8px;list-style:none;">
                    📈 赔率与数据分析
                    <span style="margin-left:auto;font-size:11px;background:rgba(16,185,129,0.15);padding:2px 10px;border-radius:10px;">维度2</span>
                  </summary>
                  <div style="padding:12px 16px;font-size:13px;line-height:1.9;color:#1a1a2e;font-weight:500;background:rgba(16,185,129,0.04);border-radius:0 0 10px 10px;border:1px solid rgba(16,185,129,0.1);border-top:none;">${escapeHtml(analysis.odds_and_data)}</div>
                </details>
              ` : ''}

              <!-- 维度3：伤停与阵容 -->
              ${analysis.injuries_and_lineup ? `
                <details style="margin-bottom:8px;">
                  <summary style="background:linear-gradient(135deg,rgba(245,158,11,0.15),rgba(245,158,11,0.05));border:1px solid rgba(245,158,11,0.25);padding:12px 16px;border-radius:10px;font-size:13.5px;font-weight:600;color:#e65100;cursor:pointer;display:flex;align-items:center;gap:8px;list-style:none;">
                    🏥 伤停与阵容
                    <span style="margin-left:auto;font-size:11px;background:rgba(245,158,11,0.15);padding:2px 10px;border-radius:10px;">维度3</span>
                  </summary>
                  <div style="padding:12px 16px;font-size:13px;line-height:1.9;color:#1a1a2e;font-weight:500;background:rgba(245,158,11,0.04);border-radius:0 0 10px 10px;border:1px solid rgba(245,158,11,0.1);border-top:none;">${escapeHtml(analysis.injuries_and_lineup)}</div>
                </details>
              ` : ''}

              <!-- 维度4：战术博弈 -->
              ${analysis.tactical_battle ? `
                <details style="margin-bottom:8px;">
                  <summary style="background:linear-gradient(135deg,rgba(244,63,94,0.15),rgba(244,63,94,0.05));border:1px solid rgba(244,63,94,0.25);padding:12px 16px;border-radius:10px;font-size:13.5px;font-weight:600;color:#c62828;cursor:pointer;display:flex;align-items:center;gap:8px;list-style:none;">
                    ⚔️ 战术博弈
                    <span style="margin-left:auto;font-size:11px;background:rgba(244,63,94,0.15);padding:2px 10px;border-radius:10px;">维度4</span>
                  </summary>
                  <div style="padding:12px 16px;font-size:13px;line-height:1.9;color:#1a1a2e;font-weight:500;background:rgba(244,63,94,0.04);border-radius:0 0 10px 10px;border:1px solid rgba(244,63,94,0.1);border-top:none;">${escapeHtml(analysis.tactical_battle)}</div>
                </details>
              ` : ''}
            </div>
            /* ===== 四维分析结束 ===== */

            ${analysis.tactical_tip ? `
              <div style="margin-top:12px;background:#fff8e1;padding:10px 14px;border-radius:8px;font-size:13px;color:#000000;font-weight:600;">
                <strong>🎯 战术看点：</strong>${escapeHtml(analysis.tactical_tip)}
              </div>
            ` : ''}
            
            ${analysis.team_comparison ? `
              <div style="margin-top:8px;background:#e3f2fd;padding:10px 14px;border-radius:8px;font-size:13px;color:#000000;font-weight:600;">
                <strong>📊 攻防对比：</strong>${escapeHtml(analysis.team_comparison)}
              </div>
            ` : ''}
            
            ${analysis.home_advantage ? `
              <div style="margin-top:8px;background:#e3f2fd;padding:10px 14px;border-radius:8px;font-size:13px;color:#000000;font-weight:600;">
                <strong>🏟️ ${escapeHtml(analysis.home_advantage)}</strong>
              </div>
            ` : ''}
            
            ${data.recommendation || (analysis.recommendation) ? `
              <div style="margin-top:12px;background:linear-gradient(135deg,#e8f5e9,#c8e6c9);padding:10px 14px;border-radius:8px;font-size:13px;color:#1b5e20;font-weight:800;text-shadow:0 1px 3px rgba(27,94,32,0.2);">
                💡 ${escapeHtml(data.recommendation || analysis.recommendation)}
              </div>
            ` : ''}
          </div>
        </div>
      `;
    } else {
      // 降级显示：AI没有返回结构化数据，显示原始文本
      structuredHtml = `
        <div class="predict-result show" style="padding:0;border:none;">
          <div style="background:linear-gradient(135deg, #e8eaf6, #f3e5f5);border-radius:12px;padding:20px;border:2px solid #c5cae9;">
            <div style="text-align:center;margin-bottom:12px;">
              <div style="font-size:18px;font-weight:800;color:#1a237e;">
                ${getFlag(data.home_team)} ${data.home_team} VS ${getFlag(data.away_team)} ${data.away_team}
              </div>
              <span style="background:var(--primary);color:white;padding:4px 16px;border-radius:20px;font-size:12px;font-weight:700;">🤖 AI分析报告</span>
            </div>
            <div style="font-size:14px;line-height:1.8;white-space:pre-wrap;color:#1a1a2e;font-weight:500;">${escapeHtml(data.raw_text || '暂无预测结果')}</div>
          </div>
        </div>
      `;
    }
    
    resultDiv.innerHTML = structuredHtml;
    resultDiv.classList.add('show');
    setTimeout(() => resultDiv.classList.add('success-pop'), 100);

  } catch (e) {
    const errMsg = e.message || '';
    // 区分不同错误类型给用户更好的提示
    let userMsg = '⚠️ 预测失败，请稍后重试';
    if (errMsg.includes('500') || errMsg.includes('Internal') || errMsg.includes('PREDICTION')) {
      userMsg = '⚠️ AI预测服务繁忙（AI模型响应超时），请稍后重试（约30秒后）';
    } else if (errMsg.includes('429') || errMsg.includes('rate') || errMsg.includes('Too Many')) {
      userMsg = '⚠️ 请求过于频繁，请等待1分钟后再试';
    } else if (errMsg.includes('network') || errMsg.includes('fetch')) {
      userMsg = '⚠️ 网络连接异常，请检查网络';
    }
    $('predict-error').textContent = userMsg;
    $('predict-error').classList.add('show');
    console.error('预测API错误详情:', e);
  } finally {
    btn.disabled = false;
    btn.innerHTML = '🔮 AI预测比赛';
  }
}

// ===================== 4. 冠军预测 =====================

async function doChampionPredict() {
  const btn = $('champion-btn');
  const resultDiv = $('champion-result');
  
  btn.disabled = true;
  btn.innerHTML = '🔄 AI正在深度分析中...';
  resultDiv.classList.remove('show');
  
  // 显示加载
  resultDiv.innerHTML = `
    <div style="text-align:center;padding:20px;">
      <div class="spinner" style="width:36px;height:36px;margin:0 auto 12px;"></div>
      <p style="color:var(--text-light);">AI正在分析12个小组积分形势...</p>
      <p style="font-size:12px;color:var(--text-light);margin-top:4px;">综合评估48支球队的实力和淘汰赛路径</p>
    </div>
  `;
  
  try {
    const res = await apiPost('/api/predict/champion');
    const data = res.data;
    
    let html = '';
    
    if (data.structured && data.structured.champion) {
      const s = data.structured;
      html = `
        <div style="text-align:center;">
          <div style="font-size:48px;margin-bottom:8px;animation:float 2s ease-in-out infinite;">🏆</div>
          <div style="font-size:24px;font-weight:900;color:#ffd54f;text-shadow:0 2px 8px rgba(255,213,79,0.4);margin-bottom:4px;">🏆 冠军预测：${s.champion}</div>
          <div style="font-size:14px;color:#b0bec5;margin-bottom:16px;font-weight:500;">
            🥈 亚军：${s.runner_up || '待定'} 
            ${s.semifinalists ? '| 🥉 四强：' + s.semifinalists.join(', ') : ''}
            ${s.dark_horse ? '| 🐎 黑马：' + s.dark_horse : ''}
          </div>
          
          ${s.analysis ? `
            <div style="text-align:left;margin-top:12px;">
              ${Object.entries(s.analysis).map(([key, val]) => {
                const labels = {
                  'favorites': '🌟 传统强队分析',
                  'group_analysis': '📊 小组出线形势',
                  'knockout_path': '🛣️ 淘汰赛路径',
                  'dark_horse_reason': '🐎 黑马潜力',
                  'final_conclusion': '🎯 最终结论',
                };
                const label = labels[key] || key;
                return `<div style="background:rgba(30,41,59,0.96);padding:12px 16px;border-radius:10px;margin-bottom:8px;font-size:13.5px;line-height:1.9;border-left:4px solid #ffb300;color:#e2e8f0;">
                  <strong>${label}</strong><br>${val}
                </div>`;
              }).join('')}
            </div>
          ` : ''}
          
          ${s.confidence ? `<div style="margin-top:12px;font-size:14px;color:#90a4ae;font-weight:600;">信心指数：${s.confidence === '高' ? '🟢' : s.confidence === '中' ? '🟡' : '🔴'} ${s.confidence}</div>` : ''}
        </div>
      `;
    } else {
      // 降级显示原始文本
      html = `<div style="text-align:left;font-size:14px;line-height:1.9;white-space:pre-wrap;">${data.prediction || '暂无预测结果'}</div>`;
    }
    
    resultDiv.innerHTML = html;
    resultDiv.classList.add('show');
    setTimeout(() => resultDiv.classList.add('success-pop'), 100);
    
  } catch (e) {
    $('champion-error').textContent = '⚠️ 冠军预测失败，请稍后重试';
    $('champion-error').classList.add('show');
  } finally {
    btn.disabled = false;
    btn.innerHTML = '🏆 AI预测冠军';
  }
}

// ===================== 5. 今日总结 =====================

async function load_summary() {
  const now = new Date();
  const dateStr = `${now.getFullYear()}-${String(now.getMonth()+1).padStart(2,'0')}-${String(now.getDate()).padStart(2,'0')}`;
  $('summary-date-text').textContent = `📅 ${dateStr} 世界杯赛事总结`;
}

async function doGenerateSummary() {
  const btn = $('summary-btn');
  const contentDiv = $('summary-content');
  
  btn.disabled = true;
  btn.innerHTML = '🔄 AI生成中...';
  contentDiv.classList.remove('show');
  
  contentDiv.innerHTML = `
    <div style="text-align:center;padding:30px;">
      <div class="spinner" style="width:32px;height:32px;margin:0 auto 12px;"></div>
      <p style="color:var(--text-light);font-size:13px;">AI正在撰写今日赛事报告...</p>
    </div>
  `;
  
  try {
    const res = await apiPost('/api/summary/today');
    const data = res.data || {};
    
    // === 顶部分数行（精简） ===
    let headerHtml = '';
    if (data.stats) {
      const s = data.stats;
      const finishedHtml = data.finished_matches && data.finished_matches.length > 0
        ? data.finished_matches.map(m => 
            `<span style="font-size:13px;">${getFlag(m.home)} ${m.home} <strong>${m.score}</strong> ${m.away}</span>`
          ).join('&nbsp;&nbsp;|&nbsp;&nbsp;')
        : '暂无';
      
      headerHtml = `
        <div style="display:flex;align-items:center;gap:12px;flex-wrap:wrap;margin-bottom:14px;padding-bottom:14px;border-bottom:1px solid var(--border);">
          <span style="font-size:12px;color:var(--text-light);">
            📅 ${s.date || ''} &nbsp;|&nbsp; ${s.total_matches}场 · ${s.finished}场完结
          </span>
          <span style="font-size:12px;color:var(--text-light);">|</span>
          <span style="font-size:12px;">${finishedHtml}</span>
        </div>
      `;
    }
    
    $('summary-meta').innerHTML = headerHtml;
    
    // === AI总结内容 - 折叠式卡片设计 ===
    const summaryText = data.summary || '暂无总结内容';
    
    // 将AI的markdown分段解析成可折叠卡片
    const sections = [];
    let currentSection = null;
    
    summaryText.split('\n').forEach(line => {
      const headerMatch = line.match(/^###\s+(.+)/);
      if (headerMatch) {
        if (currentSection) sections.push(currentSection);
        currentSection = { title: headerMatch[1].trim(), content: [] };
      } else if (currentSection) {
        currentSection.content.push(line);
      }
    });
    if (currentSection) sections.push(currentSection);
    
    // 如果没解析出分段，整段作为内容
    let bodyHtml = '';
    if (sections.length > 0) {
      bodyHtml = sections.map((sec, i) => {
        const isFirst = i === 0;
        const contentText = sec.content.join('\n').trim();
        // 把加粗标记转成html
        const formatted = contentText
          .replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>')
          .replace(/\n\n/g, '</p><p style="margin:6px 0;">')
          .replace(/\n/g, '<br>');
        
        const icons = {
          '比赛回顾': '⚽',
          '积分': '📊',
          '球队点评': '👥',
          '明日看点': '🔮',
          '热点': '🔥',
          '总结': '📌',
        };
        const icon = Object.entries(icons).find(([k]) => sec.title.includes(k))?.[1] || '📌';
        
        return `
          <details ${isFirst ? 'open' : ''} style="margin-bottom:8px;">
            <summary style="cursor:pointer;padding:10px 14px;background:var(--bg);border-radius:10px;font-size:14px;font-weight:600;display:flex;align-items:center;gap:8px;transition:var(--transition);">
              <span style="font-size:16px;">${icon}</span>
              <span>${sec.title}</span>
              <span style="margin-left:auto;font-size:11px;color:var(--text-light);">${isFirst ? '▼' : '▶'}</span>
            </summary>
            <div style="padding:10px 14px 4px;font-size:13px;line-height:1.8;color:var(--text);">
              <p style="margin:4px 0;">${formatted}</p>
            </div>
          </details>
        `;
      }).join('');
    } else {
      // 降级：没有分段，直接显示
      bodyHtml = `
        <div style="padding:14px;font-size:13px;line-height:1.8;">
          ${escapeHtml(summaryText).replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>').replace(/\n/g, '<br>')}
        </div>
      `;
    }
    
    contentDiv.innerHTML = `
      <div style="background:var(--card-bg);border-radius:var(--radius);border:1px solid var(--border);overflow:hidden;box-shadow:var(--shadow);">
        <div style="padding:16px 18px;background:linear-gradient(135deg,var(--primary),var(--primary-light));">
          <div style="display:flex;align-items:center;gap:10px;color:white;">
            <span style="font-size:22px;">📰</span>
            <div>
              <div style="font-size:15px;font-weight:700;">今日世界杯赛事报告</div>
              <div style="font-size:11px;opacity:0.7;">AI自动生成 · 点击标题展开详情</div>
            </div>
          </div>
        </div>
        <div style="padding:14px 18px;">
          ${headerHtml}
          ${bodyHtml}
          <div style="margin-top:8px;padding-top:10px;border-top:1px solid var(--border);text-align:right;font-size:10px;color:var(--text-light);">
            🤖 由AI自动生成 · 仅供参考
          </div>
        </div>
      </div>
    `;
    
    contentDiv.classList.add('show');
    
  } catch (e) {
    $('summary-error').textContent = '⚠️ 生成失败，请稍后重试';
    $('summary-error').classList.add('show');
  } finally {
    btn.disabled = false;
    btn.innerHTML = '🤖 AI生成今日总结';
  }
}

// ===================== 6. AI问答（SSE流式 + 历史记录 + 暂停 + 联网搜索 + 深度思考） =====================

let chatHistory = [];
let isStreaming = false;
let currentAbortController = null;
let _currentChatId = null; // 当前对话ID

function load_chat() {
  refreshHistoryList();
  
  const input = $('chat-input');
  if (input) {
    input.addEventListener('keydown', function(e) {
      if (e.key === 'Enter' && !e.shiftKey) {
        e.preventDefault();
        sendChatMessage();
      }
    });
    input.addEventListener('input', function() {
      this.style.height = 'auto';
      this.style.height = Math.min(this.scrollHeight, 120) + 'px';
    });
  }
}

// ===== 历史记录管理 =====

function getHistoryKey() { return 'wc_chat_history_index'; }
function getChatKey(id) { return 'wc_chat_' + id; }

function getHistoryIndex() {
  try {
    return JSON.parse(localStorage.getItem(getHistoryKey()) || '[]');
  } catch(e) { return []; }
}

function saveHistoryIndex(index) {
  localStorage.setItem(getHistoryKey(), JSON.stringify(index));
}

function loadChatFromStorage(id) {
  try {
    const raw = localStorage.getItem(getChatKey(id));
    if (!raw) return null;
    const data = JSON.parse(raw);
    return data;
  } catch(e) { return null; }
}

function saveChatToStorage(id, title, messages) {
  localStorage.setItem(getChatKey(id), JSON.stringify({
    id: id,
    title: title,
    time: Date.now(),
    messages: messages,
    count: messages.length
  }));
}

function deleteChatFromStorage(id) {
  localStorage.removeItem(getChatKey(id));
  let index = getHistoryIndex();
  index = index.filter(i => i.id !== id);
  saveHistoryIndex(index);
}

function refreshHistoryList() {
  const list = $('chat-history-list');
  if (!list) return;
  
  const index = getHistoryIndex();
  
  if (index.length === 0) {
    list.innerHTML = '<div style="padding:20px;text-align:center;font-size:13px;color:var(--text-light);">暂无历史记录<br><span style="font-size:11px;">发送消息后自动保存</span></div>';
    return;
  }
  
  // 按时间倒序
  index.sort((a, b) => b.time - a.time);
  
  list.innerHTML = index.map(item => {
    const date = new Date(item.time);
    const timeStr = `${date.getMonth()+1}/${date.getDate()} ${String(date.getHours()).padStart(2,'0')}:${String(date.getMinutes()).padStart(2,'0')}`;
    const isActive = item.id === _currentChatId;
    return `
      <div class="chat-history-item ${isActive ? 'active' : ''}" onclick="loadHistoryChat('${item.id}')" title="${escapeHtml(item.title)}">
        <span class="h-time">🕐 ${timeStr}</span>
        <span class="h-preview">${escapeHtml(item.title)}</span>
        <span class="h-count">${item.count}条</span>
        <button class="h-delete" onclick="event.stopPropagation();deleteHistoryChat('${item.id}')" title="删除此对话">✕</button>
      </div>
    `;
  }).join('');
}

function newChat() {
  if (isStreaming) {
    stopStreaming();
  }
  
  // 重置状态
  _currentChatId = null;
  chatHistory = [];
  
  // 重置聊天界面
  const msgArea = $('chat-messages');
  msgArea.innerHTML = `
    <div class="chat-message bot">
      <div class="chat-avatar">🤖</div>
      <div class="chat-bubble">
        <strong>👋 你好！我是AI世界杯助手</strong><br><br>
        我可以回答你关于2026美加墨世界杯的任何问题，比如：<br>
        • 今天的比赛结果怎么样？<br>
        • 分析一下各小组出线形势<br>
        • C组积分榜最新情况<br>
        • 巴西队本届表现如何？<br>
        • 阿根廷的夺冠概率<br><br>
        <span style="font-size:12px;color:var(--text-light);">📌 我实时了解最新的比赛数据和积分榜</span>
      </div>
    </div>
  `;
  refreshHistoryList();
}

function loadHistoryChat(id) {
  if (isStreaming) {
    stopStreaming();
  }
  
  const data = loadChatFromStorage(id);
  if (!data) {
    deleteChatFromStorage(id);
    refreshHistoryList();
    return;
  }
  
  _currentChatId = id;
  chatHistory = data.messages || [];
  
  // 重建聊天界面
  const msgArea = $('chat-messages');
  msgArea.innerHTML = '';
  
  (data.messages || []).forEach(msg => {
    addChatMessage(msg.role, msg.content, false);
  });
  
  refreshHistoryList();
}

function deleteHistoryChat(id) {
  if (!confirm('确定删除此对话记录吗？')) return;
  
  // 如果当前正在查看这个对话，清空界面
  if (_currentChatId === id) {
    newChat();
  }
  
  deleteChatFromStorage(id);
  refreshHistoryList();
}

function saveCurrentChat() {
  if (chatHistory.length === 0) return;
  
  // 取第一条用户消息作为标题
  const firstUserMsg = chatHistory.find(m => m.role === 'user');
  const title = firstUserMsg ? firstUserMsg.content.slice(0, 20) + (firstUserMsg.content.length > 20 ? '...' : '') : '新对话';
  
  const now = Date.now();
  if (!_currentChatId) {
    _currentChatId = 'chat_' + now;
  }
  
  saveChatToStorage(_currentChatId, title, chatHistory);
  
  // 更新索引
  let index = getHistoryIndex();
  const existing = index.findIndex(i => i.id === _currentChatId);
  const entry = { id: _currentChatId, title: title, time: now, count: chatHistory.length };
  
  if (existing >= 0) {
    index[existing] = entry;
  } else {
    index.push(entry);
  }
  
  saveHistoryIndex(index);
  refreshHistoryList();
}

// ===== 暂停按钮 =====

function stopStreaming() {
  if (currentAbortController) {
    currentAbortController.abort();
    currentAbortController = null;
  }
  isStreaming = false;
  
  // 恢复发送按钮
  const sendBtn = $('chat-send-btn');
  const stopBtn = $('chat-stop-btn');
  if (sendBtn) { sendBtn.style.display = ''; sendBtn.disabled = false; }
  if (stopBtn) stopBtn.style.display = 'none';
  
  // 移除光标
  const cursorEl = document.querySelector('.chat-streaming-cursor');
  if (cursorEl) cursorEl.classList.remove('chat-streaming-cursor');
}

// ===== 发送消息 =====

async function sendChatMessage() {
  if (isStreaming) return;
  
  const input = $('chat-input');
  const msgArea = $('chat-messages');
  const question = input.value.trim();
  
  if (!question) return;
  
  // 清空输入
  input.value = '';
  input.style.height = 'auto';
  
  // 添加用户消息
  addChatMessage('user', question);
  chatHistory.push({ role: 'user', content: question });
  
  // 显示"思考中"指示器
  const thinkingId = 'chat-thinking-' + Date.now();
  msgArea.innerHTML += `
    <div class="chat-message bot" id="${thinkingId}">
      <div class="chat-avatar">🤖</div>
      <div class="chat-bubble">
        <div class="chat-typing">
          <span></span><span></span><span></span>
        </div>
      </div>
    </div>
  `;
  msgArea.scrollTop = msgArea.scrollHeight;
  
  // 切换到停止按钮
  isStreaming = true;
  const sendBtn = $('chat-send-btn');
  const stopBtn = $('chat-stop-btn');
  sendBtn.style.display = 'none';
  sendBtn.disabled = true;
  
  if (!stopBtn) {
    // 动态创建停止按钮
    const area = $('chat-input-area');
    const btn = document.createElement('button');
    btn.id = 'chat-stop-btn';
    btn.textContent = '⏹ 停止';
    btn.onclick = stopStreaming;
    area.insertBefore(btn, sendBtn.nextSibling);
  }
  $('chat-stop-btn').style.display = '';
  
  currentAbortController = new AbortController();
  
  try {
    const headers = { 'Content-Type': 'application/json' };
    const csrf = getCsrfToken();
    if (csrf) headers['X-CSRF-Token'] = csrf;
    
    const response = await fetch(`${API_BASE}/api/chat/stream`, {
      method: 'POST',
      headers: headers,
      body: JSON.stringify({ 
        question: question, 
        history: chatHistory.slice(-10)
      }),
      signal: currentAbortController.signal,
    });
    
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    
    // 移除思考指示器
    const thinkingEl = $(thinkingId);
    if (thinkingEl) thinkingEl.remove();
    
    // 创建bot消息容器
    const msgId = 'chat-msg-' + Date.now();
    msgArea.innerHTML += `
      <div class="chat-message bot" id="${msgId}">
        <div class="chat-avatar">🤖</div>
        <div class="chat-bubble chat-streaming-cursor" id="${msgId}-content"></div>
      </div>
    `;
    
    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let fullAnswer = '';
    let cleanAnswer = '';      // 去掉AGENT_STATUS后的纯净答案
    let buffer = '';
    let stoppedEarly = false;
    let inAgentStatus = false;
    let agentStatusText = '';
    
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      
      buffer += decoder.decode(value, { stream: true });
      const lines = buffer.split('\n');
      buffer = lines.pop() || '';
      
      for (const line of lines) {
        if (line.startsWith('data: ')) {
          const data = line.slice(6);
          if (data === '[DONE]') continue;
          
          const token = data.replace(/\\n/g, '\n').replace(/\\r/g, '\r');
          fullAnswer += token;
          
          // 处理Agent状态标记（兼容同一token和跨token两种情况）
          if (token.includes('[AGENT_STATUS]')) {
            const fullMatch = token.match(/\[AGENT_STATUS\]([\s\S]*?)\[\/AGENT_STATUS\]/);
            if (fullMatch) {
              // 两个标记在同一token中 — 直接显示状态气泡
              inAgentStatus = false;
              const statText = fullMatch[1].trim();
              const contentEl = $(`${msgId}-content`);
              if (contentEl && statText) {
                contentEl.innerHTML = '<span class="agent-status">' + escapeHtml(statText) + '</span>';
                msgArea.scrollTop = msgArea.scrollHeight;
              }
              // 提取标记后面的正文内容
              const after = token.slice(token.indexOf('[/AGENT_STATUS]') + '[/AGENT_STATUS]'.length);
              if (after.trim()) {
                cleanAnswer += after;
                const ce = $(`${msgId}-content`);
                if (ce) { ce.textContent = cleanAnswer; msgArea.scrollTop = msgArea.scrollHeight; }
              }
              agentStatusText = '';
              continue;
            }
            // 只有开始标记（跨token情况）
            inAgentStatus = true;
            agentStatusText = token.split('[AGENT_STATUS]')[1] || '';
            continue;
          }
          if (inAgentStatus && token.includes('[/AGENT_STATUS]')) {
            inAgentStatus = false;
            const statusPart = token.split('[/AGENT_STATUS]')[0];
            agentStatusText += statusPart;
            const contentEl = $(`${msgId}-content`);
            if (contentEl && agentStatusText.trim()) {
              contentEl.innerHTML = '<span class="agent-status">' + escapeHtml(agentStatusText.trim()) + '</span>';
              msgArea.scrollTop = msgArea.scrollHeight;
            }
            // 提取 [/AGENT_STATUS] 后面的正文
            const after = token.slice(token.indexOf('[/AGENT_STATUS]') + '[/AGENT_STATUS]'.length);
            if (after.trim()) {
              cleanAnswer += after;
              const ce = $(`${msgId}-content`);
              if (ce) { ce.textContent = cleanAnswer; msgArea.scrollTop = msgArea.scrollHeight; }
            }
            agentStatusText = '';
            continue;
          }
          if (inAgentStatus) {
            agentStatusText += token;
            continue;
          }
          
          cleanAnswer += token;
          
          const contentEl = $(`${msgId}-content`);
          if (contentEl) {
            contentEl.textContent = cleanAnswer;
            msgArea.scrollTop = msgArea.scrollHeight;
          }
        }
      }
    }
    
    // 检查是否被中止
    if (currentAbortController && currentAbortController.signal.aborted) {
      stoppedEarly = true;
    }
    
    // 移除光标，渲染最终Markdown
    const contentEl = $(`${msgId}-content`);
    if (contentEl) {
      contentEl.classList.remove('chat-streaming-cursor');
      contentEl.textContent = cleanAnswer;
    }
    
    if (cleanAnswer) {
      chatHistory.push({ role: 'assistant', content: cleanAnswer });
      saveCurrentChat();
    }
    
  } catch (e) {
    if (e.name === 'AbortError') {
      // 用户手动停止，保留已有内容
      const thinkingEl = $(thinkingId);
      if (thinkingEl) {
        // 思考指示器还在，说明还没开始输出就被停止了
        thinkingEl.querySelector('.chat-bubble').innerHTML = `
          ⏹ 已停止生成<br>
          <span style="font-size:12px;color:var(--text-light);">点击发送继续提问</span>
        `;
      }
    } else {
      const thinkingEl = $(thinkingId);
      if (thinkingEl) {
        thinkingEl.querySelector('.chat-bubble').innerHTML = `
          ⚠️ 请求失败，请稍后重试<br>
          <span style="font-size:12px;color:var(--text-light);">请稍后重试</span>
        `;
      }
      console.error('Chat error:', e);
    }
  } finally {
    isStreaming = false;
    if (currentAbortController) {
      currentAbortController = null;
    }
    const sendBtn = $('chat-send-btn');
    const stopBtn = $('chat-stop-btn');
    if (sendBtn) { sendBtn.style.display = ''; sendBtn.disabled = false; }
    if (stopBtn) stopBtn.style.display = 'none';
    msgArea.scrollTop = msgArea.scrollHeight;
  }
}

function addChatMessage(role, content, save = true) {
  const msgArea = $('chat-messages');
  const isUser = role === 'user';
  msgArea.innerHTML += `
    <div class="chat-message ${isUser ? 'user' : 'bot'}">
      <div class="chat-avatar">${isUser ? '👤' : '🤖'}</div>
      <div class="chat-bubble">${escapeHtml(content)}</div>
    </div>
  `;
  msgArea.scrollTop = msgArea.scrollHeight;
}

function escapeHtml(text) {
  const div = document.createElement('div');
  div.textContent = text;
  return div.innerHTML;
}


// ===================== 初始化 =====================

document.addEventListener('DOMContentLoaded', function() {
  const now = new Date();
  const dateStr = `${now.getFullYear()}年${now.getMonth()+1}月${now.getDate()}日`;
  $('header-date').textContent = `📅 ${dateStr}`;
  
  // 检查后端连接
  apiGet('/api/health')
    .then(r => {
      $('status-dot').className = 'status-dot online';
      $('status-text').textContent = '🟢 服务在线';
      $('status-text').title = `v${r.version} | ${r.teams}支球队 | ${r.matches}场比赛`;
    })
    .catch(() => {
      $('status-dot').className = 'status-dot offline';
      $('status-text').textContent = '🔴 服务离线';
    });
  
  // 默认加载赛程
  switchTab('schedule');
  
  // 导航点击
  document.querySelectorAll('.nav-tab').forEach(tab => {
    tab.addEventListener('click', () => {
      switchTab(tab.dataset.tab);
    });
  });
  
  // 键盘快捷键
  document.addEventListener('keydown', e => {
    const tab = $('page-predict');
    if (e.key === 'Enter' && tab && tab.classList.contains('active')) {
      doPredict();
    }
    // 数字键 1-8 切换标签
    const tabOrder = ['schedule','standings','predict','champion','compare','dashboard','summary','chat'];
    const num = parseInt(e.key);
    if (num >= 1 && num <= 8) {
      e.preventDefault();
      switchTab(tabOrder[num - 1]);
    }
  });
  
  // ===== 自动检测：今天比赛是否全部完成，自动拉取总结 =====
  checkTodayComplete();
  setInterval(checkTodayComplete, 30000); // 每30秒检查一次
});

/**
 * 检测今天的比赛是否全部完成，若完成则自动切换到总结tab
 */
async function checkTodayComplete() {
  try {
    const res = await apiGet('/api/summary/today/status');
    const data = res.data;
    
    if (data.all_complete) {
      const updateInfo = data.update_status || {};
      
      // 更新赛程tab顶部提示
      const scheduleBanner = document.querySelector('.schedule-container');
      if (scheduleBanner && !document.getElementById('auto-summary-banner')) {
        const banner = document.createElement('div');
        banner.id = 'auto-summary-banner';
        banner.style.cssText = 'margin-bottom:16px;padding:16px 20px;background:linear-gradient(135deg,#e8f5e9,#a5d6a7);border-radius:12px;font-size:14px;';
        
        // 构建状态列表
        let statusItems = '';
        const checks = [
          { done: true, label: '📅 赛程状态', icon: '✅' },
          { done: true, label: '📊 积分榜', icon: '✅' },
          { done: updateInfo.predictions_done, label: '🔮 单场预测', icon: updateInfo.predictions_done ? '✅' : '🔄' },
          { done: updateInfo.champion_done, label: '🏆 冠军预测', icon: updateInfo.champion_done ? '✅' : '🔄' },
          { done: data.summary_generated, label: '📰 今日总结', icon: data.summary_generated ? '✅' : '🔄' },
        ];
        checks.forEach(c => {
          statusItems += `<span style="font-size:13px;">${c.icon} ${c.label}</span>`;
        });
        
        banner.innerHTML = `
          <div style="display:flex;align-items:center;gap:12px;flex-wrap:wrap;width:100%;">
            <span style="font-size:24px;">🎉</span>
            <div style="flex:1;">
              <strong style="font-size:15px;">今日比赛已全部完结！</strong>
              <div style="display:flex;gap:12px;margin-top:6px;flex-wrap:wrap;">
                ${statusItems}
              </div>
            </div>
            <a href="javascript:switchTab('summary')" style="padding:8px 16px;background:var(--primary);color:white;border-radius:8px;font-size:13px;text-decoration:none;white-space:nowrap;">
              📰 查看总结 →
            </a>
          </div>
        `;
        scheduleBanner.parentNode.insertBefore(banner, scheduleBanner);
      }
      
      // 如果用户在总结tab，自动展示
      const summarySection = $('page-summary');
      if (summarySection && summarySection.classList.contains('active') && !summarySection.dataset.autoLoaded) {
        summarySection.dataset.autoLoaded = 'true';
        if (!$('summary-content')?.classList.contains('show')) {
          doGenerateSummary();
        }
      }
    }
  } catch (e) {
    console.log('检测比赛状态失败（可能服务刚启动）:', e.message);
  }
}

// ===================== 7. 球队对比（新功能） =====================

async function load_compare() {
  try {
    const res = await apiGet('/api/teams');
    const groups = res.data || {};
    let opts = '<option value="">-- 选择球队 --</option>';
    Object.keys(groups).sort().forEach(g => {
      opts += `<optgroup label="${g}组">`;
      groups[g].forEach(t => {
        opts += `<option value="${t.name}">${t.flag || ''} ${t.name}</option>`;
      });
      opts += '</optgroup>';
    });
    $('compare-team-a').innerHTML = opts;
    $('compare-team-b').innerHTML = opts;
    window._teamFlags = window._teamFlags || {};
    Object.values(groups).flat().forEach(t => { window._teamFlags[t.name] = t.flag || ''; });
  } catch(e) { console.error('加载球队失败:', e); }
}

async function doCompare() {
  const teamA = $('compare-team-a').value;
  const teamB = $('compare-team-b').value;
  const resultDiv = $('compare-result');
  const placeholder = $('compare-placeholder');
  
  if (!teamA || !teamB || teamA === teamB) {
    resultDiv.innerHTML = '<div class="error-message show">⚠️ 请选择两支不同的球队</div>';
    return;
  }
  
  if (placeholder) placeholder.style.display = 'none';
  resultDiv.innerHTML = '<div class="loading"><div class="spinner"></div><p>AI正在综合对比分析...</p></div>';
  
  try {
    const [standingsRes, teamsRes] = await Promise.all([
      apiGet('/api/standings'),
      apiGet('/api/teams')
    ]);
    
    const standings = standingsRes.data || {};
    const teamsData = teamsRes.data || {};
    
    // 找两队所在的组
    let groupA = '', groupB = '';
    for (const [g, members] of Object.entries(teamsData)) {
      if (members.some(t => t.name === teamA)) groupA = g;
      if (members.some(t => t.name === teamB)) groupB = g;
    }
    const stA = (standings[groupA] || []).find(s => s.team === teamA);
    const stB = (standings[groupB] || []).find(s => s.team === teamB);
    
    const flag = (name) => (window._teamFlags || {})[name] || '🏳️';
    
    function statRow(label, valA, valB, higherBetter) {
      let colorA = valA > valB ? '#2e7d32' : valA < valB ? '#c62828' : 'inherit';
      let colorB = valB > valA ? '#2e7d32' : valB < valA ? '#c62828' : 'inherit';
      if (!higherBetter) {
        // 失球等越低越好
        [colorA, colorB] = [colorB, colorA];
      }
      return `
        <tr>
          <td style="text-align:right;padding:6px;font-weight:${valA > valB ? '700' : '400'};color:${colorA};">${valA}</td>
          <td style="text-align:center;padding:6px;font-size:12px;color:var(--text-light);">${label}</td>
          <td style="padding:6px;font-weight:${valB > valA ? '700' : '400'};color:${colorB};">${valB}</td>
        </tr>
      `;
    }
    
    resultDiv.innerHTML = `
      <div class="predict-result show" style="padding:0;border:none;margin-top:16px;">
        <div style="background:linear-gradient(135deg,#e8eaf6,#f3e5f5);border-radius:12px;padding:20px;border:2px solid #c5cae9;">
          <div style="text-align:center;margin-bottom:16px;">
            <div style="font-size:18px;font-weight:700;">
              ${flag(teamA)} ${teamA} vs ${flag(teamB)} ${teamB}
            </div>
            <span style="font-size:12px;color:var(--text-light);">${groupA}组 vs ${groupB}组</span>
          </div>
          <table style="width:100%;border-collapse:collapse;font-size:14px;">
            <thead>
              <tr style="border-bottom:2px solid var(--border);">
                <th style="text-align:right;padding:8px;width:35%;">${flag(teamA)} ${teamA}</th>
                <th style="text-align:center;padding:8px;width:30%;font-size:12px;color:var(--text-light);">对比项</th>
                <th style="padding:8px;width:35%;">${flag(teamB)} ${teamB}</th>
              </tr>
            </thead>
            <tbody>
              ${stA && stB ? `
                ${statRow('积分', stA.points, stB.points, true)}
                ${statRow('已赛场次', stA.played, stB.played, true)}
                ${statRow('胜场', stA.win, stB.win, true)}
                ${statRow('进球数', stA.goals_for, stB.goals_for, true)}
                ${statRow('失球数', stA.goals_against, stB.goals_against, false)}
                ${statRow('净胜球', stA.goal_diff, stB.goal_diff, true)}
              ` : '<tr><td colspan="3" style="text-align:center;padding:12px;color:var(--text-light);">暂无小组赛数据</td></tr>'}
            </tbody>
          </table>
        </div>
      </div>
    `;
  } catch(e) {
    resultDiv.innerHTML = '<div class="error-message show">⚠️ 对比分析失败，请稍后重试</div>';
  }
}

// ===================== 8. 数据统计面板（新功能） =====================

async function load_dashboard() {
  const container = $('dashboard-content');
  showLoading('dashboard-content', '⏳ 加载统计数据...');
  
  try {
    const [standingsRes, scheduleRes, statsRes] = await Promise.all([
      apiGet('/api/standings'),
      apiGet('/api/schedule'),
      apiGet('/api/stats')
    ]);
    
    const standings = standingsRes.data || {};
    const matches = scheduleRes.data || [];
    const sysStats = statsRes.data || {};
    
    // 计算各项数据
    const finished = matches.filter(m => m.status === 'finished');
    const upcoming = matches.filter(m => m.status === 'scheduled');
    const totalGoals = finished.reduce((s, m) => s + (m.home_score || 0) + (m.away_score || 0), 0);
    const avgGoals = finished.length > 0 ? (totalGoals / finished.length).toFixed(1) : '0';
    const completionRate = sysStats.total_matches ? ((finished.length / sysStats.total_matches) * 100).toFixed(1) : '0';
    const groupStageDone = finished.length >= 72;  // 小组赛72场全部完成
    
    // 各队总进球
    const teamGoals = {};
    finished.forEach(m => {
      teamGoals[m.home_team] = (teamGoals[m.home_team] || 0) + (m.home_score || 0);
      teamGoals[m.away_team] = (teamGoals[m.away_team] || 0) + (m.away_score || 0);
    });
    const topScorers = Object.entries(teamGoals).sort((a, b) => b[1] - a[1]).slice(0, 5);
    
    // 零封统计
    const cleanSheets = {};
    finished.forEach(m => {
      if (m.away_score === 0) cleanSheets[m.home_team] = (cleanSheets[m.home_team] || 0) + 1;
      if (m.home_score === 0) cleanSheets[m.away_team] = (cleanSheets[m.away_team] || 0) + 1;
    });
    const topDefense = Object.entries(cleanSheets).sort((a, b) => b[1] - a[1]).slice(0, 5);
    
    // 比分分布统计
    const scoreDist = {};
    finished.forEach(m => {
      const key = `${m.home_score}-${m.away_score}`;
      scoreDist[key] = (scoreDist[key] || 0) + 1;
    });
    const topScores = Object.entries(scoreDist).sort((a, b) => b[1] - a[1]).slice(0, 6);
    
    // 胜平负统计
    let totalWins = 0, totalDraws = 0;
    finished.forEach(m => {
      if (m.home_score > m.away_score || m.away_score > m.home_score) totalWins++;
      else totalDraws++;
    });
    const winRate = finished.length > 0 ? ((totalWins / finished.length) * 100).toFixed(1) : '0';
    const drawRate = finished.length > 0 ? ((totalDraws / finished.length) * 100).toFixed(1) : '0';
    
    // 最大比分差
    let biggestWin = { diff: 0, match: '' };
    finished.forEach(m => {
      const diff = Math.abs((m.home_score || 0) - (m.away_score || 0));
      if (diff > biggestWin.diff) {
        biggestWin = { diff, match: `${m.home_team} ${m.home_score}-${m.away_score} ${m.away_team}` };
      }
    });
    
    // 进球区间分布
    const goalRanges = { '0球': 0, '1-2球': 0, '3-4球': 0, '5+球': 0 };
    finished.forEach(m => {
      const g = (m.home_score || 0) + (m.away_score || 0);
      if (g === 0) goalRanges['0球']++;
      else if (g <= 2) goalRanges['1-2球']++;
      else if (g <= 4) goalRanges['3-4球']++;
      else goalRanges['5+球']++;
    });
    const maxGoalRange = Math.max(...Object.values(goalRanges), 1);
    
    const flag = (name) => (window._teamFlags || {})[name] || '🏳️';
    
    // 各小组前三名排行
    let groupSummaryHtml = '';
    const sortedGroups = Object.entries(standings).sort((a, b) => a[0].localeCompare(b[0]));
    sortedGroups.forEach(([g, teams]) => {
      if (teams && teams.length > 0) {
        groupSummaryHtml += `<div style="margin-bottom:8px;">
          <div style="font-size:13px;font-weight:700;color:var(--primary);margin-bottom:4px;">${g}组</div>
          <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap;">`;
        teams.slice(0, 4).forEach((t, i) => {
          const medal = i === 0 ? '🥇' : i === 1 ? '🥈' : i === 2 ? '🥉' : `${i+1}.`;
          groupSummaryHtml += `<span style="font-size:12px;padding:2px 8px;background:var(--hover);border-radius:12px;">${medal} ${flag(t.team)} ${t.team} <strong>${t.points}</strong>分</span>`;
        });
        groupSummaryHtml += `</div></div>`;
      }
    });
    
    // 进球分布进度条
    const goalDistBars = Object.entries(goalRanges).map(([range, count]) => {
      const pct = (count / maxGoalRange * 100);
      const colors = { '0球': '#888', '1-2球': '#1565c0', '3-4球': '#e65100', '5+球': '#c62828' };
      return `<div style="display:flex;align-items:center;gap:8px;margin:4px 0;">
        <span style="width:40px;font-size:11px;color:var(--text-light);">${range}</span>
        <div style="flex:1;height:18px;background:var(--hover);border-radius:9px;overflow:hidden;">
          <div style="height:100%;width:${pct}%;background:${colors[range]};border-radius:9px;transition:width 0.6s;"></div>
        </div>
        <span style="width:30px;font-size:12px;font-weight:600;text-align:right;">${count}</span>
      </div>`;
    }).join('');
    
    // 比分分布进度条
    const maxScoreCount = Math.max(...topScores.map(s => s[1]), 1);
    const scoreBars = topScores.map(([score, count]) => {
      const pct = (count / maxScoreCount * 100);
      return `<div style="display:flex;align-items:center;gap:8px;margin:4px 0;">
        <span style="width:50px;font-size:12px;font-weight:600;text-align:right;">${score}</span>
        <div style="flex:1;height:18px;background:var(--hover);border-radius:9px;overflow:hidden;">
          <div style="height:100%;width:${pct}%;background:linear-gradient(90deg,#42a5f5,#1e88e5);border-radius:9px;"></div>
        </div>
        <span style="width:24px;font-size:12px;font-weight:600;text-align:right;">${count}</span>
      </div>`;
    }).join('');
    
    // 胜率圆环（用CSS模拟）
    const winDeg = (parseFloat(winRate) / 100) * 360;
    const drawDeg = (parseFloat(drawRate) / 100) * 360;
    
    let html = `
      <!-- 进度条：赛事完成率 -->
      <div style="margin-bottom:16px;">
        <div style="display:flex;justify-content:space-between;font-size:12px;color:var(--text-light);margin-bottom:4px;">
          <span>📊 赛事进度${groupStageDone ? ' <b style="color:#4ade80;">✅ 小组赛已完赛</b>' : ''}</span>
          <span>${finished.length} / ${sysStats.total_matches || 104} 场完成 (${completionRate}%)</span>
        </div>
        <div style="height:8px;background:var(--hover);border-radius:4px;overflow:hidden;">
          <div style="height:100%;width:${completionRate}%;background:linear-gradient(90deg,#66bb6a,#43a047);border-radius:4px;transition:width 1s;"></div>
        </div>
      </div>
    
      <!-- 统计卡片 - 玻璃质感 -->
      <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(130px,1fr));gap:10px;margin-bottom:18px;">
        <div class="stat-card" style="background:rgba(59,130,246,0.12);backdrop-filter:blur(12px);border:1px solid rgba(59,130,246,0.25);padding:14px;border-radius:14px;text-align:center;">
          <div style="font-size:28px;font-weight:800;color:#60a5fa;text-shadow:0 0 20px rgba(96,165,250,0.3);">${finished.length}</div>
          <div style="font-size:11px;color:rgba(96,165,250,0.85);font-weight:600;">已完赛场次</div>
        </div>
        <div class="stat-card" style="background:rgba(34,197,94,0.12);backdrop-filter:blur(12px);border:1px solid rgba(34,197,94,0.25);padding:14px;border-radius:14px;text-align:center;">
          <div style="font-size:28px;font-weight:800;color:#4ade80;text-shadow:0 0 20px rgba(74,222,128,0.3);">${totalGoals}</div>
          <div style="font-size:11px;color:rgba(74,222,128,0.85);font-weight:600;">总进球数 ⚽</div>
        </div>
        <div class="stat-card" style="background:rgba(245,158,11,0.12);backdrop-filter:blur(12px);border:1px solid rgba(245,158,11,0.25);padding:14px;border-radius:14px;text-align:center;">
          <div style="font-size:28px;font-weight:800;color:#fbbf24;text-shadow:0 0 20px rgba(251,191,36,0.3);">${avgGoals}</div>
          <div style="font-size:11px;color:rgba(251,191,36,0.85);font-weight:600;">场均进球</div>
        </div>
        <div class="stat-card" style="background:rgba(168,85,247,0.12);backdrop-filter:blur(12px);border:1px solid rgba(168,85,247,0.25);padding:14px;border-radius:14px;text-align:center;">
          <div style="font-size:28px;font-weight:800;color:#c084fc;text-shadow:0 0 20px rgba(192,132,252,0.3);">${sysStats.total_teams || 48}</div>
          <div style="font-size:11px;color:rgba(192,132,252,0.85);font-weight:600;">参赛球队</div>
        </div>
        <div class="stat-card" style="background:rgba(239,68,68,0.12);backdrop-filter:blur(12px);border:1px solid rgba(239,68,68,0.25);padding:14px;border-radius:14px;text-align:center;">
          <div style="font-size:28px;font-weight:800;color:#f87171;text-shadow:0 0 20px rgba(248,113,113,0.3);">${upcoming.length}</div>
          <div style="font-size:11px;color:rgba(248,113,113,0.85);font-weight:600;">待进行比赛</div>
        </div>
        <div class="stat-card" style="background:rgba(6,182,212,0.12);backdrop-filter:blur(12px);border:1px solid rgba(6,182,212,0.25);padding:14px;border-radius:14px;text-align:center;">
          <div style="font-size:28px;font-weight:800;color:#22d3ee;text-shadow:0 0 20px rgba(34,211,238,0.3);">${biggestWin.diff}球</div>
          <div style="font-size:11px;color:rgba(34,211,238,0.85);font-weight:600;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;" title="${biggestWin.match}">最大分差</div>
        </div>
      </div>
      
      <!-- 第一行：进球排行 + 零封排行 + 胜率 -->
      <div style="display:grid;grid-template-columns:1fr 1fr 1fr;gap:14px;margin-bottom:16px;">
        <!-- 进球排行 -->
        <div style="background:rgba(59,130,246,0.08);backdrop-filter:blur(12px);border:1px solid rgba(59,130,246,0.18);border-radius:14px;padding:14px;">
          <div style="font-size:14px;font-weight:700;margin-bottom:10px;color:#60a5fa;">⚽ 进球最多 TOP5</div>
          ${topScorers.length > 0 ? topScorers.map(([team, goals], i) => `
            <div style="display:flex;align-items:center;gap:6px;padding:5px 0;border-bottom:1px solid var(--border);font-size:13px;">
              <span style="font-weight:700;color:var(--text-light);width:16px;">${i+1}</span>
              <span>${flag(team)} ${team}</span>
              <span style="margin-left:auto;font-weight:800;color:var(--primary);">${goals}球</span>
            </div>
          `).join('') : '<div style="font-size:12px;color:var(--text-light);">暂无数据</div>'}
        </div>
        <!-- 零封排行 -->
        <div style="background:rgba(34,197,94,0.08);backdrop-filter:blur(12px);border:1px solid rgba(34,197,94,0.18);border-radius:14px;padding:14px;">
          <div style="font-size:14px;font-weight:700;margin-bottom:10px;color:#4ade80;">🛡️ 零封最多 TOP5</div>
          ${topDefense.length > 0 ? topDefense.map(([team, cs], i) => `
            <div style="display:flex;align-items:center;gap:6px;padding:5px 0;border-bottom:1px solid var(--border);font-size:13px;">
              <span style="font-weight:700;color:var(--text-light);width:16px;">${i+1}</span>
              <span>${flag(team)} ${team}</span>
              <span style="margin-left:auto;font-weight:800;color:#2e7d32;">${cs}场</span>
            </div>
          `).join('') : '<div style="font-size:12px;color:var(--text-light);">暂无数据</div>'}
        </div>
        <!-- 胜率概况 -->
        <div style="background:rgba(168,85,247,0.08);backdrop-filter:blur(12px);border:1px solid rgba(168,85,247,0.18);border-radius:14px;padding:14px;">
          <div style="font-size:14px;font-weight:700;margin-bottom:10px;color:#c084fc;">📊 胜负分布</div>
          <div style="display:flex;align-items:center;gap:10px;height:80px;">
            <div style="flex:1;height:100%;display:flex;flex-direction:column;justify-content:flex-end;align-items:center;">
              <div style="width:100%;background:linear-gradient(180deg,#43a047,#2e7d32);border-radius:6px 6px 0 0;height:${parseFloat(winRate)}%;min-height:4px;transition:height 0.8s;"></div>
              <span style="font-size:11px;margin-top:4px;">🏆 胜</span>
              <span style="font-size:12px;font-weight:700;">${winRate}%</span>
            </div>
            <div style="flex:1;height:100%;display:flex;flex-direction:column;justify-content:flex-end;align-items:center;">
              <div style="width:100%;background:linear-gradient(180deg,#78909c,#546e7a);border-radius:6px 6px 0 0;height:${parseFloat(drawRate)}%;min-height:4px;transition:height 0.8s;"></div>
              <span style="font-size:11px;margin-top:4px;">🤝 平</span>
              <span style="font-size:12px;font-weight:700;">${drawRate}%</span>
            </div>
          </div>
        </div>
      </div>
      
      <!-- 第二行：进球分布 + 常见比分 -->
      <div style="display:grid;grid-template-columns:1fr 1fr;gap:14px;margin-bottom:16px;">
        <div style="background:rgba(245,158,11,0.08);backdrop-filter:blur(12px);border:1px solid rgba(245,158,11,0.18);border-radius:14px;padding:14px;">
          <div style="font-size:14px;font-weight:700;margin-bottom:10px;color:#fbbf24;">📈 单场进球分布</div>
          ${goalDistBars}
        </div>
        <div style="background:rgba(239,68,68,0.08);backdrop-filter:blur(12px);border:1px solid rgba(239,68,68,0.18);border-radius:14px;padding:14px;">
          <div style="font-size:14px;font-weight:700;margin-bottom:10px;color:#f87171;">🏅 最常出现比分</div>
          ${topScores.length > 0 ? scoreBars : '<div style="font-size:12px;color:var(--text-light);">暂无数据</div>'}
          <div style="margin-top:8px;font-size:11px;color:var(--text-light);">
            💡 共 ${finished.length} 场比赛，出现 ${Object.keys(scoreDist).length} 种不同比分
          </div>
        </div>
      </div>
      
      <!-- 第三行：各小组积分概况 -->
      <div style="background:rgba(6,182,212,0.08);backdrop-filter:blur(12px);border:1px solid rgba(6,182,212,0.18);border-radius:14px;padding:14px;margin-bottom:16px;">
        <div style="font-size:14px;font-weight:700;margin-bottom:10px;color:#22d3ee;">🏆 小组积分总览</div>
        <div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(200px,1fr));gap:6px;">
          ${groupSummaryHtml || '<div style="font-size:12px;color:var(--text-light);">暂无小组数据</div>'}
        </div>
      </div>
      
      <!-- 最大分差比赛 -->
      ${biggestWin.diff > 0 ? `
      <div style="background:rgba(245,158,11,0.1);backdrop-filter:blur(12px);border:1px solid rgba(245,158,11,0.25);border-radius:14px;padding:12px 16px;display:flex;align-items:center;gap:10px;font-size:13px;">
        <span style="font-size:20px;">🔥</span>
        <span style="color:rgba(255,255,255,0.9);">最大分差比赛：<strong style="color:#fbbf24;">${biggestWin.match}</strong>（差 ${biggestWin.diff} 球）</span>
      </div>
      ` : ''}
    `;
    
    container.innerHTML = html;
    
  } catch(e) {
    showError('dashboard-content', '加载统计失败，请稍后重试');
  }
}


// ===================== 深色模式切换 =====================

function toggleDarkMode() {
  const btn = $('darkModeBtn');
  const isDark = document.body.classList.contains('dark-mode');
  
  if (isDark) {
    document.body.classList.remove('dark-mode');
    btn.textContent = '🌙';
    btn.title = '切换深色模式';
    localStorage.setItem('wc_dark_mode', 'off');
  } else {
    document.body.classList.add('dark-mode');
    btn.textContent = '☀️';
    btn.title = '切换浅色模式';
    localStorage.setItem('wc_dark_mode', 'on');
  }
}

// 自动恢复深色模式
(function() {
  if (localStorage.getItem('wc_dark_mode') === 'on') {
    document.body.classList.add('dark-mode');
    const btn = $('darkModeBtn');
    if (btn) { btn.textContent = '☀️'; btn.title = '切换浅色模式'; }
  }
})();
