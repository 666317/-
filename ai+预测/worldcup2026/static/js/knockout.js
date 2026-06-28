// ========== Interactive Knockout Bracket v5.9 ==========
// Standard 9-column symmetric tournament tree: R32-R16-QF-SF | Final | SF-QF-R16-R32
var _koLoaded = false;
var _koMode = 'realtime';
var _koSimState = {};
var _koRealData = null;

// ===== Official 2026 World Cup Knockout Bracket Data (Beijing Time) =====
// Match ID keys, with: d=date, h=home, a=away, fH=from home match, fA=from away match
// Left Half (L): matches 1-8 R32 -> L1-L4 R16 -> L1-L2 QF -> L SF -> Final
// Right Half (R): matches 9-16 R32 -> R1-R4 R16 -> R1-R2 QF -> R SF -> Final

var BRACKET = {
  // ===== LEFT HALF - Round of 32 (8 matches) =====
  L_R32_1: { d:'6月29日 03:00', h:'南非',     a:'加拿大',   nR16:'L_R16_1' },
  L_R32_2: { d:'6月30日 04:30', h:'德国',     a:'巴拉圭',   nR16:'L_R16_2' },
  L_R32_3: { d:'6月30日 09:00', h:'荷兰',     a:'摩洛哥',   nR16:'L_R16_1' },
  L_R32_4: { d:'7月1日 05:00',  h:'法国',     a:'瑞典',     nR16:'L_R16_2' },
  L_R32_5: { d:'7月2日 04:00',  h:'比利时',   a:'塞内加尔', nR16:'L_R16_3' },
  L_R32_6: { d:'7月2日 08:00',  h:'美国',     a:'波黑',     nR16:'L_R16_4' },
  L_R32_7: { d:'7月3日 03:00',  h:'西班牙',   a:'奥地利',   nR16:'L_R16_3' },
  L_R32_8: { d:'7月3日 07:00',  h:'葡萄牙',   a:'克罗地亚', nR16:'L_R16_4' },

  // ===== RIGHT HALF - Round of 32 (8 matches) =====
  R_R32_1: { d:'6月30日 01:00', h:'巴西',     a:'日本',     nR16:'R_R16_1' },
  R_R32_2: { d:'7月1日 01:00',  h:'科特迪瓦', a:'挪威',     nR16:'R_R16_2' },
  R_R32_3: { d:'7月1日 09:00',  h:'墨西哥',   a:'厄瓜多尔', nR16:'R_R16_1' },
  R_R32_4: { d:'7月2日 00:00',  h:'英格兰',   a:'刚果(金)', nR16:'R_R16_2' },
  R_R32_5: { d:'7月3日 11:00',  h:'瑞士',     a:'阿尔及利亚',nR16:'R_R16_3' },
  R_R32_6: { d:'7月4日 02:00',  h:'澳大利亚', a:'埃及',     nR16:'R_R16_4' },
  R_R32_7: { d:'7月4日 06:00',  h:'阿根廷',   a:'佛得角',   nR16:'R_R16_3' },
  R_R32_8: { d:'7月4日 09:30',  h:'哥伦比亚', a:'加纳',     nR16:'R_R16_4' },

  // ===== LEFT HALF - Round of 16 (4 matches) =====
  L_R16_1: { d:'7月5日 03:00', fH:'L_R32_1', fA:'L_R32_3', nQF:'L_QF_1' },
  L_R16_2: { d:'7月5日 07:00', fH:'L_R32_2', fA:'L_R32_4', nQF:'L_QF_2' },
  L_R16_3: { d:'7月6日 03:00', fH:'L_R32_5', fA:'L_R32_7', nQF:'L_QF_1' },
  L_R16_4: { d:'7月6日 07:00', fH:'L_R32_6', fA:'L_R32_8', nQF:'L_QF_2' },

  // ===== RIGHT HALF - Round of 16 (4 matches) =====
  R_R16_1: { d:'7月6日 23:00', fH:'R_R32_1', fA:'R_R32_3', nQF:'R_QF_1' },
  R_R16_2: { d:'7月7日 03:00', fH:'R_R32_2', fA:'R_R32_4', nQF:'R_QF_2' },
  R_R16_3: { d:'7月7日 23:00', fH:'R_R32_5', fA:'R_R32_7', nQF:'R_QF_1' },
  R_R16_4: { d:'7月8日 03:00', fH:'R_R32_6', fA:'R_R32_8', nQF:'R_QF_2' },

  // ===== LEFT HALF - Quarter Finals (2 matches) =====
  L_QF_1: { d:'7月10日 03:00', fH:'L_R16_1',fA:'L_R16_3', nSF:'L_SF' },
  L_QF_2: { d:'7月10日 07:00', fH:'L_R16_2',fA:'L_R16_4', nSF:'L_SF' },

  // ===== RIGHT HALF - Quarter Finals (2 matches) =====
  R_QF_1: { d:'7月11日 03:00', fH:'R_R16_1',fA:'R_R16_3', nSF:'R_SF' },
  R_QF_2: { d:'7月11日 07:00', fH:'R_R16_2',fA:'R_R16_4', nSF:'R_SF' },

  // ===== Semi Finals (2 matches) =====
  L_SF:   { d:'7月15日 03:00', fH:'L_QF_1', fA:'L_QF_2' },
  R_SF:   { d:'7月16日 03:00', fH:'R_QF_1', fA:'R_QF_2' },

  // ===== Final & Third Place =====
  FINAL:  { d:'7月20日 03:00', sf1:'L_SF', sf2:'R_SF' },
  THIRD:  { d:'7月19日 05:00', sf1:'L_SF', sf2:'R_SF' }
};

// Reverse dependency map: for each match, which matches depend on it
function _buildDepMap() {
  var map = {};
  Object.keys(BRACKET).forEach(function(k) {
    var m = BRACKET[k];
    if (m.nR16) { if (!map[m.nR16]) map[m.nR16] = []; map[m.nR16].push(k); }
    if (m.nQF)  { if (!map[m.nQF])  map[m.nQF]  = []; map[m.nQF].push(k); }
    if (m.nSF)  { if (!map[m.nSF])  map[m.nSF]  = []; map[m.nSF].push(k); }
    // Final/Third depend on both SFs
    if (m.sf1) {
      if (!map[m.sf1]) map[m.sf1] = [];
      map[m.sf1].push(k);
      if (!map[m.sf2]) map[m.sf2] = [];
      map[m.sf2].push(k);
    }
  });
  return map;
}
var KO_DEPS = _buildDepMap();

// ===== Team Resolution =====
function koResolveTeam(mid, side) {
  var m = BRACKET[mid];
  if (!m) return 'TBD';

  // Direct team names (R32)
  if (m.h && m.a) return side === 'h' ? m.h : m.a;

  // From source match
  var fk = side === 'h' ? 'fH' : 'fA';
  if (m[fk]) {
    var srcId = m[fk];
    var w = koGetWinner(srcId);
    var srcM = BRACKET[srcId];
    if (w && srcM) return w === 'h' ? (srcM.h || 'TBD') : (srcM.a || 'TBD');
    return srcId + '胜者';
  }

  // From SF (for Final & Third)
  if (m.sf1 !== undefined) {
    var sfId = side === 'h' ? m.sf1 : m.sf2;
    var sw = koGetWinner(sfId);
    var sfM = BRACKET[sfId];
    if (sw && sfM) return sw === 'h' ? (sfM.h || 'TBD') : (sfM.a || 'TBD');
    return sfId + '胜者';
  }

  return 'TBD';
}

function koGetWinner(mid) {
  // Simulation takes priority
  if (_koSimState[mid]) return _koSimState[mid];

  // Real-time data from API
  if (_koRealData) {
    for (var i = 0; i < _koRealData.length; i++) {
      var r = _koRealData[i];
      // Map our internal IDs to API IDs if needed; try direct match first
      if (_matchIdMapsTo(r.id, mid)) {
        if (r.home_score != null && r.away_score != null) {
          if (r.home_score > r.away_score) return 'h';
          if (r.away_score > r.home_score) return 'a';
        }
        break;
      }
    }
  }
  return null;
}

function _matchIdMapsTo(apiId, internalId) {
  // Try exact match or numeric comparison
  if (String(apiId) === String(internalId)) return true;
  // Map internal IDs to numeric API IDs
  var idMap = {
    'L_R32_1':74,'L_R32_2':83,'L_R32_3':84,'L_R32_4':75,
    'L_R32_5':76,'L_R32_6':77,'L_R32_7':78,'L_R32_8':81,
    'R_R32_1':88,'R_R32_2':85,'R_R32_3':87,'R_R32_4':86,
    'R_R32_5':89,'R_R32_6':90,'R_R32_7':73,'R_R32_8':92,
    'L_R16_1':93,'L_R16_2':94,'L_R16_3':95,'L_R16_4':96,
    'R_R16_1':99,'R_R16_2':97,'R_R16_3':100,'R_R16_4':98,
    'L_QF_1':101,'L_QF_2':102,'R_QF_1':103,'R_QF_2':104,
    'L_SF':105,'R_SF':106,'FINAL':104,'THIRD':103
  };
  var numId = idMap[internalId];
  return numId !== undefined && Number(apiId) === numId;
}

function koGetScores(mid) {
  if (!_koRealData) return { h:null, a:null };
  for (var i = 0; i < _koRealData.length; i++) {
    var r = _koRealData[i];
    if (_matchIdMapsTo(r.id, mid)) {
      if (r.home_score != null) return { h: r.home_score, a: r.away_score };
    }
  }
  return { h:null, a:null };
}

function koGetFlag(teamName) {
  return (window._teamFlags || {})[teamName] || '\uD83C\uDFD7';
}

// ===== Click / Simulation =====
function koClick(mid, side) {
  if (_koMode !== 'simulate') return;
  var m = BRACKET[mid]; if (!m) return;

  // Toggle
  if (_koSimState[mid] === side) delete _koSimState[mid];
  else _koSimState[mid] = side;

  // Cascade clear downstream
  _koCascadeClear(mid);
  koRender();
}

function _koCascadeClear(mid) {
  var queue = [mid];
  while (queue.length) {
    var id = queue.shift();
    var deps = KO_DEPS[id];
    if (!deps) continue;
    deps.forEach(function(did) {
      if (_koSimState[did] !== undefined) {
        delete _koSimState[did];
        queue.push(did);
      }
    });
  }
}

// ===== Render =====
function load_knockout() {
  if (_koLoaded) { koRender(); return; }
  _koLoaded = true;
  var c = document.getElementById('knockout-bracket');
  c.innerHTML = '<div style="text-align:center;padding:40px;color:#ffd700;"><div class="spinner" style="margin:auto;"></div><p>加载淘汰赛数据...</p></div>';

  fetch('/api/knockout')
    .then(function(r) { return r.json(); })
    .then(function(data) {
      if (data.success && data.data && data.data.bracket) {
        _koRealData = data.data.bracket;
      }
      koRender();
    })
    .catch(function() { koRender(); });
}

function koSwitchMode(m) { _koMode = m; if (m === 'realtime') _koSimState = {}; koRender(); }
function koReset() { _koSimState = {}; koRender(); }

function koRender() {
  var c = document.getElementById('knockout-bracket');
  var html = '';

  // Title area
  html += '<div class="ko-title-area">';
  html += '<div class="ko-main-title">2026 美加墨世界杯 淘汰赛晋级图</div>';
  html += '<div class="ko-sub-title">点击球队即可标记晋级 \u00B7 晋级自动填充到下一轮 \u00B7 胜者进决赛 \u00B7 半决赛负者进季军赛 \u00B7 推测时间均为北京时间</div>';
  html += '</div>';

  // Mode toggle
  html += '<div class="bracket-mode-toggle">';
  html += '<button class="bracket-mode-btn'+(_koMode==='realtime'?' active':'')+'" onclick="koSwitchMode(\'realtime\')">实时晋级</button>';
  html += '<button class="bracket-mode-btn'+(_koMode==='simulate'?' active':'')+'" onclick="koSwitchMode(\'simulate\')">手动推演</button>';
  html += '</div>';

  // 9-column tree
  html += '<div class="bracket-tree">';

  // Column 1-4: Left half (R32, R16, QF, SF)
  html += koBuildCol('1/16决赛', ['L_R32_1','L_R32_2','L_R32_3','L_R32_4','L_R32_5','L_R32_6','L_R32_7','L_R32_8']);
  html += koBuildCol('1/8决赛',  ['L_R16_1','L_R16_2','L_R16_3','L_R16_4']);
  html += koBuildCol('1/4决赛',  ['L_QF_1','L_QF_2']);
  html += koBuildCol('半决赛',   ['L_SF']);

  // Column 5: Center (Final + Trophy + Third placeholder)
  html += koBuildCenter();

  // Column 6-9: Right half (SF, QF, R16, R32)
  html += koBuildCol('半决赛',   ['R_SF']);
  html += koBuildCol('1/4决赛',  ['R_QF_1','R_QF_2']);
  html += koBuildCol('1/8决赛',  ['R_R16_1','R_R16_2','R_R16_3','R_R16_4']);
  html += koBuildCol('1/16决赛', ['R_R32_1','R_R32_2','R_R32_3','R_R32_4','R_R32_5','R_R32_6','R_R32_7','R_R32_8']);

  html += '</div>'; // end bracket-tree

  // Third place section at bottom center
  html += koBuildThirdPlace();

  // Reset button
  html += '<button class="bracket-reset-btn" onclick="koReset()">重置全部对阵</button>';

  c.innerHTML = html;

  // Attach click handlers in simulate mode
  if (_koMode === 'simulate') {
    c.querySelectorAll('[data-mid]').forEach(function(el) {
      el.style.cursor = 'pointer';
      el.addEventListener('click', function(e) {
        e.stopPropagation();
        koClick(this.getAttribute('data-mid'), this.getAttribute('data-side'));
      });
    });
  }
}

function koBuildCol(label, matchIds) {
  var h = '<div class="bkt-col"><div class="bkt-label">' + label + '</div>';
  matchIds.forEach(function(mid) {
    h += koCard(mid);
  });
  h += '</div>';
  return h;
}

function koCard(mid) {
  var m = BRACKET[mid]; if (!m) return '<div class="bkt-tbd">TBD</div>';

  var hn = koResolveTeam(mid, 'h'); var an = koResolveTeam(mid, 'a');
  var sc = koGetScores(mid); var win = koGetWinner(mid);

  var hc = 'bkt-team'; var ac = 'bkt-team';
  if (win === 'h') { hc += ' bkt-win'; ac += ' bkt-lose'; }
  else if (win === 'a') { ac += ' bkt-win'; hc += ' bkt-lose'; }

  // Sim overlay
  var simW = _koSimState[mid];
  if (simW === 'h') hc += ' bkt-sim-win';
  if (simW === 'a') ac += ' bkt-sim-win';

  var hs = sc.h != null ? '<span class="bkt-sc">' + sc.h + '</span>' : '';
  var as_ = sc.a != null ? '<span class="bkt-sc">' + sc.a + '</span>' : '';

  var hd = _koMode === 'simulate' ? ' data-mid="' + mid + '" data-side="h"' : '';
  var ad = _koMode === 'simulate' ? ' data-mid="' + mid + '" data-side="a"' : '';

  return '<div class="bkt-card">' +
    '<div class="bkt-hdr"><span class="bkt-date">' + m.d + '</span></div>' +
    '<div class="' + hc + '"' + hd + '>' +
      '<span class="bkt-flg">' + koGetFlag(hn) + '</span>' +
      '<span class="bkt-nm" title="' + hn + '">' + hn + '</span>' + hs +
    '</div>' +
    '<div class="' + ac + '"' + ad + '>' +
      '<span class="bkt-flg">' + koGetFlag(an) + '</span>' +
      '<span class="bkt-nm" title="' + an + '">' + an + '</span>' + as_ +
    '</div>' +
  '</div>';
}

function koBuildCenter() {
  var fm = BRACKET.FINAL; if (!fm) return '<div class="bkt-center"><div class="bkt-tbd">Error</div></div>';

  var fhn = koResolveTeam('FINAL', 'h'); var fan = koResolveTeam('FINAL', 'a');
  var fsc = koGetScores('FINAL'); var fw = koGetWinner('FINAL');

  var fhc = 'bkt-team'; var fac = 'bkt-team';
  if (fw === 'h') { fhc += ' bkt-win'; fac += ' bkt-lose'; }
  else if (fw === 'a') { fac += ' bkt-win'; fhc += ' bkt-lose'; }

  var fhs = fsc.h != null ? '<span class="bkt-sc">' + fsc.h + '</span>' : '';
  var fas = fsc.a != null ? '<span class="bkt-sc">' + fsc.a + '</span>' : '';

  return '<div class="bkt-center">' +
    '<div class="bkt-trophy-box">' +
      '<div class="bkt-trophy-icon">\uD83C\uDFC6</div>' +
      '<div class="bkt-champ-text">世界冠军</div>' +
    '</div>' +
    '<div class="bkt-final-lbl">决赛</div>' +
    '<div class="bkt-card">' +
      '<div class="bkt-hdr"><span class="bkt-date">' + fm.d + '</span></div>' +
      '<div class="' + fhc + '"><span class="bkt-flg">' + koGetFlag(fhn) + '</span><span class="bkt-nm">' + fhn + '</span>' + fhs + '</div>' +
      '<div class="' + fac + '"><span class="bkt-flg">' + koGetFlag(fan) + '</span><span class="bkt-nm">' + fan + '</span>' + fas + '</div>' +
    '</div>' +
  '</div>';
}

function koBuildThirdPlace() {
  var tm = BRACKET.THIRD; if (!tm) return '';
  var thn = koResolveTeam('THIRD', 'h'); var tan = koResolveTeam('THIRD', 'a');
  var tsc = koGetScores('THIRD'); var tw = koGetWinner('THIRD');

  var thc = 'bkt-team'; var tac = 'bkt-team';
  if (tw === 'h') { thc += ' bkt-win'; tac += ' bkt-lose'; }
  else if (tw === 'a') { tac += ' bkt-win'; thc += ' bkt-lose'; }

  var ths = tsc.h != null ? '<span class="bkt-sc">' + tsc.h + '</span>' : '';
  var tas = tsc.a != null ? '<span class="bkt-sc">' + tsc.a + '</span>' : '';

  return '<div class="bkt-third-sec">' +
    '<div class="bkt-third-lbl">季军赛</div>' +
    '<div class="bkt-card" style="margin:0 auto;">' +
      '<div class="bkt-hdr"><span class="bkt-date">' + tm.d + '</span></div>' +
      '<div class="' + thc + '"><span class="bkt-flg">' + koGetFlag(thn) + '</span><span class="bkt-nm">' + thn + '</span>' + ths + '</div>' +
      '<div class="' + tac + '"><span class="bkt-flg">' + koGetFlag(tan) + '</span><span class="bkt-nm">' + tan + '</span>' + tas + '</div>' +
    '</div>' +
  '</div>';
}

// Init on tab click
document.addEventListener('click', function(e) {
  var t = e.target.closest ? e.target.closest('[data-tab="knockout"]') : null;
  if (t) setTimeout(load_knockout, 60);
});
