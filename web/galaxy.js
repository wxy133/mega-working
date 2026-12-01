(() => {
  const hostedDemo = location.protocol !== 'http:' || location.hostname !== '127.0.0.1' || location.pathname !== '/';
  const requested = new URLSearchParams(location.search).get('lang');
  const english = requested === 'en' || (requested !== 'zh' && !/^zh(?:-|$)/i.test(navigator.language));
  const copy = (zh, en) => english ? en : zh;
  const agents = {
    codex: { name: 'Codex', demoQuota: copy('演示账号余量 · 68%', 'Demo quota · 68% left'), localQuota: copy('账号额度尚未接入', 'Quota unavailable') },
    opencode: { name: 'OpenCode', demoQuota: copy('额度取决于模型供应商', 'Quota depends on the provider'), localQuota: copy('账号额度取决于供应商', 'Quota depends on the provider') },
    trae: { name: 'Trae', demoQuota: copy('账号余额在 Trae 查看', 'Check quota in Trae'), localQuota: copy('账号余额在 Trae 查看', 'Check quota in Trae') },
  };
  const englishNames = { 'claude-web': 'Claude web', 'grok-web': 'Grok web', 'gemini-web': 'Gemini web',
    'chatgpt-web': 'ChatGPT web', other: 'Other tool' };
  const englishSkills = { 'run-tests': 'Run project tests', 'review-changes': 'Review changes',
    'summarize-changes': 'Summarize changes', 'check-lint': 'Run lint checks', 'build-project': 'Build project' };
  const baseIds = ['codex', 'opencode', 'trae'];
  const demo = {
    codex: [
      { id: 'test-handoff', goal: copy('修复交接包的校验测试', 'Fix handoff validation tests'),
        next: copy('先运行交接包的测试套件，再定位失败用例。', 'Run the handoff test suite, then inspect the failing cases.'), time: '14:32', branch: 'fix/checkpoint', hits: ['test-01', 'test-02', 'test-03'] },
      { id: 'import-draft', goal: copy('整理导入草稿的边界', 'Check draft import edge cases'),
        next: copy('为缺少下一步的输入补一个用例。', 'Add a test for input with no next step.'), time: '11:08', branch: 'main', hits: [] },
      { id: 'read-repo', goal: copy('核对工作区基线', 'Check the working tree'),
        next: copy('确认当前分支与未提交的变更。', 'Verify the current branch and uncommitted changes.'), time: copy('昨天', 'Yesterday'), branch: 'main', hits: [] },
    ],
    opencode: [
      { id: 'regression', goal: copy('验证新会话启动流程', 'Verify new session launch'),
        next: copy('检查以目标工作目录启动时的配置。', 'Check the startup settings in the target folder.'), time: '13:46', branch: 'test/launch', hits: ['test-01', 'test-02'] },
      { id: 'limit', goal: copy('核对载荷预算边界', 'Check the handoff size limit'),
        next: copy('对比 5,999 B 与 6,000 B 的检查点。', 'Compare 5,999 B and 6,000 B checkpoints.'), time: copy('昨天', 'Yesterday'), branch: 'main', hits: [] },
    ],
    trae: [
      { id: 'ui-labels', goal: copy('检查设置页的交互文案', 'Review settings copy'),
        next: copy('逐项比对错误、空白和已完成状态。', 'Review the wording for error, empty, and completed states.'), time: '10:25', branch: 'ui/copy', hits: [] },
    ],
  };
  const sampleSkill = copy(
    `---\nname: verify-checkpoint-tests\ndescription: 验证交接包变更时运行已有测试并报告结果。\n---\n\n1. 从当前工作目录找到交接包测试。\n2. 运行相关用例，记录成功、失败或阻塞。\n3. 只报告真实结果，不把未运行的检查标为通过。`,
    `---\nname: verify-checkpoint-tests\ndescription: Run the existing tests when changing the handoff packet.\n---\n\n1. Find the handoff tests in the current working directory.\n2. Run the relevant cases and record passes, failures, and blockers.\n3. Do not mark checks you did not run as passed.`);
  const mode = hostedDemo || preference('galaxy-mode') === 'demo' ? 'demo' : 'local';
  const graph = { mode, found: null, scanning: false, sessions: new Map(),
    fault: false, drawer: mode === 'demo' ? 'codex' : null, selected: null, drag: null, review: null, ignoreClick: false };
  const svgNS = 'http://www.w3.org/2000/svg';
  const reduced = matchMedia('(prefers-reduced-motion: reduce)');
  const encoder = new TextEncoder();
  const notePause = 400;
  const recentDate = new Intl.DateTimeFormat(copy('zh-CN', 'en'), { month: 'numeric', day: 'numeric', hour: '2-digit', minute: '2-digit' });
  const sessionDrawer = $('galaxy-drawer');
  const plot = $('map-plot');
  const flight = $('map-flight');
  const ghost = $('map-ghost');
  let launchers = {};
  let launcherStates = {};
  let catalog = {};
  let byteLimit = 6000;
  let ghostTimer;
  let pulseTimer;
  let delivery;

  function configureInterface() {
    const language = $('demo-language');
    const switchURL = new URL(location.href);
    switchURL.searchParams.set('lang', copy('en', 'zh'));
    language.href = switchURL.href;
    language.lang = language.hreflang = copy('en', 'zh-CN');
    language.textContent = copy('English', '中文');
    language.setAttribute('aria-label', copy('Switch to English', '切换为中文'));
    $('demo-actions').hidden = false;
    $('demo-install').hidden = !hostedDemo;
    $('galaxy-tools').hidden = hostedDemo;
    if (!english) return;
    document.documentElement.lang = 'en';
    document.querySelector('meta[name="description"]').content = 'Drag a session between coding agents in megaworking.';
    document.querySelector('.brand').setAttribute('aria-label', 'megaworking agent map');
    $('demo-install').href = 'https://github.com/wxy133/mega-working/blob/main/README.en.md#try-it';
    $('demo-pilot').href = 'https://github.com/wxy133/mega-working/blob/main/docs/team-pilot.md#en';
    $('galaxy-map').setAttribute('aria-label', 'Coding agent map');
    $('galaxy-mode').setAttribute('aria-label', 'Session source');
    for (const [id, text] of Object.entries({
      'demo-install-label': 'Run locally', 'demo-download-label': 'Download for Windows', 'demo-pilot': 'Team pilot',
      'galaxy-heading': 'Agent Map', 'map-label': 'Handoff orbit',
      'galaxy-local': 'Local', 'galaxy-demo': 'Demo', 'galaxy-catalog-label': 'Tools', 'catalog-title': 'Tool catalog',
      'drawer-privacy': 'Task state only', 'review-title': 'Review handoff', 'review-target-label': 'Target agent',
      'review-packet-label': 'Handoff packet', 'review-packet-summary': 'View packet text', 'review-skill-label': 'Skill draft',
      'review-context-label': 'Add handoff notes',
      'review-decisions-label': 'Agreed decisions', 'review-verification-label': 'Evidence to check (unverified)',
      'review-update-label': 'Retry packet', 'review-docs-label': 'Install guide', 'review-web-label': 'Open website',
      'review-copy': 'Copy packet',
    })) set(id, text);
    $('review-decisions').placeholder = 'Example: Keep the existing API; no migration';
    $('review-verification').placeholder = 'Example: Changes in relay.py; verify with pytest -q';
    for (const [id, label] of [['drawer-close', 'Close sessions'], ['review-close', 'Cancel handoff'],
      ['catalog-close', 'Close tool catalog'], ...['galaxy-refresh', 'review-refresh', 'catalog-refresh'].map(id => [id, 'Rescan tools'])]) {
      $(id).title = label;
      $(id).setAttribute('aria-label', label);
    }
  }

  function visibleIds() {
    return graph.mode === 'demo' ? baseIds : [...baseIds,
      ...Object.keys(catalog).filter(id => !baseIds.includes(id) && graph.found?.[id])];
  }

  function nameOf(id) { return (english && englishNames[id]) || catalog[id]?.name || agents[id]?.name; }
  function skillName(item) { return (english && englishSkills[item.key]) || item.title; }
  function canRead(id) { return catalog[id]?.source ?? baseIds.includes(id); }

  function checkpointGuide() {
    const link = node('a', copy('Trae 检查点导入', 'Import a Trae checkpoint'), 'drawer-guide');
    link.href = 'https://github.com/wxy133/mega-working/blob/main/docs/workflows.md#trae-capture';
    link.target = '_blank';
    link.rel = 'noopener noreferrer';
    link.append(glyph('arrow-right'));
    return link;
  }

  function glyph(id) {
    const icon = document.createElementNS(svgNS, 'svg');
    const use = document.createElementNS(svgNS, 'use');
    icon.setAttribute('aria-hidden', 'true');
    use.setAttribute('href', `./icons.svg#${id}`);
    icon.append(use);
    return icon;
  }

  function mark(id) {
    const tile = node('span', null, 'agent-mark');
    tile.dataset.brand = id;
    if (id === 'opencode') tile.append(glyph('opencode-mark'));
    else if (baseIds.includes(id)) {
      const image = new Image();
      image.alt = '';
      image.draggable = false;
      image.src = `./agent-${id}.png`;
      tile.append(image);
    } else {
      tile.dataset.generic = '';
      tile.append(glyph(catalog[id]?.kind === 'cli' ? 'square-terminal' : 'file-text'));
    }
    return tile;
  }

  function rows(source) {
    if (graph.mode === 'demo') return demo[source] || [];
    return (graph.sessions.get(source)?.items || []).map(item => ({ ...item, goal: item.title,
      time: Number.isFinite(item.updated) ? recentDate.format(item.updated) : '' }));
  }

  function status(text) {
    if ($('map-hint').textContent === text) return;
    set('map-hint', text);
    $('map-hint').title = text;
  }

  function drawNodes() {
    const ids = visibleIds();
    const children = ids.map(id => {
      const actor = agents[id];
      const dot = node('div', null, 'map-node');
      dot.dataset.agent = id;
      dot.dataset.found = String(graph.mode === 'demo' || !graph.found || graph.found[id]);
      const trigger = node('button', null, 'map-agent');
      trigger.id = `map-agent-${id}`;
      trigger.type = 'button';
      trigger.setAttribute('aria-controls', 'galaxy-drawer');
      trigger.setAttribute('aria-expanded', String(graph.drawer === id));
      trigger.setAttribute('aria-describedby', `orbit-quota-${id}`);
      const orbit = node('span', null, 'map-mark');
      orbit.append(mark(id), node('span', null, 'map-echo'));
      const label = graph.mode === 'demo' ? copy('可接续', 'Ready') :
        graph.scanning ? copy('检测中', 'Scanning') : graph.found ? graph.found[id] ? copy('已检测到', 'Detected') :
          copy('未检测到', 'Not found') : copy('未检测', 'Not checked');
      trigger.append(orbit, node('span', nameOf(id), 'agent-name'), node('span', label, 'agent-state'));
      trigger.addEventListener('click', () => selectDrawer(graph.drawer === id ? null : id));
      const quota = node('span', graph.mode === 'demo' ? actor.demoQuota : actor?.localQuota ||
        copy('账号额度在工具内查看', 'Check quota in the agent'), 'agent-quota');
      quota.id = `orbit-quota-${id}`;
      quota.role = 'tooltip';
      dot.append(trigger, quota);
      return dot;
    });
    const stations = $('map-nodes');
    stations.toggleAttribute('data-dense', ids.length > baseIds.length);
    stations.replaceChildren(...children);
  }

  function selectDrawer(id) {
    const animate = id && id !== graph.drawer && !reduced.matches;
    graph.drawer = id;
    for (const button of $('map-nodes').querySelectorAll('.map-agent')) {
      button.setAttribute('aria-expanded', String(button.id === `map-agent-${id}`));
    }
    renderDrawer();
    if (animate) $('galaxy-drawer').dataset.entering = '';
    if (graph.mode === 'local' && canRead(id)) loadSessions(id);
  }

  async function loadSessions(source, refresh = false) {
    const previous = graph.sessions.get(source);
    if (previous?.loading || (!refresh && previous && !previous.error && Date.now() - previous.at < 5000)) return;
    const state = { items: previous?.items || [], backend: previous?.backend, loading: true, error: '', at: 0 };
    graph.sessions.set(source, state);
    const update = () => { if (graph.mode === 'local' && graph.drawer === source && !graph.drag) renderDrawer(); };
    update();
    try {
      const result = await api('sessions', { agent: source });
      state.items = result.sessions;
      state.backend = result.backend;
      state.supported = result.supported;
      state.at = Date.now();
    } catch (error) {
      state.items = [];
      state.error = error.message;
    } finally {
      state.loading = false;
      update();
    }
  }

  function renderDrawer() {
    const source = graph.drawer;
    sessionDrawer.hidden = !source;
    if (!source) return;
    sessionDrawer.dataset.agent = source;
    const items = rows(source);
    const isDemo = graph.mode === 'demo';
    const captured = !isDemo && source === 'trae';
    const adapter = graph.sessions.get(source);
    $('drawer-icon').replaceChildren(mark(source));
    set('drawer-title', nameOf(source));
    const localSessions = adapter?.backend === 'opencode-v2' ? copy('OpenCode V2 · 本机会话', 'OpenCode V2 · Local sessions') :
      copy('本机会话', 'Local sessions');
    set('drawer-subtitle', isDemo ? copy('演示会话', 'Sample sessions') : captured ?
      copy('手动导入的检查点', 'Imported checkpoints') : localSessions);
    set('drawer-label', captured ? copy('检查点', 'Checkpoints') : copy('会话', 'Sessions'));
    set('drawer-count', String(items.length).padStart(2, '0'));
    if (!items.length) {
      const empty = node('div', null, 'drawer-empty');
      empty.append(node('p', isDemo ? copy('暂无演示会话', 'No sample sessions') : !canRead(source) ?
        (launchers[source] ? copy('仅接收交接，未读取本机会话', 'Receives handoffs only') :
          copy('会话暂未接入 · 可复制交接包', 'Copy-only target · No local session access')) :
        !adapter || adapter.loading ? copy('正在查找记录…', 'Looking for sessions…') : adapter.error ||
          (captured ? copy('暂无 Trae 检查点', 'No Trae checkpoints') : copy('暂无可交接的会话', 'No sessions available'))));
      if (captured && !adapter?.loading) empty.append(checkpointGuide());
      $('drawer-rows').replaceChildren(empty);
      return;
    }
    $('drawer-rows').replaceChildren(...items.map((item, index) => {
      const row = node('div', null, 'drawer-row');
      row.dataset.row = item.id;
      row.dataset.selected = String(item.id === graph.selected || (!items.some(other => other.id === graph.selected) && index === 0));
      row.style.setProperty('--row-delay', `${Math.min(index, 5) * 24}ms`);
      const handle = node('button', null, 'drawer-item');
      handle.type = 'button';
      handle.title = isDemo ? item.goal : `${item.goal}\n${item.directory}`;
      const text = node('span');
      const meta = isDemo ? [item.time, item.branch] : [item.project, item.time];
      text.append(node('strong', item.goal), node('small', meta.filter(Boolean).join(' · ')));
      handle.append(glyph('grip-vertical'), text);
      const action = node('button', null, 'galaxy-icon-button');
      action.type = 'button';
      action.title = copy('选择交接目标', 'Choose target agent');
      action.setAttribute('aria-label', copy(`交接：${item.goal}`, `Hand off: ${item.goal}`));
      action.append(glyph('arrow-right'));
      handle.addEventListener('pointerdown', event => beginDrag(event, source, item, row));
      handle.addEventListener('lostpointercapture', event => {
        if (graph.drag?.pointer === event.pointerId) endDrag(null);
      });
      handle.addEventListener('click', event => { if (!graph.ignoreClick || !event.detail) openReview(source, item, null, row); });
      action.addEventListener('click', () => openReview(source, item, null, row));
      row.append(handle, action);
      return row;
    }));
  }

  function render() {
    stopFlight();
    const isDemo = graph.mode === 'demo';
    const count = isDemo ? baseIds.length : visibleIds().filter(id => graph.found?.[id]).length;
    $('galaxy-demo').setAttribute('aria-pressed', String(isDemo));
    $('galaxy-local').setAttribute('aria-pressed', String(!isDemo));
    $('galaxy-refresh').hidden = isDemo;
    $('galaxy-refresh').disabled = graph.scanning;
    $('map-mode').dataset.mode = graph.mode;
    $('map-mode').replaceChildren(node('i'), document.createTextNode(hostedDemo ? copy('在线演示', 'Live demo') :
      isDemo ? copy('演示数据', 'Sample data') : copy('本机探测', 'Local discovery')));
    set('map-count', isDemo ? copy(`${count} 个演示节点`, `${count} demo agents`) : graph.scanning ? copy('正在检测工具', 'Scanning tools') :
      graph.fault ? copy('检测失败', 'Scan failed') : copy(`${count} 个已检测工具`, `${count} tools detected`));
    drawNodes();
    renderDrawer();
  }

  async function discover() {
    if (hostedDemo || graph.scanning) return;
    if (graph.drag) endDrag(null);
    graph.scanning = true;
    graph.fault = false;
    render();
    if ($('agent-catalog').open) renderCatalog();
    reviewControls();
    try {
      const boot = await api('boot');
      launchers = boot.launchers;
      launcherStates = boot.launcherStates;
      catalog = boot.catalog;
      graph.found = boot.agents;
      byteLimit = boot.limit;
    } catch {
      launchers = {};
      launcherStates = {};
      graph.found = null;
      graph.fault = true;
    } finally {
      graph.scanning = false;
      if (graph.drag) endDrag(null);
      if (graph.drawer && !visibleIds().includes(graph.drawer)) graph.drawer = null;
      if (graph.mode === 'local') render();
      if (graph.review && !graph.review.isDemo && !graph.review.busy) {
        fillTargets(graph.review, $('review-target').value);
        reviewControls();
      }
      if ($('agent-catalog').open) renderCatalog();
    }
  }

  function chooseMode(mode) {
    if (hostedDemo || graph.mode === mode) return;
    if (graph.drag) endDrag(null);
    graph.mode = mode;
    graph.drawer = mode === 'demo' ? 'codex' : null;
    preference('galaxy-mode', mode);
    status('');
    render();
    if (mode === 'local' && !graph.found) discover();
  }

  function beginDrag(event, source, item, row) {
    if (!event.isPrimary || event.button !== 0 || graph.drag) return;
    graph.ignoreClick = false;
    graph.drag = { pointer: event.pointerId, x: event.clientX, y: event.clientY, handle: event.currentTarget,
      source, item, row, active: false, frame: 0 };
    graph.drag.handle.setPointerCapture(event.pointerId);
  }

  function station(id) {
    const button = $(`map-agent-${id}`);
    if (!button) return;
    const bounds = button.querySelector('.map-mark').getBoundingClientRect();
    return { id, dot: button.parentElement, bounds, x: bounds.x + bounds.width / 2, y: bounds.y + bounds.height / 2 };
  }

  function targetAt(x, y, locked) {
    let nearest;
    let best = Infinity;
    for (const id of visibleIds()) {
      const spot = station(id);
      if (!spot) continue;
      const distance = Math.hypot(x - spot.x, y - spot.y) - spot.bounds.width / 2;
      if (id === locked && distance <= 24) return spot;
      if (distance <= 14 && distance < best) {
        nearest = spot;
        best = distance;
      }
    }
    return nearest;
  }

  function rowOrigin(row) {
    if (!row?.isConnected) return;
    const box = row.getBoundingClientRect();
    if (box.width) return { x: box.left, y: box.top + box.height / 2 };
  }

  function drawLink(from, to) {
    const plane = flight.getBoundingClientRect();
    const sx = from.x - plane.left;
    const sy = from.y - plane.top;
    const ex = to.x - plane.left;
    const ey = to.y - plane.top;
    const bend = (ex - sx) * .4;
    const path = `M ${sx} ${sy} C ${sx + bend} ${sy}, ${ex - bend} ${ey}, ${ex} ${ey}`;
    $('map-route').setAttribute('d', path);
    $('map-link').setAttribute('d', path);
  }

  function setDragTarget(drag, target) {
    if (drag.target === target) return;
    if (drag.target) delete $(`map-agent-${drag.target}`).parentElement.dataset.hot;
    if (target) $(`map-agent-${target}`).parentElement.dataset.hot = 'true';
    drag.target = target;
    ghost.dataset.agent = flight.dataset.agent = target || drag.source;
    ghost.dataset.locked = String(Boolean(target));
    status(target ? copy(`松开预览 · ${nameOf(target)}`, `Release to preview · ${nameOf(target)}`) : copy('选择目标节点', 'Choose a target agent'));
  }

  function paintDrag(drag) {
    drag.frame = 0;
    const point = drag.point;
    const target = targetAt(point.x, point.y, drag.target);
    const origin = rowOrigin(drag.row);
    const x = target ? target.bounds.right + 16 : point.x + 14;
    const y = target ? target.y - drag.ghostHeight / 2 : point.y + 10;
    const left = Math.max(8, Math.min(x, innerWidth - drag.ghostWidth - 8));
    const top = Math.max(8, Math.min(y, innerHeight - drag.ghostHeight - 8));
    setDragTarget(drag, target?.id ?? null);
    ghost.style.transform = `translate3d(${left}px, ${top}px, 0)`;
    if (origin) {
      drawLink(origin, target || point);
      plot.dataset.link = 'live';
    }
  }

  function moveDrag(event) {
    const drag = graph.drag;
    if (!drag || event.pointerId !== drag.pointer) return;
    const x = event.clientX;
    const y = event.clientY;
    if (!drag.active) {
      if (Math.hypot(x - drag.x, y - drag.y) < 7) return;
      drag.active = true;
      stopFlight();
      $(`map-agent-${drag.source}`).parentElement.dataset.sending = 'true';
      drag.row.dataset.source = 'true';
      clearTimeout(ghostTimer);
      delete ghost.dataset.return;
      delete ghost.dataset.locked;
      ghost.dataset.agent = drag.source;
      ghost.replaceChildren(glyph('file-text'), node('span', drag.item.goal));
      ghost.style.transform = `translate3d(${x + 14}px, ${y + 10}px, 0)`;
      ghost.hidden = false;
      drag.ghostWidth = ghost.offsetWidth;
      drag.ghostHeight = ghost.offsetHeight;
    }
    event.preventDefault();
    drag.point = { x, y };
    if (!drag.frame) drag.frame = requestAnimationFrame(() => paintDrag(drag));
  }

  function endDrag(event) {
    const drag = graph.drag;
    if (!drag || (event && drag.pointer !== event.pointerId)) return;
    graph.drag = null;
    if (!drag.active) return;
    cancelAnimationFrame(drag.frame);
    graph.ignoreClick = true;
    const target = event ? targetAt(event.clientX, event.clientY, drag.target)?.id : null;
    if (drag.handle.hasPointerCapture(drag.pointer)) drag.handle.releasePointerCapture(drag.pointer);
    for (const dot of $('map-nodes').children) delete dot.dataset.hot;
    delete drag.row.dataset.source;
    delete $(`map-agent-${drag.source}`).parentElement.dataset.sending;
    plot.dataset.link = 'done';
    if (target) {
      ghost.hidden = true;
      status(copy(`待确认 · ${nameOf(target)}`, `Awaiting confirmation · ${nameOf(target)}`));
      openReview(drag.source, drag.item, target, drag.row);
    } else if (!reduced.matches) {
      const origin = rowOrigin(drag.row) || { x: drag.x, y: drag.y };
      ghost.dataset.return = 'true';
      ghost.style.transform = `translate3d(${origin.x + 8}px, ${origin.y - drag.ghostHeight / 2}px, 0)`;
      ghostTimer = setTimeout(() => { ghost.hidden = true; }, 260);
    } else {
      ghost.hidden = true;
    }
    if (!target) status(copy('未交接', 'Not handed off'));
  }

  function readHandoffNotes() {
    return { decisions: $('review-decisions').value.trim(), evidence: $('review-verification').value.trim() };
  }

  function notesAreCurrent(review, notes) {
    const current = readHandoffNotes();
    return !review.composing && notes.decisions === current.decisions && notes.evidence === current.evidence;
  }

  function pendingHandoffNotes(review) {
    return !notesAreCurrent(review, review.notes);
  }

  function queueReviewUpdate(review) {
    clearTimeout(review.noteTimer);
    reviewControls();
    if (review.busy || review.preparing || review.composing || (!pendingHandoffNotes(review) && review.packet)) return;
    review.noteTimer = setTimeout(() => {
      if (graph.review === review && $('galaxy-review').open && !review.busy && !review.preparing && !review.composing) loadReview(review);
    }, notePause);
  }

  async function openReview(source, item, chosen, row) {
    const isDemo = graph.mode === 'demo';
    const popup = $('galaxy-review');
    if (popup.open) return;
    graph.selected = item.id;
    for (const row of $('drawer-rows').children) row.dataset.selected = String(row.dataset.row === item.id);
    const next = copy(`下一步：${item.next}`, `Next: ${item.next}`);
    const packet = isDemo ? copy(`# 工作交接\n\n任务：${item.goal}\n分支：${item.branch}\n${next}\n`,
      `# Work handoff\n\nTask: ${item.goal}\nBranch: ${item.branch}\n${next}\n`) : '';
    const hits = isDemo ? new Set(item.hits).size : 0;
    $('review-skill-list').replaceChildren();
    $('review-context').open = false;
    $('review-decisions').value = '';
    $('review-verification').value = '';
    const review = graph.review = { isDemo, packet, demoPacket: packet, row, confirmed: false, notes: readHandoffNotes(),
      busy: false, preparing: !isDemo, error: '', skillStatus: '', ref: { agent: source, id: item.id },
      skills: isDemo ? { best: hits, threshold: 3, items: hits >= 3 ?
        [{ title: copy('运行检查点测试', 'Run checkpoint tests'), count: hits, text: sampleSkill, state: 'demo' }] : [] } : null };
    set('review-mode', isDemo ? copy('交接预览 / 演示', 'Demo handoff') : copy('交接预览 / 本机', 'Local handoff'));
    set('review-source', nameOf(source));
    set('review-goal', item.goal);
    set('review-next', isDemo ? next : '');
    message('review-directory', item.directory || '');
    message('review-earlier', '');
    message('review-report', '');
    $('review-packet-details').hidden = !packet;
    set('review-bytes', isDemo ? `${format(encoder.encode(packet).length)} / ${format(byteLimit)} B` : '');
    set('review-packet', packet);
    $('review-packet-details').open = false;
    renderSkills(review);
    fillTargets(review, chosen);
    reviewControls();
    popup.showModal();
    if (isDemo) return;
    await loadReview(review);
  }

  async function loadReview(review) {
    const popup = $('galaxy-review');
    const notes = readHandoffNotes();
    const active = () => graph.review === review && popup.open;
    const current = () => active() && notesAreCurrent(review, notes);
    clearTimeout(review.noteTimer);
    review.preparing = true;
    review.error = '';
    review.actionError = '';
    review.copiedTarget = '';
    reviewControls();
    try {
      if (review.isDemo) {
        const lines = [notes.decisions && copy(`已定决策：${notes.decisions}`, `Agreed decisions: ${notes.decisions}`),
          notes.evidence && copy(`核对线索（未复验）：${notes.evidence}`, `Evidence to check (unverified): ${notes.evidence}`)].filter(Boolean);
        review.packet = review.demoPacket + (lines.length ? `\n${lines.join('\n')}\n` : '');
      } else {
        const prepared = await api('session-preview', { ...review.ref, notes });
        if (!current()) return;
        review.packet = prepared.packet;
        review.stamp = prepared.stamp;
        review.skills = prepared.skills;
        set('review-goal', prepared.goal);
        message('review-directory', prepared.directory);
        const label = review.ref.agent === 'trae' ? copy('下一步：', 'Next: ') : copy('最近请求：', 'Latest request: ');
        set('review-next', prepared.request ? label + prepared.request : '');
        message('review-earlier', prepared.earlierRequest ? copy(`此前任务线索（未复验）：${prepared.earlierRequest}`,
          `Earlier request (unverified): ${prepared.earlierRequest}`) : prepared.followUp ?
          copy('本次交接包未带上此前的任务请求。', 'The packet does not include an earlier request.') : '');
        message('review-report', prepared.report ? copy(`来源 Agent 报告（未复验）：${prepared.report}`,
          `Source agent report (unverified): ${prepared.report}`) : '');
      }
      review.notes = notes;
      set('review-bytes', `${format(encoder.encode(review.packet).length)} / ${format(byteLimit)} B`);
      set('review-packet', review.packet);
      $('review-packet-details').hidden = false;
    } catch (error) {
      if (!current()) return;
      review.packet = '';
      review.stamp = '';
      review.skills = null;
      message('review-earlier', '');
      $('review-packet-details').hidden = true;
      set('review-bytes', '');
      set('review-packet', '');
      review.error = error.message;
    } finally {
      review.preparing = false;
      if (active()) {
        if (notesAreCurrent(review, notes)) {
          renderSkills(review);
          reviewControls();
        } else {
          queueReviewUpdate(review);
        }
      }
    }
  }

  function renderSkills(review) {
    const { skills, isDemo } = review;
    const items = skills?.items || [];
    const list = $('review-skill-list');
    const opened = new Set([...list.querySelectorAll('details[open]')].map(item => item.dataset.key));
    const evidence = skills ? `${skills.best} / ${skills.threshold}` : '';
    set('review-evidence', skills ? copy(`${evidence} 次`, `${evidence} matches`) : '');
    set('review-skill-state', !isDemo && review.ref.agent === 'trae' ?
      copy('手动检查点不包含重复任务证据。', 'Manual checkpoints contain no evidence of repeated tasks.') : review.skillStatus || (items.length ?
        isDemo ? copy('演示草稿，不会写入文件。', 'Sample draft only. No files will change.') :
          copy(`${items.length} 项重复任务，不计入交接包。`, `Repeated tasks found: ${items.length}. Skill drafts stay out of the packet.`) : review.preparing ?
          copy('正在检查近期重复任务…', 'Checking for repeated tasks…') : review.error ? '' :
            copy('没有任务达到生成草稿的次数。', 'No task repeated enough to draft a Skill.')));
    list.replaceChildren(...items.map(item => {
      const details = node('details', null, 'review-skill');
      details.dataset.key = item.key || '';
      details.open = opened.has(details.dataset.key);
      const label = item.state === 'existing' ? copy(' · 已有 Skill', ' · Already saved') :
        item.state === 'blocked' ? copy(' · 路径不可写', ' · Cannot write to path') : '';
      details.append(node('summary', `${skillName(item)} · ${copy(`${item.count} 次`, `${item.count} matches`)}${label}`));
      if (item.path) {
        const path = node('p', item.path, 'review-skill-path');
        path.title = skills.directory;
        details.append(path);
      }
      if (item.state === 'existing') return details;
      details.append(node('pre', item.text));
      if (item.state === 'draft') {
        const save = node('button', copy('保存到项目', 'Save to project'), 'button neutral');
        save.type = 'button';
        save.disabled = review.busy || review.preparing;
        save.addEventListener('click', () => saveSkill(review, item));
        details.append(save);
      }
      return details;
    }));
  }

  async function saveSkill(review, item) {
    if (review !== graph.review || review.busy || review.preparing || review.isDemo || pendingHandoffNotes(review)) return;
    review.busy = true;
    review.skillStatus = copy('正在保存 Skill…', 'Saving Skill…');
    set('review-skill-state', review.skillStatus);
    reviewControls();
    try {
      const result = await api('session-save-skill', { ...review.ref, notes: review.notes, stamp: review.stamp, key: item.key });
      const title = skillName(item);
      review.skillStatus = result.state === 'saved' ? copy(`已保存「${title}」。`, `Saved “${title}”.`) :
        copy(`已存在「${title}」，未覆盖。`, `“${title}” already exists and was not overwritten.`);
      await loadReview(review);
    } catch (error) {
      review.skillStatus = error.message || copy('无法保存 Skill。', 'Could not save the Skill.');
      set('review-skill-state', review.skillStatus);
    } finally {
      review.busy = false;
      reviewControls();
    }
  }

  function reviewCanLaunch(review, target) {
    return !review.isDemo && Boolean(launchers[target]);
  }

  function handoffMode(id) {
    return !launchers[id] ? copy('复制', 'Copy') : catalog[id]?.paste ?
      copy('启动后粘贴', 'Launch and paste') : copy('自动启动', 'Auto-launch');
  }

  function launcherIssue(id) {
    return {
      'not-found': copy('未找到 CLI', 'CLI not found'),
      'unsupported-launcher': copy('启动入口不兼容', 'Unsupported launcher'),
      'manual-platform': copy('此系统不支持自动启动', 'Auto-launch unavailable on this system'),
      'opencode-v2-required': copy('需要 OpenCode V2 CLI', 'OpenCode V2 CLI required'),
    }[launcherStates[id]];
  }

  function fillTargets(review, chosen) {
    const select = $('review-target');
    const source = review.ref.agent;
    const option = id => new Option(nameOf(id) + (id === source ? copy('（干净新会话）', ' (fresh session)') : '') +
      (review.isDemo ? '' : ` · ${handoffMode(id)}`), id);
    const local = review.isDemo ? baseIds : visibleIds();
    const group = (label, keys) => {
      const result = document.createElement('optgroup');
      result.label = label;
      result.append(...keys.map(option));
      return result;
    };
    const extra = Object.keys(catalog).filter(id => !local.includes(id));
    select.replaceChildren(...(review.isDemo || !extra.length ? local.map(option) : [group(copy('星图节点', 'On the map'), local),
      group(copy('其他目标', 'Other targets'), extra)]));
    select.value = chosen || local.find(id => id !== source && (review.isDemo || launchers[id])) ||
      local.find(id => id !== source) || source;
  }

  function renderCatalog() {
    const list = $('catalog-list');
    $('catalog-refresh').disabled = graph.scanning;
    if (graph.scanning || graph.fault || !Object.keys(catalog).length) {
      set('catalog-count', graph.fault ? copy('目录加载失败', 'Could not load the catalog') : copy('正在检测本机工具', 'Scanning local tools'));
      list.replaceChildren();
      return;
    }
    const found = Object.values(graph.found || {}).filter(Boolean).length;
    const total = Object.keys(catalog).length;
    set('catalog-count', copy(`${found} 个已检测 · ${total} 个目标`, `${found} detected · ${total} targets`));
    const rows = Object.entries(catalog).map(([id, tool]) => {
      const row = node('li', null, 'catalog-row');
      const text = node('div');
      const name = nameOf(id);
      const seen = launcherIssue(id) || (tool.kind === 'web' ? copy('网页', 'Web') : tool.kind === 'manual' ?
        copy('通用', 'Generic') : graph.found?.[id] ? copy('已检测', 'Detected') : copy('未检测到', 'Not found'));
      const support = [seen, id === 'trae' ? copy('手动导入检查点', 'Import a checkpoint') : tool.source ?
        copy('支持读取会话', 'Reads sessions') : '', handoffMode(id)].filter(Boolean).join(' · ');
      text.append(node('strong', name), node('small', support));
      if (tool.note) text.append(node('small', id === 'gemini' ? copy(tool.note, 'Free and Google One users: use Antigravity CLI') : tool.note));
      row.append(mark(id), text);
      if (tool.docs) {
        const link = node('a', null, 'galaxy-icon-button');
        link.href = tool.docs;
        link.target = '_blank';
        link.rel = 'noopener noreferrer';
        link.title = tool.kind === 'web' ? copy(`打开 ${name}`, `Open ${name}`) : copy(`查看 ${name} 官方文档`, `View ${name} docs`);
        link.setAttribute('aria-label', link.title);
        link.append(glyph('arrow-right'));
        row.append(link);
      }
      return row;
    });
    const items = node('ul');
    items.append(...rows);
    list.replaceChildren(items);
  }

  function reviewNote(review, target, { waiting, pending, paste, launchable, copied, web }) {
    if (review.error) return review.error;
    if (review.preparing || pending) return copy('正在整理交接包…', 'Preparing the handoff packet…');
    if (waiting) return copy('正在检测启动方式…', 'Checking launch options…');
    if (review.actionError) return review.actionError;
    if (review.isDemo) return copy('不启动 Agent，不写入文件。', 'No agent will start and no files will change.');
    if (paste) return copy('在原目录启动，请在新会话里粘贴。', 'Opens in the original folder. Paste into the new session.');
    if (launchable) return copy('在原目录启动；原会话不变。', 'Opens in the original folder. The old session stays unchanged.');
    if (copied) return copy('已复制。打开网页后粘贴到新会话。', 'Copied. Open the website and paste into a new session.');
    if (web) return copy('只复制，不会自动上传或访问本机目录。', 'Copy only. Nothing is uploaded or shared automatically.');
    if (graph.fault) return copy('检测失败，仍可复制交接包。', 'Scan failed. You can still copy the packet.');
    if (launcherStates[target] === 'not-found') {
      return copy('未找到 CLI。可以安装后重新检测，或先复制交接包。', 'CLI not found. Install and rescan, or copy the packet.');
    }
    const issue = launcherIssue(target);
    return issue ? copy(`${issue}，请复制交接包后手动打开目标工具。`, `${issue}. Copy the packet and open the target tool manually.`) :
      copy('需在目标工具中新建会话。', 'Open a new session in the target tool.');
  }

  function reviewControls() {
    const review = graph.review;
    if (!review) return;
    const target = $('review-target').value;
    const launchable = reviewCanLaunch(review, target);
    const paste = launchable && catalog[target]?.paste;
    const state = launcherStates[target];
    const web = $('review-web');
    web.hidden = review.isDemo || catalog[target]?.kind !== 'web';
    if (!web.hidden) web.href = catalog[target].docs;
    const copied = !web.hidden && review.copiedTarget === target;
    const waiting = !review.isDemo && graph.scanning;
    const pending = pendingHandoffNotes(review);
    const applied = review.packet && (review.notes.decisions || review.notes.evidence);
    set('review-context-scope', pending ? copy('尚未加入', 'Not in packet yet') : applied ?
      copy('已加入 · 仅本次', 'Added for this handoff') : copy('仅本次', 'This handoff only'));
    $('review-update').hidden = !(review.error || review.actionError);
    const docs = $('review-docs');
    const recheck = $('review-refresh');
    docs.hidden = review.isDemo || waiting || state !== 'not-found' || !catalog[target]?.docs;
    if (!docs.hidden) docs.href = catalog[target].docs;
    recheck.hidden = review.isDemo || !(['not-found', 'unsupported-launcher', 'opencode-v2-required'].includes(state) || graph.fault || review.actionError);
    recheck.disabled = waiting || review.busy;
    $('review-copy').hidden = !launchable;
    set('review-commit', review.isDemo ? copy('完成演示', 'Finish demo') : paste ? copy('复制并启动', 'Copy and launch') :
      launchable ? copy('启动新会话', 'Start fresh session') : copied ? copy('再次复制', 'Copy again') : copy('复制交接包', 'Copy packet'));
    set('review-note', reviewNote(review, target, { waiting, pending, paste, launchable, copied, web: !web.hidden }));
    for (const id of ['review-copy', 'review-commit']) $(id).disabled = review.busy || review.preparing || waiting || pending || !review.packet;
    $('review-update').disabled = review.busy || review.preparing || review.composing;
    for (const id of ['review-decisions', 'review-verification']) $(id).disabled = review.busy;
    for (const id of ['review-close', 'review-target']) $(id).disabled = review.busy;
    for (const save of $('review-skill-list').querySelectorAll('button')) save.disabled = review.busy || review.preparing || pending;
  }

  async function commitReview(copyOnly = false) {
    const review = graph.review;
    if (!review || review.busy || review.preparing || !review.packet || pendingHandoffNotes(review) || (!review.isDemo && graph.scanning)) return;
    const target = $('review-target').value;
    const launch = !copyOnly && reviewCanLaunch(review, target);
    const paste = launch && catalog[target]?.paste;
    review.busy = true;
    review.actionError = '';
    reviewControls();
    try {
      if (!review.isDemo && (!launch || paste) && !await copyText(review.packet, $('review-packet'))) {
        throw new Error(copy('剪贴板不可用，已选中交接包。', 'Clipboard unavailable. The packet text is selected.'));
      }
      if (launch) await api('session-launch', { ...review.ref, notes: review.notes, stamp: review.stamp, target });
    } catch (error) {
      review.busy = false;
      review.actionError = error.message;
      reviewControls();
      return;
    }
    review.confirmed = true;
    if (!review.isDemo && catalog[target]?.kind === 'web') {
      review.copiedTarget = target;
      review.busy = false;
      reviewControls();
      status(copy('交接包已复制', 'Packet copied') + ` · ${nameOf(target)}`);
      $('review-web').focus();
      return;
    }
    $('galaxy-review').close();
    status(`${review.isDemo ? copy('演示完成', 'Demo complete') : paste ? copy('已复制，请在新会话粘贴', 'Copied. Paste into the new session') :
      launch ? copy('已请求启动', 'Launch requested') : copy('交接包已复制', 'Packet copied')} · ${nameOf(target)}`);
    if (hostedDemo && review.isDemo) {
      $('map-count-group').hidden = true;
      $('demo-next-actions').hidden = false;
    }
    if (review.isDemo || launch) playDelivery(review, target);
  }

  function pulse(dot) {
    clearTimeout(pulseTimer);
    for (const other of $('map-nodes').children) delete other.dataset.received;
    dot.dataset.received = 'true';
    pulseTimer = setTimeout(() => { delete dot.dataset.received; }, 760);
  }

  function stopFlight() {
    if (!delivery) return;
    delivery.animation.cancel();
    delete delivery.dot.dataset.receiving;
    $('map-signal').hidden = true;
    plot.dataset.link = 'done';
    delivery = null;
  }

  function playDelivery(review, target) {
    stopFlight();
    const stationButton = $(`map-agent-${target}`);
    if (!stationButton) return;
    const dot = stationButton.parentElement;
    const origin = rowOrigin(review.row) || station(review.ref.agent);
    if (reduced.matches || !origin) return pulse(dot);
    dot.dataset.receiving = 'true';
    drawLink(origin, station(target));
    flight.dataset.agent = target;
    const signal = $('map-signal');
    signal.dataset.agent = target;
    const route = $('map-link');
    const distance = route.getTotalLength();
    const frames = Array.from({ length: 17 }, (_, index) => {
      const { x, y } = route.getPointAtLength(distance * index / 16);
      return { transform: `translate3d(${x}px, ${y}px, 0) rotate(45deg)` };
    });
    signal.hidden = false;
    plot.dataset.link = 'transmit';
    const animation = signal.animate(frames, { duration: 480, easing: 'cubic-bezier(.42,0,.3,1)', fill: 'both' });
    delivery = { animation, dot };
    animation.finished.then(() => {
      if (delivery?.animation !== animation) return;
      stopFlight();
      pulse(dot);
    }, () => {});
  }

  function closeDrawer() {
    const button = $(`map-agent-${graph.drawer}`);
    selectDrawer(null);
    button?.focus();
  }

  $('drawer-close').addEventListener('click', closeDrawer);
  sessionDrawer.addEventListener('animationend', event => {
    if (event.target === sessionDrawer) delete sessionDrawer.dataset.entering;
  });
  reduced.addEventListener('change', () => {
    if (!reduced.matches || !delivery) return;
    const { dot } = delivery;
    stopFlight();
    pulse(dot);
  });
  $('galaxy-local').addEventListener('click', () => chooseMode('local'));
  $('galaxy-demo').addEventListener('click', () => chooseMode('demo'));
  $('galaxy-catalog').addEventListener('click', () => {
    $('agent-catalog').showModal();
    if (!graph.scanning && !graph.found) discover();
    renderCatalog();
  });
  $('catalog-close').addEventListener('click', () => $('agent-catalog').close());
  $('catalog-refresh').addEventListener('click', discover);
  $('galaxy-refresh').addEventListener('click', () => {
    discover();
    if (canRead(graph.drawer)) loadSessions(graph.drawer, true);
  });
  $('review-close').addEventListener('click', () => $('galaxy-review').close());
  $('review-update').addEventListener('click', () => loadReview(graph.review));
  function notesEdited() {
    const review = graph.review;
    if (!review) return;
    review.error = '';
    review.actionError = '';
    queueReviewUpdate(review);
  }

  for (const id of ['review-decisions', 'review-verification']) {
    const field = $(id);
    field.addEventListener('input', notesEdited);
    field.addEventListener('compositionstart', () => {
      if (!graph.review) return;
      graph.review.composing = true;
      notesEdited();
    });
    field.addEventListener('compositionend', () => {
      if (!graph.review) return;
      graph.review.composing = false;
      notesEdited();
    });
  }
  $('review-commit').addEventListener('click', () => commitReview());
  $('review-copy').addEventListener('click', () => commitReview(true));
  $('review-refresh').addEventListener('click', () => {
    graph.review.actionError = '';
    discover();
  });
  $('review-target').addEventListener('change', () => {
    graph.review.actionError = '';
    reviewControls();
  });
  $('galaxy-review').addEventListener('cancel', event => { if (graph.review?.busy) event.preventDefault(); });
  $('galaxy-review').addEventListener('close', () => {
    if (!graph.review?.confirmed) status(copy('未交接', 'Not handed off'));
    clearTimeout(graph.review?.noteTimer);
    graph.review = null;
    $('review-decisions').value = '';
    $('review-verification').value = '';
    set('review-packet', '');
  });
  window.addEventListener('pointermove', moveDrag, { passive: false });
  window.addEventListener('pointerup', endDrag);
  window.addEventListener('pointercancel', () => endDrag(null));
  window.addEventListener('keydown', event => {
    if (event.key !== 'Escape') return;
    if (graph.drag) endDrag(null);
    else if (!document.querySelector('dialog[open]') && graph.drawer) closeDrawer();
  });
  configureInterface();
  render();
  if (graph.mode === 'local') discover();
})();
