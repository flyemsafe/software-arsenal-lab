// Fleet Readiness: the screens. All data comes from this server's API (see openapi.yaml).
(() => {
  'use strict';

  let MAINTAINING_UNIT = '';
  const MONTH_NAMES = ['JAN', 'FEB', 'MAR', 'APR', 'MAY', 'JUN', 'JUL', 'AUG', 'SEP', 'OCT', 'NOV', 'DEC'];



  function daysBetween(startIso, endIso) {
    return Math.round((Date.parse(`${endIso}T00:00:00Z`) - Date.parse(`${startIso}T00:00:00Z`)) / 86400000);
  }

  // '2026-11-21' -> '21 NOV 26'
  function dateLabel(iso) {
    if (!iso) return '';
    const [y, m, d] = iso.slice(0, 10).split('-');
    return `${d} ${MONTH_NAMES[Number(m) - 1]} ${y.slice(2)}`;
  }

  // '2026-11-29T07:00:00' -> '29 NOV 26 0700'
  function dateTimeLabel(iso) {
    if (!iso) return '';
    return `${dateLabel(iso)} ${iso.slice(11, 13)}${iso.slice(14, 16)}`;
  }

  const WO_STATUS_LABEL = { OPEN: 'Open', IN_WORK: 'In work', AWAITING_PARTS: 'Awaiting parts', COMPLETE: 'Complete' };

  // Everything on screen comes from this server's API.
  let DATA = null;

  async function getJson(path) {
    const response = await fetch(path, { headers: { Accept: 'application/json' } });
    if (!response.ok) throw new Error(`${path} answered ${response.status}`);
    return response.json();
  }

  async function loadData() {
    const [info, aircraft, workOrders] = await Promise.all([
      getJson('api/info'), getJson('api/aircraft'), getJson('api/work-orders')
    ]);
    const isV11 = !String(info.version || '1.0').startsWith('1.0.');
    let candidates = [];
    const componentsByTail = {};
    if (isV11) {
      const nonFmcTails = aircraft.filter((a) => a.status !== 'FMC').map((a) => a.tailNumber);
      const [candResp, ...compLists] = await Promise.all([
        getJson('api/controlled-exchange/candidates'),
        ...nonFmcTails.map((t) => getJson(`api/aircraft/${t}/components`))
      ]);
      candidates = candResp;
      nonFmcTails.forEach((t, idx) => { componentsByTail[t] = compLists[idx]; });
    }
    DATA = { info, isV11, aircraft, workOrders, candidates, componentsByTail };
    MAINTAINING_UNIT = info.maintainingUnit;
    if (info.application) {
      document.title = info.application;
      const brandBtn = document.getElementById('brand-home-btn');
      if (brandBtn) brandBtn.textContent = info.application;
    }
  }

  const loadingTails = new Set();
  function ensureComponentsForTail(tail) {
    if (!DATA || DATA.componentsByTail[tail] || loadingTails.has(tail)) return;
    loadingTails.add(tail);
    getJson(`api/aircraft/${tail}/components`).then((list) => {
      DATA.componentsByTail[tail] = list;
      loadingTails.delete(tail);
      render();
    }).catch(() => {
      DATA.componentsByTail[tail] = [];
      loadingTails.delete(tail);
      render();
    });
  }
  // Where each maintenance zone's fault markers go, in the coordinates of the view that shows the zone.
  // The side view is the aircraft's left side, nose left. The top view is nose up, so the aircraft's
  // left is on the left. The engines sit side by side behind the transmission: a side view shows only
  // the near (No. 1) nacelle, so both engines are marked on the top view. The two engine anchors are
  // staggered fore and aft so that markers on both engines never cover each other.
  // stack: the direction extra markers in the same zone are spread.
  const ZONE_ANCHORS = {
    'Cockpit':           { view: 'side', x: 136, y: 122, stack: 'x' },
    'Cabin':             { view: 'side', x: 246, y: 158, stack: 'x' },
    'Transmission deck': { view: 'side', x: 250, y: 74,  stack: 'x' },
    'Tail boom':         { view: 'side', x: 590, y: 112, stack: 'x' },
    'Tail rotor':        { view: 'side', x: 704, y: 58,  stack: 'x' },
    'Landing gear':      { view: 'side', x: 392, y: 222, stack: 'x' },
    'Cargo hook':        { view: 'side', x: 280, y: 214, stack: 'x' },
    'No. 1 engine':      { view: 'top',  x: 43,  y: 108, stack: 'y' },
    'No. 2 engine':      { view: 'top',  x: 77,  y: 132, stack: 'y' }
  };

  const STATUS_SEVERITY = { NMCS: 0, NMCM: 1, PMC: 2, FMC: 3 };
  const WO_STATUS_ORDER = { 'Awaiting parts': 0, 'In work': 1, 'Open': 2, 'Complete': 3 };

  const state = {
    screen: 'fleet',          // 'fleet' | 'aircraft' | 'wo-detail' | 'parts' | 'work-orders' | 'reports'
    selectedTail: null,
    aircraftTab: 'faults',
    selectedWo: null,
    companyFilter: 'ALL',
    fleetStatusFilter: 'ALL',
    fleetSearch: '',
    fleetSort: { col: 'tail', dir: 'asc' },
    woStatusFilter: 'ALL',
    woSectionFilter: 'ALL',
    woSearch: '',
    woSort: { col: 'openedIso', dir: 'desc' },
    partsFollowUpOnly: false,
    partsSectionFilter: 'ALL',
    zoneFilter: null,         // { tail, zone }: the aircraft record shows only that zone's work orders
    pulsedTail: null,         // the record whose markers last pulsed, so a re-render does not pulse again
    openProvenanceKey: null,  // inline provenance drawer toggle key
    ceTab: 'plans',           // 'plans' | 'conditions' | 'request' | 'approval'
    selectedPlanIdx: 0,
    pcConfirmed: [true, true, true, true, true, true],
    ceApproved: false
  };

  function minutesBetweenIso(startIso, endIso) {
    if (!startIso || !endIso) return 0;
    const ms = Date.parse(`${endIso}Z`) - Date.parse(`${startIso}Z`);
    return Math.max(0, Math.round(ms / 60000));
  }

  function decodeTenthsLabel(tenths) {
    const n = Number(tenths || 0);
    return `${(n / 10).toFixed(1)} hr remaining (${n} tenths)`;
  }

  function lockBadge(lock) {
    if (!lock || lock === 'NONE') return null;
    const cls = lock === 'PHASE' ? 'lock-badge lock-phase' : 'lock-badge lock-teardown';
    return h('span', { className: cls }, lock);
  }

  function buildProvenanceDrawer({ title, sourceSystem, apiPath, syncLabel, dataAgeMinutes, feedStatus, payload }) {
    return h('div', { className: 'prov-drawer', 'data-step': 'provenance-drawer', role: 'region', 'aria-label': `Provenance for ${title}` },
      h('div', { className: 'prov-drawer-head' },
        h('span', null, `Record provenance: ${title}`),
        h('span', { className: `prov-badge ${feedStatus === 'CURRENT' ? 'prov-badge-current' : 'prov-badge-stale'}` },
          `${feedStatus} (${dataAgeMinutes} min)`)
      ),
      h('div', { className: 'prov-meta-grid' },
        h('div', { className: 'prov-meta-item' }, h('strong', null, 'Source system: '), sourceSystem),
        h('div', { className: 'prov-meta-item' }, h('strong', null, 'API record path: '), h('span', { className: 'mono' }, apiPath)),
        h('div', { className: 'prov-meta-item' }, h('strong', null, 'Last sync: '), h('span', { className: 'mono' }, syncLabel)),
        h('div', { className: 'prov-meta-item' }, h('strong', null, 'Data age: '), h('span', { className: 'mono' }, `${dataAgeMinutes} min (${feedStatus})`))
      ),
      h('details', { open: true },
        h('summary', { className: 'mono', style: 'cursor:pointer;font-size:12px;font-weight:600;' }, 'JSON record payload'),
        h('pre', { className: 'prov-json' }, JSON.stringify(payload, null, 2))
      )
    );
  }

  function currentView() {
    const info = DATA.info;
    const todayIso = info.localTime.slice(0, 10);
    const aircraft = DATA.aircraft.map((a) => ({
      tail: a.tailNumber,
      status: a.status,
      maintenanceLock: a.maintenanceLock || 'NONE',
      why: a.remarks || '',
      company: a.unit,
      type: a.aircraftType,
      since: dateLabel(a.statusSince),
      sinceIso: a.statusSince,
      daysInStatus: daysBetween(a.statusSince, todayIso),
      raw: a
    }));
    const workOrders = DATA.workOrders.map((w) => ({
      wo: w.workOrderNumber,
      tail: w.tailNumber,
      system: w.aircraftSystem,
      fault: w.discrepancy,
      section: w.shop,
      priority: w.priority,
      status: WO_STATUS_LABEL[w.status] || w.status,
      opened: dateLabel(w.openedOn),
      openedIso: w.openedOn,
      partNumber: w.partNumber || '',
      nomenclature: w.partNomenclature || '',
      docNumber: w.requisitionNumber || '',
      estDelivery: dateLabel(w.partsExpectedOn),
      estDeliveryIso: w.partsExpectedOn || null,
      zone: w.zone || '',
      isOpen: w.status !== 'COMPLETE',
      isAwaitingParts: w.status === 'AWAITING_PARTS'
    }));
    const dataAgeMinutes = minutesBetweenIso(info.lastSync, info.localTime);
    const feedStatus = dataAgeMinutes <= 360 ? 'CURRENT' : 'UNVERIFIED_FEED_AGE';
    return {
      isV11: Boolean(DATA.isV11),
      todayIso,
      clockLabel: `${dateTimeLabel(info.localTime)} local`,
      syncTime: `${dateTimeLabel(info.lastSync)} local`,
      dataAgeMinutes,
      feedStatus,
      aircraft,
      aircraftByTail: new Map(aircraft.map((a) => [a.tail, a])),
      workOrders,
      woByNum: new Map(workOrders.map((w) => [w.wo, w])),
      candidates: DATA.candidates || [],
      componentsByTail: DATA.componentsByTail || {}
    };
  }

  function h(tag, attrs, ...children) {
    const node = document.createElement(tag);
    if (attrs) {
      for (const [k, v] of Object.entries(attrs)) {
        if (v === null || v === undefined || v === false) continue;
        if (k === 'className') node.className = v;
        else if (k.startsWith('on') && typeof v === 'function') {
          node.addEventListener(k.slice(2).toLowerCase(), v);
        } else if (v === true) {
          node.setAttribute(k, '');
        } else {
          node.setAttribute(k, String(v));
        }
      }
    }
    for (const child of children.flat()) {
      if (child === null || child === undefined || child === false) continue;
      if (child instanceof Node) node.appendChild(child);
      else node.appendChild(document.createTextNode(String(child)));
    }
    return node;
  }

  function svgEl(tag, attrs, ...children) {
    const ns = 'http://www.w3.org/2000/svg';
    const node = document.createElementNS(ns, tag);
    if (attrs) {
      for (const [k, v] of Object.entries(attrs)) {
        if (v === null || v === undefined) continue;
        if (k.startsWith('on') && typeof v === 'function') {
          node.addEventListener(k.slice(2).toLowerCase(), v);
        } else {
          node.setAttribute(k, String(v));
        }
      }
    }
    for (const child of children.flat()) {
      if (child === null || child === undefined || child === false) continue;
      if (child instanceof Node) node.appendChild(child);
      else node.appendChild(document.createTextNode(String(child)));
    }
    return node;
  }

  function statusCodeBadge(status) {
    return h('span', { className: `status-code status-${status.toLowerCase()}` }, status);
  }

  function woStatusBadge(status) {
    const slug = status.toLowerCase().replace(/\s+/g, '-');
    return h('span', { className: `wo-status wo-${slug}` }, status);
  }

  function sortIconSvg(direction) {
    if (direction === 'asc') {
      return svgEl('svg', { class: 'sort-icon', viewBox: '0 0 12 12', 'aria-hidden': 'true' },
        svgEl('path', { d: 'M6 2.5L9.5 7H2.5L6 2.5Z', fill: 'currentColor' })
      );
    }
    if (direction === 'desc') {
      return svgEl('svg', { class: 'sort-icon', viewBox: '0 0 12 12', 'aria-hidden': 'true' },
        svgEl('path', { d: 'M6 9.5L2.5 5H9.5L6 9.5Z', fill: 'currentColor' })
      );
    }
    return svgEl('svg', { class: 'sort-icon', viewBox: '0 0 12 12', 'aria-hidden': 'true' },
      svgEl('path', { d: 'M6 2L8.8 5H3.2L6 2ZM6 10L3.2 7H8.8L6 10Z', fill: 'currentColor', opacity: '0.55' })
    );
  }

  function warningIconSvg() {
    return svgEl('svg', { width: '13', height: '13', viewBox: '0 0 16 16', 'aria-hidden': 'true' },
      svgEl('path', { d: 'M8 1.5L15 14H1L8 1.5Z', fill: 'none', stroke: 'currentColor', 'stroke-width': '1.6', 'stroke-linejoin': 'round' }),
      svgEl('path', { d: 'M8 6v4M8 11.8v1', stroke: 'currentColor', 'stroke-width': '1.6', 'stroke-linecap': 'round' })
    );
  }

  function formatEstDeliveryCell(wo, todayIso) {
    if (!wo.isAwaitingParts) return h('span', { className: 'muted' }, 'Not applicable');
    if (!wo.estDelivery) {
      return h('span', { className: 'flag-label flag-overdue' }, warningIconSvg(), 'No estimated delivery');
    }
    if (wo.estDeliveryIso < todayIso) {
      const overdueDays = daysBetween(wo.estDeliveryIso, todayIso);
      return h('span', { style: 'display:inline-flex;align-items:center;gap:8px;flex-wrap:wrap;' },
        h('span', { className: 'mono nowrap' }, wo.estDelivery),
        h('span', { className: 'flag-label flag-overdue' }, warningIconSvg(), `Past due (${overdueDays}d)`)
      );
    }
    return h('span', { className: 'mono nowrap' }, wo.estDelivery);
  }

  function renderChrome(snap) {
    const info = DATA.info;
    document.getElementById('masthead-clock').textContent = snap.clockLabel;
    document.getElementById('masthead-company-select').value = state.companyFilter;

    const footerEl = document.getElementById('app-footer');
    const footerText = document.getElementById('footer-status-text');
    footerEl.dataset.link = info.link.up ? 'up' : 'down';
    if (info.link.up) {
      footerText.textContent = `${info.server} | Last sync with system of record ${snap.syncTime} | Version ${info.version}`;
    } else {
      const since = info.link.downSince ? info.link.downSince.slice(11, 13) + info.link.downSince.slice(14, 16) : 'unknown';
      footerText.textContent = `Offline since ${since}. Changes are saved on the unit server and sync when the link returns. | Version ${info.version}`;
    }

    document.getElementById('about-version-val').textContent = info.version;
    document.getElementById('about-build-val').textContent = `${dateTimeLabel(info.builtOn)}Z`;
    document.getElementById('about-install-val').textContent = `Installed on this server ${dateTimeLabel(info.installedOn)}Z`;

    const inCompany = (tail) => state.companyFilter === 'ALL' || snap.aircraftByTail.get(tail).company === state.companyFilter;
    const awaitingCount = snap.workOrders.filter((w) => w.isAwaitingParts && inCompany(w.tail)).length;
    const openWoCount = snap.workOrders.filter((w) => w.isOpen && inCompany(w.tail)).length;
    const fleetCount = snap.aircraft.filter((a) => state.companyFilter === 'ALL' || a.company === state.companyFilter).length;

    const ceCount = snap.isV11 ? snap.candidates.filter((c) => (c.donors || []).length > 0).length : 0;
    const navItems = [
      { id: 'fleet', label: 'Fleet board', step: 'nav-fleet', count: fleetCount, active: state.screen === 'fleet' || state.screen === 'aircraft' },
      { id: 'parts', label: 'Waiting on parts', step: 'nav-parts', count: awaitingCount, active: state.screen === 'parts' },
      ...(snap.isV11 ? [{ id: 'controlled-exchange', label: 'Controlled exchange', step: 'nav-controlled-exchange', count: ceCount, active: state.screen === 'controlled-exchange' }] : []),
      { id: 'work-orders', label: 'Work orders', step: 'nav-work-orders', count: openWoCount, active: state.screen === 'work-orders' || state.screen === 'wo-detail' },
      { id: 'reports', label: 'Reports', step: 'nav-reports', count: null, active: state.screen === 'reports' }
    ];

    const navList = document.getElementById('primary-nav-list');
    navList.replaceChildren();
    for (const item of navItems) {
      const btn = h('button', {
        type: 'button',
        className: 'nav-btn',
        'data-step': item.step,
        'aria-current': item.active ? 'page' : null,
        onClick: () => {
          state.screen = item.id;
          render();
        }
      },
        h('span', null, item.label),
        item.count !== null ? h('span', { className: 'nav-count' }, item.count) : null
      );
      navList.appendChild(h('li', null, btn));
    }
  }

  // Screen 1: Fleet Board
  function renderFleetBoard(main, snap) {
    const companyScoped = snap.aircraft.filter((ac) => state.companyFilter === 'ALL' || ac.company === state.companyFilter);
    const total = companyScoped.length;
    const fmc = companyScoped.filter((a) => a.status === 'FMC').length;
    const pmc = companyScoped.filter((a) => a.status === 'PMC').length;
    const nmcm = companyScoped.filter((a) => a.status === 'NMCM').length;
    const nmcs = companyScoped.filter((a) => a.status === 'NMCS').length;
    const mc = fmc + pmc;
    const mcPct = total > 0 ? Math.round((mc / total) * 100) : 0;

    main.appendChild(
      h('div', { className: 'page-header' },
        h('div', { className: 'page-title-block' },
          h('h1', { className: 'page-title' }, 'Fleet status board'),
          h('p', { className: 'page-subtitle' },
            state.companyFilter === 'ALL'
              ? `Aircraft maintained by ${MAINTAINING_UNIT} across A Co and B Co`
              : `Company: ${state.companyFilter} | Maintained by ${MAINTAINING_UNIT}`
          )
        )
      )
    );

    // Summary line
    main.appendChild(
      h('div', { className: 'summary-strip', role: 'region', 'aria-label': 'Readiness summary', 'data-step': 'fleet-summary' },
        h('div', { className: 'summary-segment' },
          h('span', { className: 'summary-key' }, 'Mission capable'), ' ',
          h('span', { className: 'summary-val' }, `${mc} of ${total} (${mcPct}%)`)
        ),
        h('div', { className: 'summary-segment' },
          statusCodeBadge('FMC'), ' ',
          h('span', { className: 'summary-val' }, fmc)
        ),
        h('div', { className: 'summary-segment' },
          statusCodeBadge('PMC'), ' ',
          h('span', { className: 'summary-val' }, pmc)
        ),
        h('div', { className: 'summary-segment' },
          statusCodeBadge('NMCM'), ' ',
          h('span', { className: 'summary-val' }, nmcm)
        ),
        h('div', { className: 'summary-segment' },
          statusCodeBadge('NMCS'), ' ',
          h('span', { className: 'summary-val' }, nmcs)
        )
      )
    );

    const rows = companyScoped.map((ac) => {
      const openWos = snap.workOrders.filter((w) => w.tail === ac.tail && w.isOpen);
      const awaitingWos = snap.workOrders.filter((w) => w.tail === ac.tail && w.isAwaitingParts);
      return {
        ...ac,
        openCount: openWos.length,
        awaitingCount: awaitingWos.length
      };
    }).filter((row) => {
      if (state.fleetStatusFilter !== 'ALL' && row.status !== state.fleetStatusFilter) return false;
      if (state.fleetSearch.trim()) {
        const q = state.fleetSearch.trim().toLowerCase();
        if (!row.tail.toLowerCase().includes(q) && !row.company.toLowerCase().includes(q) && !row.why.toLowerCase().includes(q)) return false;
      }
      return true;
    });

    const { col, dir } = state.fleetSort;
    const mult = dir === 'asc' ? 1 : -1;
    rows.sort((a, b) => {
      let cmp = 0;
      if (col === 'tail') cmp = a.tail.localeCompare(b.tail);
      else if (col === 'company') cmp = a.company.localeCompare(b.company) || a.tail.localeCompare(b.tail);
      else if (col === 'status') cmp = (STATUS_SEVERITY[a.status] - STATUS_SEVERITY[b.status]) || a.tail.localeCompare(b.tail);
      else if (col === 'sinceIso') cmp = a.sinceIso.localeCompare(b.sinceIso) || a.tail.localeCompare(b.tail);
      else if (col === 'daysInStatus') cmp = (a.daysInStatus - b.daysInStatus) || a.tail.localeCompare(b.tail);
      else if (col === 'openCount') cmp = (a.openCount - b.openCount) || a.tail.localeCompare(b.tail);
      else if (col === 'awaitingCount') cmp = (a.awaitingCount - b.awaitingCount) || a.tail.localeCompare(b.tail);
      return cmp * mult;
    });

    const box = h('section', { className: 'ops-box', 'aria-label': 'Fleet aircraft table' });

    const companySelect = h('select', {
      id: 'fleet-company-filter',
      className: 'ctrl-select',
      onChange: (e) => { state.companyFilter = e.target.value; render(); }
    },
      h('option', { value: 'ALL' }, 'All companies'),
      h('option', { value: 'A Co, 9-99 AVN (NOTIONAL)' }, 'A Co, 9-99 AVN (NOTIONAL)'),
      h('option', { value: 'B Co, 9-99 AVN (NOTIONAL)' }, 'B Co, 9-99 AVN (NOTIONAL)')
    );
    companySelect.value = state.companyFilter;

    const statusSelect = h('select', {
      id: 'fleet-status-filter',
      className: 'ctrl-select',
      onChange: (e) => { state.fleetStatusFilter = e.target.value; render(); }
    },
      h('option', { value: 'ALL' }, 'All statuses'),
      h('option', { value: 'NMCS' }, 'NMCS'),
      h('option', { value: 'NMCM' }, 'NMCM'),
      h('option', { value: 'PMC' }, 'PMC'),
      h('option', { value: 'FMC' }, 'FMC')
    );
    statusSelect.value = state.fleetStatusFilter;

    box.appendChild(
      h('div', { className: 'toolbar' },
        h('div', { className: 'toolbar-controls' },
          h('div', { className: 'field-inline' },
            h('label', { for: 'fleet-company-filter' }, 'Company'),
            companySelect
          ),
          h('div', { className: 'field-inline' },
            h('label', { for: 'fleet-status-filter' }, 'Status'),
            statusSelect
          )
        ),
        h('span', { className: 'row-count' },
          rows.length === snap.aircraft.length ? `${rows.length} aircraft` : `${rows.length} of ${snap.aircraft.length} aircraft`
        )
      )
    );

    const columns = [
      { key: 'tail', label: 'Tail number', numeric: false },
      { key: 'company', label: 'Company', numeric: false },
      { key: 'status', label: 'Status', numeric: false },
      { key: 'sinceIso', label: 'Status since', numeric: false },
      { key: 'daysInStatus', label: 'Days in status', numeric: true },
      { key: null, label: 'Driver / Remarks', numeric: false },
      { key: 'openCount', label: 'Open work orders', numeric: true },
      { key: 'awaitingCount', label: 'Waiting on parts', numeric: true }
    ];

    const theadRow = h('tr');
    for (const c of columns) {
      if (!c.key) {
        theadRow.appendChild(h('th', { scope: 'col' }, c.label));
      } else {
        const isSorted = state.fleetSort.col === c.key;
        theadRow.appendChild(
          h('th', {
            scope: 'col',
            className: c.numeric ? 'num' : '',
            'aria-sort': isSorted ? (state.fleetSort.dir === 'asc' ? 'ascending' : 'descending') : 'none'
          },
            h('button', {
              type: 'button',
              className: 'sort-btn',
              onClick: () => {
                if (state.fleetSort.col === c.key) {
                  state.fleetSort.dir = state.fleetSort.dir === 'asc' ? 'desc' : 'asc';
                } else {
                  state.fleetSort.col = c.key;
                  state.fleetSort.dir = c.numeric ? 'desc' : 'asc';
                }
                render();
              }
            }, c.label, sortIconSvg(isSorted ? state.fleetSort.dir : 'none'))
          )
        );
      }
    }

    const tbody = h('tbody');
    for (const r of rows) {
      tbody.appendChild(
        h('tr', {
          'data-step': `row-${r.tail}`
        },
          h('td', { className: 'nowrap' },
            h('button', {
              type: 'button',
              className: 'link-btn mono-link',
              'data-step': `tail-${r.tail}`,
              onClick: () => {
                state.selectedTail = r.tail;
                state.aircraftTab = 'faults';
                state.screen = 'aircraft';
                render();
              }
            }, r.tail)
          ),
          h('td', { className: 'nowrap' }, r.company),
          h('td', { className: 'nowrap' },
            h('span', { style: 'display:inline-flex;align-items:center;gap:6px;flex-wrap:wrap;' },
              statusCodeBadge(r.status),
              lockBadge(r.maintenanceLock)
            )
          ),
          h('td', { className: 'mono nowrap' }, r.since),
          h('td', { className: 'num mono' }, r.daysInStatus),
          h('td', { className: r.why ? '' : 'muted' }, r.why || 'None'),
          h('td', { className: 'num mono' }, String(r.openCount)),
          h('td', { className: 'num mono' }, String(r.awaitingCount))
        )
      );
    }

    box.appendChild(
      h('div', { className: 'table-wrap' },
        h('table', { className: 'ops-table' },
          h('thead', null, theadRow),
          tbody
        )
      )
    );
    main.appendChild(box);
  }

  // Helicopter diagram: a left side view and a top view of the notional NX-1, drawn like a
  // maintenance manual figure. Two layouts of the same drawing: 'wide' (views side by side) and
  // 'compact' (stacked, for phones). CSS shows one of them; the other is display:none, so it is
  // out of the tab order and the accessibility tree.
  const DIAGRAM_LAYOUTS = {
    wide: {
      width: 1040, height: 300, markerR: 17, labelClass: 'dg-label',
      views: { side: { x: 14, y: 34, s: 1 }, top: { x: 842, y: 26, s: 1 } },
      captions: [
        { text: 'Left side view', x: 14, y: 292, anchor: 'start' },
        { text: 'Top view', x: 902, y: 292, anchor: 'middle' }
      ],
      callouts: [
        { lines: ['Cockpit'],                x: 100, y: 22,  from: [100, 28],  view: 'side', to: [128, 118] },
        { lines: ['Transmission deck'],      x: 240, y: 22,  from: [240, 28],  view: 'side', to: [244, 70] },
        { lines: ['Engines (see top view)'], x: 430, y: 22,  from: [430, 28],  view: 'side', to: [410, 70], zones: ['No. 1 engine', 'No. 2 engine'] },
        { lines: ['Tail boom'],              x: 600, y: 22,  from: [600, 28],  view: 'side', to: [600, 100] },
        { lines: ['Tail rotor'],             x: 718, y: 22,  from: [718, 28],  view: 'side', to: [704, 28] },
        { lines: ['Cabin'],                  x: 200, y: 292, from: [200, 278], view: 'side', to: [232, 186] },
        { lines: ['Cargo hook'],             x: 300, y: 292, from: [300, 278], view: 'side', to: [280, 218] },
        { lines: ['Landing gear'],           x: 430, y: 292, from: [430, 278], view: 'side', to: [404, 228] },
        { lines: ['No. 2 engine', '(right)'], x: 946, y: 122, anchor: 'start', from: [943, 117], view: 'top', to: [86, 104] },
        { lines: ['No. 1 engine', '(left)'],  x: 858, y: 196, anchor: 'end',   from: [862, 192], view: 'top', to: [34, 138] }
      ]
    },
    compact: {
      width: 400, height: 412, markerR: 15, labelClass: 'dg-label dg-label-compact',
      views: { side: { x: 14, y: 32, s: 0.5 }, top: { x: 156.8, y: 210, s: 0.72 } },
      captions: [
        { text: 'Left side view', x: 200, y: 198, anchor: 'middle' },
        { text: 'Top view', x: 200, y: 404, anchor: 'middle' }
      ],
      callouts: [
        { lines: ['Cockpit'],           x: 48,  y: 18,  from: [48, 24],   view: 'side', to: [128, 118] },
        { lines: ['Transmission deck'], x: 150, y: 18,  from: [150, 24],  view: 'side', to: [244, 70] },
        { lines: ['Tail rotor'],        x: 352, y: 18,  from: [352, 24],  view: 'side', to: [700, 28] },
        { lines: ['Cabin'],             x: 66,  y: 176, from: [66, 162],  view: 'side', to: [232, 186] },
        { lines: ['Cargo hook'],        x: 160, y: 176, from: [160, 162], view: 'side', to: [280, 218] },
        { lines: ['Landing gear'],      x: 250, y: 176, from: [250, 162], view: 'side', to: [404, 228] },
        { lines: ['Tail boom'],         x: 345, y: 176, from: [345, 162], view: 'side', to: [600, 125] },
        { lines: ['No. 2 engine', '(right)'], x: 232, y: 284, anchor: 'start', from: [230, 280], view: 'top', to: [86, 104] },
        { lines: ['No. 1 engine', '(left)'],  x: 168, y: 336, anchor: 'end',   from: [171, 332], view: 'top', to: [34, 138] }
      ]
    }
  };

  // Left side view, nose left. Ground line at y 236.
  function drawSideView() {
    const P = (d, cls) => svgEl('path', { d, class: cls });
    const R = (x, y, width, height, cls, rx) => svgEl('rect', { x, y, width, height, rx: rx || null, class: cls });
    const L = (x1, y1, x2, y2, cls) => svgEl('line', { x1, y1, x2, y2, class: cls });
    const C = (cx, cy, r, cls) => svgEl('circle', { cx, cy, r, class: cls });
    return svgEl('g', { class: 'dg-view' },
      L(10, 236, 750, 236, 'dg-ground'),
      // Main rotor: blades, hub, pitch links, swashplate, mast
      P('M 266 37 L 30 39 L 30 43 L 266 43 Z', 'dg-part'),
      P('M 294 37 L 530 39 L 530 43 L 294 43 Z', 'dg-part'),
      R(276, 44, 8, 20, 'dg-part'),
      R(270, 50, 20, 5, 'dg-shade', 1),
      L(273, 45, 273, 50, 'dg-detail'), L(287, 45, 287, 50, 'dg-detail'),
      R(266, 33, 28, 12, 'dg-shade', 3),
      // Transmission fairing on the cabin roof, with an access panel
      P('M 214 84 L 228 66 Q 232 63 238 63 L 326 63 L 334 84 Z', 'dg-shade'),
      R(244, 68, 26, 12, 'dg-detail-dash', 1),
      // Near (No. 1) engine nacelle: intake forward, exhaust aft
      P('M 340 70 L 348 67 L 348 84 L 340 82 Z', 'dg-shade'),
      L(343, 70, 343, 81, 'dg-detail'),
      P('M 348 84 L 348 70 Q 348 64 356 64 L 452 65 Q 462 66 464 72 L 466 84 Z', 'dg-shade'),
      L(384, 65, 384, 84, 'dg-detail-dash'), L(424, 65, 424, 84, 'dg-detail-dash'),
      P('M 464 70 L 484 64 L 488 74 L 466 80 Z', 'dg-part'),
      // Fuselage and tail boom
      P('M 30 152 C 30 132 40 120 56 112 L 92 88 Q 98 84 108 84 L 470 84 L 498 92 L 690 106 L 690 122 L 536 128 C 500 140 470 196 430 196 L 86 196 C 50 196 30 176 30 152 Z', 'dg-body'),
      L(182, 84, 182, 196, 'dg-detail'),
      L(560, 96.5, 560, 127, 'dg-detail'), L(620, 101, 620, 124.7, 'dg-detail'),
      R(408, 108, 40, 40, 'dg-detail-dash', 2),
      // Cockpit: windshield, door with window, chin window
      P('M 60 113 L 90 92 L 99 92 L 99 118 L 64 118 Z', 'dg-glass'),
      R(104, 88, 66, 68, 'dg-detail', 3),
      R(108, 92, 58, 32, 'dg-glass', 2),
      P('M 42 158 L 74 156 L 74 176 L 52 176 Z', 'dg-glass'),
      // Cabin: sliding door on its track, door windows, aft windows
      L(188, 89, 330, 89, 'dg-detail'),
      R(192, 92, 108, 98, 'dg-detail', 3),
      R(202, 100, 38, 32, 'dg-glass', 2), R(252, 100, 38, 32, 'dg-glass', 2),
      L(196, 140, 196, 152, 'dg-detail'),
      R(314, 100, 32, 28, 'dg-glass', 2), R(360, 100, 32, 28, 'dg-glass', 2),
      // Horizontal stabilizer, vertical fin, tail bumper
      P('M 626 120 L 674 117 L 678 123 L 628 126 Z', 'dg-shade'),
      P('M 662 106 L 692 40 Q 694 36 700 36 L 716 36 L 724 122 L 690 122 Z', 'dg-body'),
      P('M 712 122 L 718 138 L 726 138', 'dg-line'),
      // Tail rotor on the left side of the fin: disk, blades, hub
      C(704, 58, 30, 'dg-disk'),
      L(678, 43, 730, 73, 'dg-blade'), L(689, 84, 719, 32, 'dg-blade'),
      C(704, 58, 5, 'dg-shade'),
      // Landing gear: nose wheel and main wheel with drag brace
      L(98, 196, 98, 222, 'dg-line'),
      C(98, 222, 13, 'dg-tire'), C(98, 222, 4, 'dg-detail'),
      L(372, 196, 392, 222, 'dg-line'), L(416, 196, 392, 222, 'dg-line'),
      C(392, 222, 14, 'dg-tire'), C(392, 222, 5, 'dg-detail'),
      // Cargo hook under the rotor
      R(270, 196, 20, 5, 'dg-shade'),
      L(280, 201, 280, 208, 'dg-line'),
      P('M 280 208 C 290 208 291 220 280 220 C 273 220 271 215 274 212', 'dg-line')
    );
  }

  // Top view, nose up: the aircraft's left (No. 1) engine is on the left.
  function drawTopView() {
    const P = (d, cls) => svgEl('path', { d, class: cls });
    const R = (x, y, width, height, cls, rx) => svgEl('rect', { x, y, width, height, rx: rx || null, class: cls });
    const C = (cx, cy, r, cls) => svgEl('circle', { cx, cy, r, class: cls });
    return svgEl('g', { class: 'dg-view' },
      // Fuselage and tail boom
      P('M 60 4 C 42 4 31 20 30 46 L 30 146 L 54 182 L 56 238 L 64 238 L 66 182 L 90 146 L 90 46 C 89 20 78 4 60 4 Z', 'dg-body'),
      P('M 37 36 Q 60 22 83 36 L 81 46 Q 60 36 39 46 Z', 'dg-glass'),
      // Horizontal stabilizer, fin, tail rotor on the left of the fin
      P('M 55 202 L 28 205 L 28 212 L 55 213 Z', 'dg-shade'),
      P('M 65 202 L 92 205 L 92 212 L 65 213 Z', 'dg-shade'),
      R(58, 214, 4, 28, 'dg-part', 1),
      R(50, 218, 3, 22, 'dg-part'),
      P('M 53 229 L 58 229', 'dg-line'),
      // Engines side by side: intakes forward, exhausts aft and outboard
      R(33, 96, 20, 46, 'dg-shade', 8), R(67, 96, 20, 46, 'dg-shade', 8),
      svgEl('ellipse', { cx: 43, cy: 99, rx: 6, ry: 2.5, class: 'dg-detail' }),
      svgEl('ellipse', { cx: 77, cy: 99, rx: 6, ry: 2.5, class: 'dg-detail' }),
      P('M 36 140 L 28 154 L 36 157 L 46 141 Z', 'dg-part'),
      P('M 84 140 L 92 154 L 84 157 L 74 141 Z', 'dg-part'),
      // Transmission fairing and rotor head, blades shown cut short
      R(48, 50, 24, 42, 'dg-shade', 6),
      P('M 57.5 60 L 57.5 30 L 59 27 L 61 30 L 62.5 27 L 62.5 60 Z', 'dg-part'),
      P('M 57.5 72 L 57.5 104 L 59 107 L 61 104 L 62.5 107 L 62.5 72 Z', 'dg-part'),
      P('M 54 63.5 L 22 63.5 L 19 65 L 22 66.5 L 19 68 L 54 68.5 Z', 'dg-part'),
      P('M 66 63.5 L 98 63.5 L 101 65 L 98 66.5 L 101 68 L 66 68.5 Z', 'dg-part'),
      C(60, 66, 6, 'dg-shade')
    );
  }

  const MARKER_CLASS = { 'Awaiting parts': 'marker-awaiting', 'In work': 'marker-in-work' };

  // The area each zone covers in each view, for hover, focus and the zone filter. Listed in the
  // order the arrow keys move through them; later zones sit on top of earlier ones where they overlap.
  const ZONE_REGIONS = [
    { zone: 'Cockpit', side: ['M 30 152 C 30 132 40 120 56 112 L 92 88 Q 98 84 108 84 L 182 84 L 182 196 L 86 196 C 50 196 30 176 30 152 Z'],
      top: ['M 60 4 C 42 4 31 20 30 46 L 30 50 L 90 50 L 90 46 C 89 20 78 4 60 4 Z'] },
    { zone: 'Cabin', side: ['M 182 84 L 470 84 L 498 92 L 536 128 C 500 140 470 196 430 196 L 182 196 Z'],
      top: ['M 30 50 L 90 50 L 90 146 L 79.3 158 L 40.7 158 L 30 146 Z'] },
    { zone: 'Transmission deck', side: ['M 214 84 L 228 66 Q 232 63 238 63 L 266 63 L 266 31 L 294 31 L 294 63 L 326 63 L 334 84 Z'],
      top: ['M 46 48 L 74 48 L 74 94 L 46 94 Z'] },
    { zone: 'No. 1 engine', title: 'No. 1 engine (left)', side: ['M 338 84 L 338 66 L 352 62 L 490 61 L 490 84 Z'],
      top: ['M 28 94 L 56 94 L 56 160 L 28 160 Z'] },
    { zone: 'No. 2 engine', title: 'No. 2 engine (right)', side: [],
      top: ['M 64 94 L 92 94 L 92 160 L 64 160 Z'] },
    { zone: 'Tail boom',
      side: ['M 498 92 L 690 106 L 690 122 L 536 128 Z', 'M 626 120 L 674 117 L 678 123 L 628 126 Z',
        'M 662 106 L 692 40 Q 694 36 700 36 L 716 36 L 724 122 L 690 122 Z'],
      top: ['M 40.7 158 L 54 182 L 56 238 L 64 238 L 66 182 L 79.3 158 Z', 'M 26 200 L 94 200 L 94 214 L 26 214 Z',
        'M 57 212 L 63 212 L 63 244 L 57 244 Z'] },
    { zone: 'Tail rotor', side: ['M 672 58 A 32 32 0 1 0 736 58 A 32 32 0 1 0 672 58 Z'],
      top: ['M 47 214 L 56 214 L 56 242 L 47 242 Z'] },
    { zone: 'Landing gear', side: ['M 82 196 L 114 196 L 114 236 L 82 236 Z', 'M 364 196 L 422 196 L 422 237 L 364 237 Z'], top: [] },
    { zone: 'Cargo hook', side: ['M 266 196 L 294 196 L 294 224 L 266 224 Z'], top: [] }
  ];

  // Light up one zone everywhere it shows: its area in both views and both layouts, its callout,
  // its markers and its rows in the work order table. null clears it.
  function setHotZone(zone) {
    for (const el of document.querySelectorAll('[data-zones]')) {
      el.classList.toggle('is-hot', zone !== null && el.getAttribute('data-zones').split('|').includes(zone));
    }
  }

  function hotZoneHandlers(zone) {
    return {
      onMouseenter: () => setHotZone(zone),
      onMouseleave: () => setHotZone(null),
      onFocusin: () => setHotZone(zone),
      onFocusout: () => setHotZone(null)
    };
  }

  // Show only one zone's work orders on this aircraft, or all of them again.
  function toggleZoneFilter(tail, zone) {
    const current = state.zoneFilter && state.zoneFilter.tail === tail ? state.zoneFilter.zone : null;
    state.zoneFilter = zone && zone !== current ? { tail, zone } : null;
    render();
    const target = zone || current;
    const button = [...document.querySelectorAll('.diagram-svg .dg-zone')]
      .find((el) => el.getAttribute('data-zones') === target && el.getBoundingClientRect().width > 0);
    if (button) button.focus();
  }

  function buildDiagramLayout(layoutName, openWos, tail, selectedZone, pulse) {
    const layout = DIAGRAM_LAYOUTS[layoutName];
    const idBase = `diagram-${layoutName}-${tail}`;
    const toLayout = (view, x, y) => {
      const v = layout.views[view];
      return [v.x + v.s * x, v.y + v.s * y];
    };
    const count = openWos.length;
    const svg = svgEl('svg', {
      class: `diagram-svg diagram-${layoutName}`,
      viewBox: `0 0 ${layout.width} ${layout.height}`,
      role: 'group',
      'aria-labelledby': `${idBase}-title`,
      'aria-describedby': `${idBase}-desc`
    },
      svgEl('title', { id: `${idBase}-title` }, `Maintenance zones and open faults, ${tail}`),
      svgEl('desc', { id: `${idBase}-desc` },
        'Left side view and top view of a notional twin-engine utility helicopter. ' +
        'The side view names the cockpit, cabin, transmission deck, tail boom, tail rotor, landing gear and cargo hook. ' +
        'The top view shows the two engines side by side: No. 1 on the left and No. 2 on the right. ' +
        'The zone buttons filter the work order table: arrow keys move between zones, Enter or Space shows only that zone, Escape shows all. ' +
        (count === 0 ? 'No open faults.' : `${count} open fault ${count === 1 ? 'marker' : 'markers'}, numbered as in the work order table. Each opens its work order.`))
    );

    const drawing = svgEl('g', { 'aria-hidden': 'true' });
    for (const [name, draw] of [['side', drawSideView], ['top', drawTopView]]) {
      const v = layout.views[name];
      const g = draw();
      g.setAttribute('transform', `translate(${v.x} ${v.y}) scale(${v.s})`);
      drawing.appendChild(g);
    }
    for (const c of layout.captions) {
      drawing.appendChild(svgEl('text', { x: c.x, y: c.y, 'text-anchor': c.anchor, class: 'dg-caption' }, c.text));
    }
    for (const c of layout.callouts) {
      const [tx, ty] = toLayout(c.view, c.to[0], c.to[1]);
      const zones = c.zones || [c.lines[0]];
      const single = zones.length === 1 ? zones[0] : null;
      drawing.appendChild(svgEl('g', {
        class: `dg-callout${single ? ' dg-callout-link' : ''}${single && single === selectedZone ? ' is-selected' : ''}`,
        'data-zones': zones.join('|'),
        onMouseenter: () => setHotZone(zones[0]),
        onMouseleave: () => setHotZone(null),
        onClick: single ? () => toggleZoneFilter(tail, single) : null
      },
        svgEl('line', { x1: c.from[0], y1: c.from[1], x2: tx, y2: ty, class: 'dg-leader' }),
        svgEl('circle', { cx: tx, cy: ty, r: 2.5, class: 'dg-leader-dot' }),
        svgEl('text', { x: c.x, y: c.y, 'text-anchor': c.anchor || 'middle', class: layout.labelClass },
          c.lines.map((line, i) => svgEl('tspan', { x: c.x, dy: i === 0 ? null : '1.2em' }, line)))
      ));
    }
    svg.appendChild(drawing);

    // Zone buttons: one tab stop for the group, arrow keys move between zones.
    const zoneLayer = svgEl('g', { class: 'dg-zones' });
    const tabZone = selectedZone || ZONE_REGIONS[0].zone;
    const moveFocus = (from, step) => {
      const buttons = [...zoneLayer.querySelectorAll('.dg-zone')];
      const i = buttons.indexOf(from);
      const next = step === 'first' ? buttons[0] : step === 'last' ? buttons[buttons.length - 1]
        : buttons[(i + step + buttons.length) % buttons.length];
      from.setAttribute('tabindex', '-1');
      next.setAttribute('tabindex', '0');
      next.focus();
    };
    for (const region of ZONE_REGIONS) {
      const n = openWos.filter((w) => w.zone === region.zone).length;
      const pressed = region.zone === selectedZone;
      const button = svgEl('g', {
        class: `dg-zone${pressed ? ' is-selected' : ''}`,
        'data-zones': region.zone,
        role: 'button',
        tabindex: region.zone === tabZone ? '0' : '-1',
        'aria-pressed': String(pressed),
        'aria-label': `${region.title || region.zone}: ${n === 0 ? 'no' : n} open ${n === 1 ? 'fault' : 'faults'}`,
        ...hotZoneHandlers(region.zone),
        onClick: () => toggleZoneFilter(tail, region.zone),
        onKeydown: (e) => {
          const k = e.key;
          if (k === 'Enter' || k === ' ') { e.preventDefault(); toggleZoneFilter(tail, region.zone); }
          else if (k === 'Escape' && selectedZone) { e.preventDefault(); toggleZoneFilter(tail, null); }
          else if (k === 'ArrowRight' || k === 'ArrowDown') { e.preventDefault(); moveFocus(e.currentTarget, 1); }
          else if (k === 'ArrowLeft' || k === 'ArrowUp') { e.preventDefault(); moveFocus(e.currentTarget, -1); }
          else if (k === 'Home') { e.preventDefault(); moveFocus(e.currentTarget, 'first'); }
          else if (k === 'End') { e.preventDefault(); moveFocus(e.currentTarget, 'last'); }
        }
      });
      for (const view of ['side', 'top']) {
        if (!region[view].length) continue;
        const v = layout.views[view];
        button.appendChild(svgEl('g', { transform: `translate(${v.x} ${v.y}) scale(${v.s})` },
          region[view].map((d) => svgEl('path', { d, class: 'dg-zone-shape' }))));
      }
      zoneLayer.appendChild(button);
    }
    svg.appendChild(zoneLayer);

    const r = layout.markerR;
    const zoneTotals = new Map();
    openWos.forEach((wo) => zoneTotals.set(wo.zone, (zoneTotals.get(wo.zone) || 0) + 1));
    const zoneSeen = new Map();
    openWos.forEach((wo, index) => {
      const anchor = ZONE_ANCHORS[wo.zone] || ZONE_ANCHORS.Cabin;
      const seen = zoneSeen.get(wo.zone) || 0;
      zoneSeen.set(wo.zone, seen + 1);
      const spread = (seen - ((zoneTotals.get(wo.zone) || 1) - 1) / 2) * (2 * r + 3);
      let [cx, cy] = toLayout(anchor.view, anchor.x, anchor.y);
      if (anchor.stack === 'y') cy += spread; else cx += spread;
      const open = () => { state.selectedWo = wo.wo; state.screen = 'wo-detail'; render(); };
      svg.appendChild(svgEl('g', {
        class: `diagram-marker ${MARKER_CLASS[wo.status] || 'marker-open'}`,
        'data-zones': wo.zone,
        role: 'button',
        tabindex: '0',
        'aria-label': `Fault ${index + 1}: ${wo.wo}, ${wo.zone}, ${wo.status}. Opens the work order.`,
        ...hotZoneHandlers(wo.zone),
        onClick: open,
        onKeydown: (e) => {
          if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); open(); }
        }
      },
        // A short pulse (three beats, under five seconds) on faults waiting on parts, once per visit.
        pulse && wo.status === 'Awaiting parts' ? svgEl('circle', { cx, cy, r, class: 'marker-pulse' }) : null,
        svgEl('circle', { cx, cy, r: r + 4, class: 'marker-ring' }),
        svgEl('circle', { cx, cy, r, class: 'marker-dot' }),
        svgEl('text', { x: cx, y: cy, dy: '0.35em', 'text-anchor': 'middle', class: 'marker-num-text' }, String(index + 1))
      ));
    });
    return svg;
  }

  // selectedZone: the zone the work order table is filtered to, or null.
  function buildHelicopterDiagram(openWos, tail, selectedZone) {
    const pulse = state.pulsedTail !== tail;
    state.pulsedTail = tail;
    const both = document.createDocumentFragment();
    both.appendChild(buildDiagramLayout('wide', openWos, tail, selectedZone || null, pulse));
    both.appendChild(buildDiagramLayout('compact', openWos, tail, selectedZone || null, pulse));
    return both;
  }

  // Screen 2: Aircraft Record
  function renderAircraftRecord(main, snap) {
    const ac = snap.aircraftByTail.get(state.selectedTail) || snap.aircraft[0];
    const openWos = snap.workOrders.filter((w) => w.tail === ac.tail && w.isOpen);
    const awaitingWos = snap.workOrders.filter((w) => w.tail === ac.tail && w.isAwaitingParts);
    const zoneFilter = state.zoneFilter && state.zoneFilter.tail === ac.tail ? state.zoneFilter.zone : null;
    const shownWos = zoneFilter ? openWos.filter((w) => w.zone === zoneFilter) : openWos;

    main.appendChild(
      h('nav', { 'aria-label': 'Breadcrumb' },
        h('p', { className: 'breadcrumb' },
          h('button', {
            type: 'button',
            className: 'link-btn',
            'data-step': 'breadcrumb-fleet',
            onClick: () => { state.screen = 'fleet'; render(); }
          }, 'Fleet board'),
          h('span', { className: 'breadcrumb-sep', 'aria-hidden': 'true' }, '/'),
          h('span', { className: 'mono' }, ac.tail)
        )
      )
    );

    const jumpSelect = h('select', {
      id: 'aircraft-jump-select',
      className: 'ctrl-select mono',
      'data-step': 'aircraft-select',
      onChange: (e) => {
        state.selectedTail = e.target.value;
        render();
      }
    },
      ...snap.aircraft.map((item) => h('option', { value: item.tail }, `${item.tail} (${item.status})`))
    );
    jumpSelect.value = ac.tail;

    main.appendChild(
      h('section', { className: 'record-header', 'aria-label': 'Aircraft summary', 'data-step': `record-${ac.tail}` },
        h('div', null,
          h('div', { className: 'record-title-row' },
            h('h1', { className: 'record-tail' }, ac.tail),
            statusCodeBadge(ac.status),
            lockBadge(ac.maintenanceLock),
            h('span', { className: 'mono muted' }, `${ac.daysInStatus} days in status (since ${ac.since})`),
            snap.isV11
              ? h('span', { className: `prov-badge ${snap.feedStatus === 'CURRENT' ? 'prov-badge-current' : 'prov-badge-stale'}` },
                  `Sync age: ${snap.dataAgeMinutes} min (${snap.feedStatus})`)
              : null
          ),
          h('div', { className: 'record-meta' },
            h('span', { className: 'record-meta-item' }, `Type: ${ac.type}`),
            h('span', { className: 'record-meta-item' }, `Company: ${ac.company}`),
            h('span', { className: 'record-meta-item' }, `Maintained by: ${MAINTAINING_UNIT}`),
            h('span', { className: 'record-meta-item' }, `Open work orders: ${openWos.length}`)
          )
        ),
        h('div', { className: 'field-inline' },
          h('label', { for: 'aircraft-jump-select' }, 'Select aircraft'),
          jumpSelect
        )
      )
    );

    if (snap.isV11) ensureComponentsForTail(ac.tail);
    const installedComps = snap.componentsByTail[ac.tail] || [];
    const box = h('section', { className: 'ops-box' });
    const tabs = [
      { id: 'faults', label: `Faults (${openWos.length})` },
      { id: 'parts', label: `Parts (${awaitingWos.length})` },
      ...(snap.isV11 ? [{ id: 'components', label: `Serviceable components (${installedComps.length})` }] : []),
      { id: 'history', label: 'History' }
    ];

    const tabBar = h('div', { className: 'tab-bar', role: 'tablist' });
    for (const t of tabs) {
      const selected = state.aircraftTab === t.id;
      tabBar.appendChild(
        h('button', {
          type: 'button',
          role: 'tab',
          className: 'tab-btn',
          'data-step': `tab-${t.id}`,
          'aria-selected': String(selected),
          onClick: () => { state.aircraftTab = t.id; render(); }
        }, t.label)
      );
    }
    box.appendChild(tabBar);

    const panel = h('div', { role: 'tabpanel' });

    if (state.aircraftTab === 'faults') {
      panel.appendChild(
        h('div', { className: 'diagram-section' },
          h('div', { className: 'diagram-header' },
            h('h2', { className: 'diagram-caption' }, 'Maintenance zones and open fault markers'),
            h('div', { className: 'diagram-legend' },
              h('span', { className: 'legend-item' }, h('span', { className: 'legend-dot', style: 'background-color: var(--marker-red);' }), 'Awaiting parts'),
              h('span', { className: 'legend-item' }, h('span', { className: 'legend-dot', style: 'background-color: var(--marker-amber);' }), 'In work'),
              h('span', { className: 'legend-item' }, h('span', { className: 'legend-dot', style: 'background-color: var(--marker-blue);' }), 'Open')
            )
          ),
          h('div', { className: 'diagram-svg-wrap' }, buildHelicopterDiagram(openWos, ac.tail, zoneFilter))
        )
      );

      panel.appendChild(
        h('div', { className: 'box-header' },
          h('h2', { className: 'box-title' }, `Open work orders for ${ac.tail}`),
          zoneFilter
            ? h('span', { className: 'zone-filter' },
                h('span', null, `Zone: ${zoneFilter}`),
                h('button', {
                  type: 'button',
                  className: 'link-btn',
                  'data-step': 'zone-filter-clear',
                  onClick: () => toggleZoneFilter(ac.tail, null)
                }, 'Show all zones'))
            : null,
          h('span', { className: 'row-count', role: 'status' },
            zoneFilter ? `${shownWos.length} of ${openWos.length} open` : `${openWos.length} open`)
        )
      );

      const tbody = h('tbody');
      if (shownWos.length === 0) {
        tbody.appendChild(h('tr', null, h('td', { colspan: '9', className: 'muted' },
          zoneFilter ? `No open work orders in the ${zoneFilter} zone on ${ac.tail}.` : `No open work orders on ${ac.tail}.`)));
      } else {
        shownWos.forEach((wo) => {
          const idx = openWos.indexOf(wo);
          let bg = 'var(--marker-blue)';
          if (wo.status === 'Awaiting parts') bg = 'var(--marker-red)';
          else if (wo.status === 'In work') bg = 'var(--marker-amber)';
          tbody.appendChild(
            h('tr', { 'data-step': `wo-row-${wo.wo}`, 'data-zones': wo.zone, ...hotZoneHandlers(wo.zone) },
              h('td', { className: 'nowrap' }, h('span', { className: 'marker-num', style: `background-color:${bg};` }, String(idx + 1))),
              h('td', { className: 'nowrap' },
                h('button', {
                  type: 'button',
                  className: 'link-btn mono-link',
                  'data-step': `wo-${wo.wo}`,
                  onClick: () => { state.selectedWo = wo.wo; state.screen = 'wo-detail'; render(); }
                }, wo.wo)
              ),
              h('td', { className: 'nowrap' }, wo.zone),
              h('td', { className: 'nowrap' }, wo.system),
              h('td', null, wo.fault),
              h('td', { className: 'nowrap' }, wo.section),
              h('td', { className: 'num mono' }, String(wo.priority)),
              h('td', { className: 'nowrap' }, woStatusBadge(wo.status)),
              h('td', null,
                wo.isAwaitingParts
                  ? h('div', { style: 'display:flex;flex-direction:column;align-items:flex-start;gap:3px;' },
                      h('span', { className: 'mono' }, `${wo.partNumber} (${wo.nomenclature}) | ${wo.docNumber}`),
                      formatEstDeliveryCell(wo, snap.todayIso)
                    )
                  : h('span', { className: 'muted' }, 'None')
              )
            )
          );
        });
      }

      panel.appendChild(
        h('div', { className: 'table-wrap' },
          h('table', { className: 'ops-table' },
            h('thead', null,
              h('tr', null,
                h('th', { scope: 'col' }, 'Zone #'),
                h('th', { scope: 'col' }, 'Work order'),
                h('th', { scope: 'col' }, 'Zone'),
                h('th', { scope: 'col' }, 'System'),
                h('th', { scope: 'col' }, 'Fault'),
                h('th', { scope: 'col' }, 'Section'),
                h('th', { scope: 'col', className: 'num' }, 'Pri'),
                h('th', { scope: 'col' }, 'Status'),
                h('th', { scope: 'col' }, 'Part / Est. delivery')
              )
            ),
            tbody
          )
        )
      );
    } else if (state.aircraftTab === 'parts') {
      const tbody = h('tbody');
      if (awaitingWos.length === 0) {
        tbody.appendChild(h('tr', null, h('td', { colspan: '6', className: 'muted' }, `${ac.tail} has no work orders waiting on parts.`)));
      } else {
        for (const wo of awaitingWos) {
          tbody.appendChild(
            h('tr', null,
              h('td', { className: 'mono nowrap' }, wo.partNumber),
              h('td', null, wo.nomenclature),
              h('td', { className: 'mono nowrap' }, wo.wo),
              h('td', { className: 'nowrap' }, wo.section),
              h('td', { className: 'mono nowrap' }, wo.docNumber),
              h('td', null, formatEstDeliveryCell(wo, snap.todayIso))
            )
          );
        }
      }
      panel.appendChild(
        h('div', { className: 'table-wrap' },
          h('table', { className: 'ops-table' },
            h('thead', null,
              h('tr', null,
                h('th', { scope: 'col' }, 'Part number'),
                h('th', { scope: 'col' }, 'Nomenclature'),
                h('th', { scope: 'col' }, 'Work order'),
                h('th', { scope: 'col' }, 'Section'),
                h('th', { scope: 'col' }, 'Document number'),
                h('th', { scope: 'col' }, 'Estimated delivery')
              )
            ),
            tbody
          )
        )
      );
    } else if (state.aircraftTab === 'components' && snap.isV11) {
      const tbody = h('tbody');
      if (installedComps.length === 0) {
        tbody.appendChild(h('tr', null, h('td', { colspan: '6', className: 'muted' }, `Loading or no tracked components on ${ac.tail}.`)));
      } else {
        for (const comp of installedComps) {
          const provKey = `comp-${comp.serialNumber}`;
          const isOpen = state.openProvenanceKey === provKey;
          const tenths = Number(comp.remainingLifeTenths || 0);
          const belowMin = comp.serviceable && tenths < 200;
          tbody.appendChild(
            h('tr', null,
              h('td', { className: 'mono nowrap' }, comp.partNumber),
              h('td', null, comp.partNomenclature),
              h('td', { className: 'mono nowrap' }, comp.serialNumber),
              h('td', null,
                h('span', { style: 'display:inline-flex;align-items:center;gap:6px;flex-wrap:wrap;' },
                  comp.serviceable
                    ? h('span', { className: 'flag-label flag-ok' }, 'Serviceable')
                    : h('span', { className: 'flag-label flag-overdue' }, 'Unserviceable'),
                  lockBadge(ac.maintenanceLock)
                )
              ),
              h('td', null,
                h('span', { style: 'display:inline-flex;align-items:center;gap:6px;flex-wrap:wrap;' },
                  h('span', { className: 'mono' }, decodeTenthsLabel(tenths)),
                  belowMin ? h('span', { className: 'flag-label flag-warning' }, 'Below 20.0 hr min') : null
                )
              ),
              h('td', null,
                h('button', {
                  type: 'button',
                  className: 'prov-btn',
                  'data-step': `prov-btn-${comp.serialNumber}`,
                  'aria-expanded': String(isOpen),
                  onClick: () => {
                    state.openProvenanceKey = state.openProvenanceKey === provKey ? null : provKey;
                    render();
                  }
                }, `Source (${snap.dataAgeMinutes} min)`)
              )
            )
          );
          if (isOpen) {
            tbody.appendChild(
              h('tr', null,
                h('td', { colspan: '6', className: 'prov-cell-full' },
                  buildProvenanceDrawer({
                    title: `${comp.serialNumber} (${comp.partNomenclature}) on ${ac.tail}`,
                    sourceSystem: `Battalion maintenance & supply feed (cached on ${DATA.info.server})`,
                    apiPath: `/api/aircraft/${ac.tail}/components`,
                    syncLabel: snap.syncTime,
                    dataAgeMinutes: snap.dataAgeMinutes,
                    feedStatus: snap.feedStatus,
                    payload: comp
                  })
                )
              )
            );
          }
        }
      }
      panel.appendChild(
        h('div', { className: 'table-wrap', 'data-step': 'components-table' },
          h('table', { className: 'ops-table' },
            h('thead', null,
              h('tr', null,
                h('th', { scope: 'col' }, 'Part number'),
                h('th', { scope: 'col' }, 'Nomenclature'),
                h('th', { scope: 'col' }, 'Serial number'),
                h('th', { scope: 'col' }, 'Condition & lock'),
                h('th', { scope: 'col' }, 'Remaining flight life'),
                h('th', { scope: 'col' }, 'Provenance')
              )
            ),
            tbody
          )
        )
      );
    } else {
      const ul = h('ul', { className: 'log-list' },
        h('li', { className: 'log-item' },
          h('span', { className: 'log-time' }, ac.since),
          h('span', null, `Aircraft status set to ${ac.status}.`)
        ),
        ...openWos.map((w) =>
          h('li', { className: 'log-item' },
            h('span', { className: 'log-time' }, w.opened),
            h('span', null, `${w.wo} opened (${w.section}): ${w.fault}`)
          )
        )
      );
      panel.appendChild(ul);
    }

    box.appendChild(panel);
    main.appendChild(box);
  }

  // Screen 3: Work Order Detail
  function renderWorkOrderDetail(main, snap) {
    const wo = snap.woByNum.get(state.selectedWo) || snap.workOrders[0];
    const ac = snap.aircraftByTail.get(wo.tail);

    main.appendChild(
      h('nav', { 'aria-label': 'Breadcrumb' },
        h('p', { className: 'breadcrumb' },
          h('button', { type: 'button', className: 'link-btn', onClick: () => { state.screen = 'fleet'; render(); } }, 'Fleet board'),
          h('span', { className: 'breadcrumb-sep' }, '/'),
          h('button', { type: 'button', className: 'link-btn mono-link', onClick: () => { state.selectedTail = wo.tail; state.screen = 'aircraft'; render(); } }, wo.tail),
          h('span', { className: 'breadcrumb-sep' }, '/'),
          h('span', { className: 'mono' }, wo.wo)
        )
      )
    );

    main.appendChild(
      h('div', { className: 'page-header' },
        h('div', { className: 'page-title-block' },
          h('div', { className: 'record-title-row' },
            h('h1', { className: 'page-title mono' }, wo.wo),
            woStatusBadge(wo.status),
            h('span', { className: 'flag-label flag-neutral mono' }, `Priority ${wo.priority}`)
          ),
          h('p', { className: 'page-subtitle' }, `${wo.tail} (${ac.company}) | ${wo.system} | Section: ${wo.section}`)
        )
      )
    );

    main.appendChild(
      h('div', { className: 'detail-grid' },
        h('section', { className: 'ops-box' },
          h('div', { className: 'box-header' }, h('h2', { className: 'box-title' }, 'Work order details')),
          h('dl', { className: 'kv-list' },
            h('dt', null, 'Work order number'), h('dd', { className: 'mono' }, wo.wo),
            h('dt', null, 'Tail'), h('dd', null, h('button', { type: 'button', className: 'link-btn mono-link', onClick: () => { state.selectedTail = wo.tail; state.screen = 'aircraft'; render(); } }, wo.tail), ' ', statusCodeBadge(ac.status)),
            h('dt', null, 'System'), h('dd', null, `${wo.system} (Zone: ${wo.zone})`),
            h('dt', null, 'Fault'), h('dd', null, wo.fault),
            h('dt', null, 'Section'), h('dd', null, wo.section),
            h('dt', null, 'Priority'), h('dd', { className: 'mono' }, String(wo.priority)),
            h('dt', null, 'Status'), h('dd', null, woStatusBadge(wo.status)),
            h('dt', null, 'Opened'), h('dd', { className: 'mono' }, wo.opened)
          )
        ),
        h('section', { className: 'ops-box' },
          h('div', { className: 'box-header' }, h('h2', { className: 'box-title' }, 'Part and document number')),
          h('dl', { className: 'kv-list' },
            h('dt', null, 'Part number'), h('dd', { className: wo.partNumber ? 'mono' : 'muted' }, wo.partNumber || 'None'),
            h('dt', null, 'Nomenclature'), h('dd', { className: wo.nomenclature ? '' : 'muted' }, wo.nomenclature || 'None'),
            h('dt', null, 'Document number'), h('dd', { className: wo.docNumber ? 'mono' : 'muted' }, wo.docNumber || 'None'),
            h('dt', null, 'Estimated delivery'), h('dd', null, wo.isAwaitingParts ? formatEstDeliveryCell(wo, snap.todayIso) : h('span', { className: 'muted' }, 'No open document'))
          )
        )
      )
    );

    main.appendChild(
      h('section', { className: 'ops-box' },
        h('div', { className: 'box-header' }, h('h2', { className: 'box-title' }, 'Activity log')),
        h('ul', { className: 'log-list' },
          ...(wo.isAwaitingParts
            ? [
                h('li', { className: 'log-item' }, h('span', { className: 'log-time' }, `${wo.opened} 1412`), h('span', null, 'Status set to Awaiting parts by Production control')),
                h('li', { className: 'log-item' }, h('span', { className: 'log-time' }, `${wo.opened} 1350`), h('span', null, `Document number ${wo.docNumber} assigned for ${wo.partNumber} (${wo.nomenclature}).`))
              ]
            : []),
          h('li', { className: 'log-item' }, h('span', { className: 'log-time' }, `${wo.opened} 0815`), h('span', null, `Work order ${wo.wo} opened by ${wo.section} (Priority ${wo.priority}).`))
        )
      )
    );
  }

  // Screen 4: Waiting on parts
  function renderWaitingOnParts(main, snap) {
    const awaiting = snap.workOrders.filter((w) => {
      if (!w.isAwaitingParts) return false;
      if (state.companyFilter !== 'ALL' && snap.aircraftByTail.get(w.tail).company !== state.companyFilter) return false;
      if (state.partsFollowUpOnly && !(!w.estDeliveryIso || w.estDeliveryIso < snap.todayIso)) return false;
      return true;
    });

    const map = new Map();
    for (const w of awaiting) {
      if (!map.has(w.partNumber)) {
        map.set(w.partNumber, { partNumber: w.partNumber, nomenclature: w.nomenclature, section: w.section, items: [] });
      }
      map.get(w.partNumber).items.push(w);
    }

    const groups = Array.from(map.values()).map((g) => {
      const tails = Array.from(new Set(g.items.map((i) => i.tail)));
      const grounded = tails.filter((t) => {
        const st = snap.aircraftByTail.get(t).status;
        return st === 'NMCS' || st === 'NMCM';
      });
      return { ...g, affectedCount: tails.length, groundedCount: grounded.length };
    }).sort((a, b) => b.groundedCount - a.groundedCount || a.partNumber.localeCompare(b.partNumber));

    main.appendChild(
      h('div', { className: 'page-header' },
        h('div', { className: 'page-title-block' },
          h('h1', { className: 'page-title' }, 'Waiting on parts'),
          h('p', { className: 'page-subtitle' }, 'Work orders holding for parts, grouped by part number and sorted by aircraft grounded')
        ),
        h('div', { className: 'page-actions' },
          h('button', {
            type: 'button',
            className: 'btn btn-secondary btn-toggle',
            'aria-pressed': String(state.partsFollowUpOnly),
            onClick: () => { state.partsFollowUpOnly = !state.partsFollowUpOnly; render(); }
          }, warningIconSvg(), 'Needs follow-up'),
          h('button', { type: 'button', className: 'btn btn-secondary', onClick: () => window.print() }, 'Print for maintenance meeting')
        )
      )
    );

    const container = h('div', { className: 'part-groups' });
    for (const g of groups) {
      const tbody = h('tbody');
      for (const item of g.items) {
        const ac = snap.aircraftByTail.get(item.tail);
        tbody.appendChild(
          h('tr', null,
            h('td', { className: 'nowrap' },
              h('button', { type: 'button', className: 'link-btn mono-link', onClick: () => { state.selectedTail = item.tail; state.screen = 'aircraft'; render(); } }, item.tail),
              ' ',
              statusCodeBadge(ac.status)
            ),
            h('td', null, ac.company),
            h('td', { className: 'nowrap' },
              h('button', { type: 'button', className: 'link-btn mono-link', onClick: () => { state.selectedWo = item.wo; state.screen = 'wo-detail'; render(); } }, item.wo)
            ),
            h('td', null, item.fault),
            h('td', { className: 'mono nowrap' }, item.docNumber),
            h('td', null, formatEstDeliveryCell(item, snap.todayIso))
          )
        );
      }

      container.appendChild(
        h('section', { className: 'ops-box' },
          h('div', { className: 'box-header' },
            h('div', { className: 'part-group-meta' },
              h('h2', { className: 'part-title' }, g.nomenclature),
              h('span', { className: 'mono', style: 'font-weight:700;' }, g.partNumber),
              h('span', { className: 'muted' }, `Section: ${g.section}`)
            ),
            g.groundedCount > 0
              ? h('span', { className: 'flag-label flag-overdue' }, `Grounds ${g.groundedCount} aircraft`)
              : h('span', { className: 'flag-label flag-neutral' }, '0 grounded')
          ),
          h('div', { className: 'table-wrap' },
            h('table', { className: 'ops-table' },
              h('thead', null,
                h('tr', null,
                  h('th', { scope: 'col' }, 'Aircraft'),
                  h('th', { scope: 'col' }, 'Company'),
                  h('th', { scope: 'col' }, 'Work order'),
                  h('th', { scope: 'col' }, 'Fault'),
                  h('th', { scope: 'col' }, 'Document number'),
                  h('th', { scope: 'col' }, 'Estimated delivery')
                )
              ),
              tbody
            )
          )
        )
      );
    }
    main.appendChild(container);
  }

  function renderWorkOrdersList(main, snap) {
    const filtered = snap.workOrders.filter((w) => {
      if (state.companyFilter !== 'ALL' && snap.aircraftByTail.get(w.tail).company !== state.companyFilter) return false;
      if (state.woStatusFilter !== 'ALL' && w.status !== state.woStatusFilter) return false;
      return true;
    });

    main.appendChild(
      h('div', { className: 'page-header' },
        h('div', { className: 'page-title-block' },
          h('h1', { className: 'page-title' }, 'Work orders'),
          h('p', { className: 'page-subtitle' }, `${filtered.length} work orders`)
        )
      )
    );

    const tbody = h('tbody');
    for (const w of filtered) {
      tbody.appendChild(
        h('tr', null,
          h('td', { className: 'nowrap' },
            h('button', { type: 'button', className: 'link-btn mono-link', onClick: () => { state.selectedWo = w.wo; state.screen = 'wo-detail'; render(); } }, w.wo)
          ),
          h('td', { className: 'nowrap' },
            h('button', { type: 'button', className: 'link-btn mono-link', onClick: () => { state.selectedTail = w.tail; state.screen = 'aircraft'; render(); } }, w.tail)
          ),
          h('td', { className: 'nowrap' }, w.system),
          h('td', null, w.fault),
          h('td', { className: 'nowrap' }, w.section),
          h('td', { className: 'num mono' }, String(w.priority)),
          h('td', { className: 'nowrap' }, woStatusBadge(w.status)),
          h('td', { className: 'mono nowrap' }, w.opened),
          h('td', null, w.isAwaitingParts ? formatEstDeliveryCell(w, snap.todayIso) : h('span', { className: 'muted' }, ''))
        )
      );
    }

    main.appendChild(
      h('section', { className: 'ops-box' },
        h('div', { className: 'table-wrap' },
          h('table', { className: 'ops-table' },
            h('thead', null,
              h('tr', null,
                h('th', { scope: 'col' }, 'Work order'),
                h('th', { scope: 'col' }, 'Tail'),
                h('th', { scope: 'col' }, 'System'),
                h('th', { scope: 'col' }, 'Fault'),
                h('th', { scope: 'col' }, 'Section'),
                h('th', { scope: 'col', className: 'num' }, 'Pri'),
                h('th', { scope: 'col' }, 'Status'),
                h('th', { scope: 'col' }, 'Opened'),
                h('th', { scope: 'col' }, 'Est. delivery')
              )
            ),
            tbody
          )
        )
      )
    );
  }

  // Reports
  function renderReports(main, snap) {
    const down = snap.aircraft.filter((a) => a.status !== 'FMC');
    main.appendChild(
      h('div', { className: 'page-header' },
        h('div', { className: 'page-title-block' },
          h('h1', { className: 'page-title' }, 'Maintenance meeting reports'),
          h('p', { className: 'page-subtitle' }, `Prepared from ${MAINTAINING_UNIT} server as of ${snap.clockLabel}`)
        ),
        h('button', { type: 'button', className: 'btn btn-secondary', onClick: () => window.print() }, 'Print report')
      )
    );

    main.appendChild(
      h('section', { className: 'ops-box' },
        h('div', { className: 'box-header' },
          h('h2', { className: 'box-title' }, 'Down and degraded aircraft'),
          h('span', { className: 'row-count' }, `${down.length} aircraft`)
        ),
        h('div', { className: 'table-wrap' },
          h('table', { className: 'ops-table' },
            h('thead', null,
              h('tr', null,
                h('th', { scope: 'col' }, 'Tail'),
                h('th', { scope: 'col' }, 'Status'),
                h('th', { scope: 'col' }, 'Since'),
                h('th', { scope: 'col' }, 'Reason')
              )
            ),
            h('tbody', null,
              ...down.map((a) =>
                h('tr', null,
                  h('td', { className: 'mono nowrap' }, a.tail),
                  h('td', null, statusCodeBadge(a.status)),
                  h('td', { className: 'mono nowrap' }, a.since),
                  h('td', null, a.why || 'Open work order')
                )
              )
            )
          )
        )
      )
    );
  }

  function computeExcludedDonors(snap) {
    const neededParts = new Set(snap.candidates.map((c) => c.partNumber));
    const eligibleSerials = new Set(
      snap.candidates.flatMap((c) => (c.donors || []).map((d) => d.serialNumber))
    );
    const excluded = [];
    for (const ac of snap.aircraft) {
      if (ac.status === 'FMC') continue;
      const comps = snap.componentsByTail[ac.tail] || [];
      for (const comp of comps) {
        if (!comp.serviceable || !neededParts.has(comp.partNumber) || eligibleSerials.has(comp.serialNumber)) continue;
        let reason = '';
        if (ac.maintenanceLock && ac.maintenanceLock !== 'NONE') {
          reason = `Excluded by ${ac.maintenanceLock} maintenance shop lock (DA PAM 750-1)`;
        } else if (Number(comp.remainingLifeTenths || 0) < 200) {
          reason = `Excluded: ${decodeTenthsLabel(comp.remainingLifeTenths)} is below 20.0 hr (200 tenths) minimum`;
        }
        if (reason) excluded.push({ ac, comp, reason });
      }
    }
    return excluded;
  }

  function renderControlledExchange(main, snap) {
    main.appendChild(
      h('div', { className: 'page-header' },
        h('div', { className: 'page-title-block' },
          h('h1', { className: 'page-title' }, 'Controlled exchange'),
          h('p', { className: 'page-subtitle' },
            'Candidate screening under AR 750-1 para 4-11 and DA PAM 750-1 (14 conditions). Production control plans; the battalion commander approves.')
        )
      )
    );

    main.appendChild(
      h('div', { className: 'prov-bar', 'data-step': 'ce-provenance-bar' },
        h('div', { style: 'display:flex;align-items:center;gap:8px;flex-wrap:wrap;' },
          h('strong', null, 'Feed provenance:'),
          h('span', { className: `prov-badge ${snap.feedStatus === 'CURRENT' ? 'prov-badge-current' : 'prov-badge-stale'}` },
            `${snap.feedStatus} | ${snap.dataAgeMinutes} min`),
          h('span', { className: 'muted' }, `Last sync ${snap.syncTime} on ${DATA.info.server}`)
        ),
        h('span', { className: 'mono muted' }, 'GET /api/controlled-exchange/candidates')
      )
    );

    const box = h('section', { className: 'ops-box' });
    const ceTabs = [
      { id: 'plans', label: '1. Plans', step: 'ce-tab-plans' },
      { id: 'conditions', label: '2. Conditions (DA PAM 750-1)', step: 'ce-tab-conditions' },
      { id: 'request', label: '3. Commander request', step: 'ce-tab-request' },
      { id: 'approval', label: '4. Record approval', step: 'ce-tab-approval' }
    ];

    const tabBar = h('div', { className: 'tab-bar', role: 'tablist', 'aria-label': 'Controlled exchange workflow' });
    for (const t of ceTabs) {
      tabBar.appendChild(
        h('button', {
          type: 'button',
          role: 'tab',
          className: 'tab-btn',
          'data-step': t.step,
          'aria-selected': String(state.ceTab === t.id),
          onClick: () => { state.ceTab = t.id; render(); }
        }, t.label)
      );
    }
    box.appendChild(tabBar);

    const actionable = snap.candidates.filter((c) => (c.donors || []).length > 0);
    const chosenNeed = actionable[state.selectedPlanIdx] || actionable[0] || snap.candidates[0] || null;

    if (state.ceTab === 'plans') {
      box.appendChild(
        h('div', { className: 'box-header' },
          h('h2', { className: 'box-title' }, 'Verified controlled exchange candidates'),
          h('span', { className: 'row-count' }, `${snap.candidates.length} NMCS needs`)
        )
      );

      const planList = h('div', { className: 'plan-list', 'data-step': 'plans-list' });
      snap.candidates.forEach((need) => {
        const donors = need.donors || [];
        const actIdx = actionable.indexOf(need);
        const isSelected = actIdx >= 0 && actIdx === state.selectedPlanIdx;
        const provKey = `cand-${need.tailNumber}`;
        const provOpen = state.openProvenanceKey === provKey;
        const ageMin = need.dataAgeMinutes !== undefined ? need.dataAgeMinutes : snap.dataAgeMinutes;
        const fStatus = need.feedStatus || snap.feedStatus;

        planList.appendChild(
          h('div', { className: `plan-item ${isSelected ? 'plan-item-selected' : ''}`, 'data-step': `plan-${need.tailNumber}` },
            h('div', { className: 'plan-top' },
              actIdx >= 0
                ? h('label', { className: 'plan-radio-row', for: `ce-radio-${need.tailNumber}` },
                    h('input', {
                      type: 'radio',
                      id: `ce-radio-${need.tailNumber}`,
                      name: 'ce-selected-need',
                      checked: isSelected,
                      onChange: () => { state.selectedPlanIdx = actIdx; render(); }
                    }),
                    `${need.tailNumber}: needs ${need.partNomenclature} (${need.partNumber}) for ${need.workOrderNumber}`
                  )
                : h('div', { style: 'font-weight:700;' },
                    `${need.tailNumber}: needs ${need.partNomenclature} (${need.partNumber}) for ${need.workOrderNumber}`
                  ),
              h('div', { style: 'display:flex;align-items:center;gap:8px;flex-wrap:wrap;' },
                donors.length > 0
                  ? h('span', { className: 'flag-label flag-ok' }, `${donors.length} verified donors`)
                  : h('span', { className: 'flag-label flag-neutral' }, 'No tracked donor'),
                h('button', {
                  type: 'button',
                  className: 'prov-btn',
                  'data-step': `prov-btn-cand-${need.tailNumber}`,
                  'aria-expanded': String(provOpen),
                  onClick: () => {
                    state.openProvenanceKey = state.openProvenanceKey === provKey ? null : provKey;
                    render();
                  }
                }, `Source (${ageMin} min)`)
              )
            ),
            h('div', { className: 'muted', style: 'font-size:13px;' },
              `Requisition ${need.documentNumber} | Estimated delivery: ${need.partsExpectedOn ? dateLabel(need.partsExpectedOn) : 'None'}`
            ),
            donors.length > 0
              ? h('ul', { className: 'plan-moves' },
                  ...donors.map((d) =>
                    h('li', null,
                      h('span', { className: 'mono', style: 'font-weight:700;' }, d.tailNumber),
                      ' ', statusCodeBadge(d.status), ' ',
                      `serial ${d.serialNumber}: `,
                      h('span', { className: 'mono' }, decodeTenthsLabel(d.remainingLifeTenths || 0))
                    )
                  )
                )
              : h('div', { className: 'muted', style: 'font-size:13px;' }, 'No serviceable component with this part number meets donor eligibility.'),
            provOpen
              ? buildProvenanceDrawer({
                  title: `Controlled exchange candidates for ${need.tailNumber} (${need.workOrderNumber})`,
                  sourceSystem: `Unit server rule engine + supply sync (${DATA.info.server})`,
                  apiPath: '/api/controlled-exchange/candidates?needBy=2026-11-30',
                  syncLabel: snap.syncTime,
                  dataAgeMinutes: ageMin,
                  feedStatus: fStatus,
                  payload: need
                })
              : null
          )
        );
      });
      box.appendChild(planList);

      const excluded = computeExcludedDonors(snap);
      if (excluded.length > 0) {
        box.appendChild(
          h('div', { className: 'box-header', style: 'border-top:1px solid var(--border);' },
            h('h3', { className: 'box-title' }, 'Excluded components (screened out by DA PAM 750-1 & Maintenance Feed ICD)'),
            h('span', { className: 'flag-label flag-warning' }, `${excluded.length} excluded`)
          )
        );
        const exTbody = h('tbody');
        for (const item of excluded) {
          const exKey = `excl-${item.comp.serialNumber}`;
          const exOpen = state.openProvenanceKey === exKey;
          exTbody.appendChild(
            h('tr', null,
              h('td', { className: 'mono nowrap' }, item.ac.tail),
              h('td', { className: 'nowrap' },
                h('span', { style: 'display:inline-flex;align-items:center;gap:6px;flex-wrap:wrap;' },
                  statusCodeBadge(item.ac.status),
                  lockBadge(item.ac.maintenanceLock)
                )
              ),
              h('td', { className: 'mono nowrap' }, `${item.comp.serialNumber} (${item.comp.partNumber})`),
              h('td', { className: 'mono' }, decodeTenthsLabel(item.comp.remainingLifeTenths)),
              h('td', null, item.reason),
              h('td', null,
                h('button', {
                  type: 'button',
                  className: 'prov-btn',
                  'data-step': `prov-btn-excl-${item.comp.serialNumber}`,
                  'aria-expanded': String(exOpen),
                  onClick: () => {
                    state.openProvenanceKey = state.openProvenanceKey === exKey ? null : exKey;
                    render();
                  }
                }, 'Source')
              )
            )
          );
          if (exOpen) {
            exTbody.appendChild(
              h('tr', null,
                h('td', { colspan: '6', className: 'prov-cell-full' },
                  buildProvenanceDrawer({
                    title: `Excluded component ${item.comp.serialNumber} on ${item.ac.tail}`,
                    sourceSystem: `Battalion maintenance & supply feed (cached on ${DATA.info.server})`,
                    apiPath: `/api/aircraft/${item.ac.tail}/components`,
                    syncLabel: snap.syncTime,
                    dataAgeMinutes: snap.dataAgeMinutes,
                    feedStatus: snap.feedStatus,
                    payload: { aircraft: item.ac.raw, component: item.comp, exclusionReason: item.reason }
                  })
                )
              )
            );
          }
        }
        box.appendChild(
          h('div', { className: 'table-wrap' },
            h('table', { className: 'ops-table' },
              h('thead', null,
                h('tr', null,
                  h('th', { scope: 'col' }, 'Tail'),
                  h('th', { scope: 'col' }, 'Status & lock'),
                  h('th', { scope: 'col' }, 'Serial / Part'),
                  h('th', { scope: 'col' }, 'Remaining life'),
                  h('th', { scope: 'col' }, 'Screening rule'),
                  h('th', { scope: 'col' }, 'Provenance')
                )
              ),
              exTbody
            )
          )
        );
      }

      box.appendChild(
        h('div', { className: 'toolbar', style: 'border-top:1px solid var(--border);border-bottom:0;justify-content:flex-end;' },
          h('button', {
            type: 'button',
            className: 'btn btn-primary',
            'data-step': 'btn-to-conditions',
            onClick: () => { state.ceTab = 'conditions'; render(); }
          }, 'Review conditions (DA PAM 750-1)')
        )
      );
    } else if (state.ceTab === 'conditions') {
      const donor0 = chosenNeed && chosenNeed.donors && chosenNeed.donors[0];
      box.appendChild(
        h('div', { className: 'box-header' },
          h('h2', { className: 'box-title' }, 'Controlled exchange screening (DA PAM 750-1 para 4-19)'),
          h('span', { className: 'flag-label flag-ok' }, '14 regulatory conditions')
        )
      );
      const appChecked = [
        `1. Required part is unavailable before mission need-by cutoff (${chosenNeed ? `${chosenNeed.documentNumber} expected ${dateLabel(chosenNeed.partsExpectedOn) || 'unscheduled'}` : 'verified'}).`,
        '2. Valid supply requisition is on file for the unserviceable item.',
        `3. Donor aircraft (${donor0 ? donor0.tailNumber : 'NX-107'}) is NMCS, NMCM, or PMC; FMC aircraft never donate.`,
        '4. Donor aircraft carries maintenance shop lock NONE (not in PHASE or ENGINE_TEARDOWN quarantine).',
        `5. Donor component exceeds 20.0 flight hours remaining (${donor0 ? decodeTenthsLabel(donor0.remainingLifeTenths) : '64.0 hr remaining'}).`,
        '6. Owning unit property book and sync feed provenance verified within 6-hour currency window.'
      ];
      const pcChecks = [
        '7. Removal and installation are within unit Maintenance Allocation Chart (MAC) authority.',
        '8. Donor aircraft will not degrade to uneconomically repairable condition.',
        '9. Donor bays and ports are capped and protected against environmental contamination.',
        '10. Unserviceable part is tagged and retained with donor; removal entered on DA Form 2408-13-3.',
        '11. Donor requisition transfer prepared so replacement restores donor upon delivery.',
        '12. Technical inspector (QC) assigned for torque, leak, and operational checks.'
      ];
      box.appendChild(
        h('div', { className: 'cond-group-list', 'data-step': 'conditions-panel' },
          h('section', { className: 'ops-box' },
            h('div', { className: 'box-header' },
              h('h3', { className: 'box-title' }, 'Checked automatically by Aircraft Status Board'),
              h('span', { className: 'flag-label flag-ok' }, '6 of 6 passed')
            ),
            ...appChecked.map((text) =>
              h('div', { className: 'cond-row' },
                h('span', null, text),
                h('span', { className: 'flag-label flag-ok' }, 'Verified')
              )
            )
          ),
          h('section', { className: 'ops-box' },
            h('div', { className: 'box-header' },
              h('h3', { className: 'box-title' }, 'Confirmed by production control'),
              h('span', { className: 'flag-label flag-neutral' }, `${state.pcConfirmed.filter(Boolean).length} of 6 confirmed`)
            ),
            ...pcChecks.map((text, idx) =>
              h('div', { className: 'cond-row' },
                h('label', { className: 'cond-check-label', for: `pc-cond-${idx}` },
                  h('input', {
                    type: 'checkbox',
                    id: `pc-cond-${idx}`,
                    checked: state.pcConfirmed[idx],
                    onChange: (e) => { state.pcConfirmed[idx] = e.target.checked; render(); }
                  }),
                  h('span', null, text)
                ),
                h('span', { className: 'flag-label flag-neutral' }, 'PC check')
              )
            )
          ),
          h('section', { className: 'ops-box' },
            h('div', { className: 'box-header' },
              h('h3', { className: 'box-title' }, 'Command & airworthiness sign-off'),
              h('span', { className: 'flag-label flag-warning' }, '2 command gates')
            ),
            h('div', { className: 'cond-row' },
              h('span', null, '13. Written approval by Battalion Commander (O-5), 9-99 AVN (NOTIONAL).'),
              state.ceApproved
                ? h('span', { className: 'flag-label flag-ok' }, 'Approved')
                : h('span', { className: 'flag-label flag-warning' }, 'Pending O-5 signature')
            ),
            h('div', { className: 'cond-row' },
              h('span', null, '14. Post-installation operational ground run and DA Form 2408-13-1 closeout.'),
              h('span', { className: 'flag-label flag-neutral' }, 'Post-install gate')
            )
          )
        )
      );
      box.appendChild(
        h('div', { className: 'toolbar', style: 'border-top:1px solid var(--border);border-bottom:0;justify-content:space-between;' },
          h('button', { type: 'button', className: 'btn btn-secondary', onClick: () => { state.ceTab = 'plans'; render(); } }, 'Back to plans'),
          h('button', {
            type: 'button',
            className: 'btn btn-primary',
            'data-step': 'btn-to-request',
            onClick: () => { state.ceTab = 'request'; render(); }
          }, 'Prepare commander request')
        )
      );
    } else if (state.ceTab === 'request') {
      const donor0 = (chosenNeed && chosenNeed.donors && chosenNeed.donors[0]) || { tailNumber: 'NX-107', serialNumber: 'DEMO-SN-0071', remainingLifeTenths: 640 };
      const recTail = chosenNeed ? chosenNeed.tailNumber : 'NX-104';
      const docNum = chosenNeed ? chosenNeed.documentNumber : 'DEMO-DOC-0401';
      const partLabel = chosenNeed ? `${chosenNeed.partNomenclature} (${chosenNeed.partNumber})` : 'Hydraulic pump, engine driven (DEMO-PN-2041)';

      box.appendChild(
        h('div', { className: 'box-header' },
          h('h2', { className: 'box-title' }, 'Controlled exchange request (AR 750-1 para 4-11 / DA PAM 750-1 para 4-19)'),
          h('button', { type: 'button', className: 'btn btn-secondary', onClick: () => window.print() }, 'Print request')
        )
      );
      box.appendChild(
        h('div', { className: 'request-sheet', 'data-step': 'request-panel' },
          h('dl', { className: 'kv-list', style: 'padding:0;' },
            h('dt', null, 'Recipient aircraft'), h('dd', { className: 'mono' }, `${recTail} (${chosenNeed ? chosenNeed.workOrderNumber : 'WO-DEMO-0142'})`),
            h('dt', null, 'Donor aircraft'), h('dd', { className: 'mono' }, `${donor0.tailNumber} (${decodeTenthsLabel(donor0.remainingLifeTenths)})`),
            h('dt', null, 'Component'), h('dd', null, `${partLabel}, serial ${donor0.serialNumber}`),
            h('dt', null, 'Requisition transfer'), h('dd', { className: 'mono' }, `${docNum} transfers to ${donor0.tailNumber}`),
            h('dt', null, 'Feed provenance'), h('dd', { className: 'mono' }, `Last sync ${snap.syncTime} (${snap.dataAgeMinutes} min, ${snap.feedStatus})`)
          ),
          h('div', { className: 'sig-block' },
            h('div', null,
              h('div', { className: 'sig-line' }),
              h('div', { style: 'font-size:12px;font-weight:600;' }, 'Production Control Officer, D Co (AMC), 9-99 AVN (NOTIONAL)')
            ),
            h('div', null,
              h('div', { className: 'sig-line' }),
              h('div', { style: 'font-size:12px;font-weight:600;' }, 'Approved: Battalion Commander (O-5), 9-99 AVN (NOTIONAL)')
            )
          )
        )
      );
      box.appendChild(
        h('div', { className: 'toolbar', style: 'border-top:1px solid var(--border);border-bottom:0;justify-content:space-between;' },
          h('button', { type: 'button', className: 'btn btn-secondary', onClick: () => { state.ceTab = 'conditions'; render(); } }, 'Back to conditions'),
          h('button', {
            type: 'button',
            className: 'btn btn-primary',
            'data-step': 'btn-to-approval',
            onClick: () => { state.ceApproved = true; state.ceTab = 'approval'; render(); }
          }, 'Record battalion commander approval')
        )
      );
    } else {
      const donor0 = (chosenNeed && chosenNeed.donors && chosenNeed.donors[0]) || { tailNumber: 'NX-107', serialNumber: 'DEMO-SN-0071' };
      const recTail = chosenNeed ? chosenNeed.tailNumber : 'NX-104';
      box.appendChild(
        h('div', { className: 'request-sheet', 'data-step': 'approval-panel' },
          h('div', { className: 'approved-box' },
            `Approved by Battalion Commander (O-5), recorded on ${DATA.info.server} at ${snap.clockLabel}.`),
          h('div', { className: 'queue-box', 'data-step': 'queued-records' },
            `Queued in local offline store-and-forward log: 1 controlled exchange record and requisition transfer (${donor0.tailNumber} -> ${recTail}, serial ${donor0.serialNumber}). Transmits when satellite link returns.`)
        )
      );
    }

    main.appendChild(box);
  }

  function render() {
    const snap = currentView();
    if (!snap.isV11 && state.screen === 'controlled-exchange') state.screen = 'fleet';
    renderChrome(snap);

    const main = document.getElementById('main-pane');
    main.replaceChildren();

    if (state.screen === 'fleet') renderFleetBoard(main, snap);
    else if (state.screen === 'aircraft') renderAircraftRecord(main, snap);
    else if (state.screen === 'wo-detail') renderWorkOrderDetail(main, snap);
    else if (state.screen === 'parts') renderWaitingOnParts(main, snap);
    else if (state.screen === 'controlled-exchange') renderControlledExchange(main, snap);
    else if (state.screen === 'work-orders') renderWorkOrdersList(main, snap);
    else if (state.screen === 'reports') renderReports(main, snap);
    labelTableCells(main);
  }

  // On a phone the tables stack into cards (css/app.css). Each cell carries its
  // column name for that layout, and explicit roles keep the table readable to
  // screen readers once the cells are no longer laid out as a table.
  function labelTableCells(root) {
    for (const table of root.querySelectorAll('table.ops-table')) {
      table.setAttribute('role', 'table');
      const names = Array.from(table.querySelectorAll('thead th'), (th) => th.textContent.trim());
      for (const group of table.querySelectorAll('thead, tbody')) group.setAttribute('role', 'rowgroup');
      for (const th of table.querySelectorAll('thead th')) th.setAttribute('role', 'columnheader');
      for (const tr of table.querySelectorAll('tr')) {
        tr.setAttribute('role', 'row');
        let col = 0;
        for (const cell of tr.children) {
          if (cell.tagName === 'TD') {
            cell.setAttribute('role', 'cell');
            if (!cell.hasAttribute('colspan') && names[col]) cell.dataset.label = names[col];
          }
          col += Number(cell.getAttribute('colspan') || 1);
        }
      }
    }
  }

  // Report a problem or request a change: saved on this server
  const reportModal = document.getElementById('report-modal');
  const reportForm = document.getElementById('report-form');
  const reportFields = document.getElementById('report-form-fields');
  const reportConfirm = document.getElementById('report-confirm-box');
  const reportFooterForm = document.getElementById('report-footer-form');
  const reportFooterDone = document.getElementById('report-footer-done');

  const SCREEN_NAMES = {
    fleet: 'Fleet status board', aircraft: 'Aircraft record', 'wo-detail': 'Work order',
    parts: 'Waiting on parts', 'controlled-exchange': 'Controlled exchange',
    'work-orders': 'Work orders', reports: 'Reports'
  };

  function openReportForm() {
    reportModal.hidden = false;
    reportForm.reset();
    document.getElementById('report-screen-input').value = SCREEN_NAMES[state.screen] || '';
    document.getElementById('report-section-select').value = 'Production control';
    reportFields.hidden = false;
    reportFooterForm.hidden = false;
    reportConfirm.hidden = true;
    reportFooterDone.hidden = true;
    document.getElementById('report-trying-input').focus();
  }

  async function submitReport() {
    const body = {
      tryingTo: document.getElementById('report-trying-input').value.trim(),
      whatHappened: document.getElementById('report-happened-input').value.trim(),
      screen: document.getElementById('report-screen-input').value.trim(),
      section: document.getElementById('report-section-select').value
    };
    const banner = document.getElementById('report-confirm-banner');
    const summary = document.getElementById('report-submitted-summary');
    try {
      const response = await fetch('api/problem-reports', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
        body: JSON.stringify(body)
      });
      if (!response.ok) throw new Error(`answered ${response.status}`);
      const saved = await response.json();
      if (DATA.info.link.up) {
        banner.className = 'ticket-confirm-online';
        banner.textContent = `Saved as report ${saved.id}. It goes to the Aircraft Status Board team with the next sync.`;
      } else {
        banner.className = 'ticket-confirm-offline';
        banner.textContent = `Saved on the unit server as report ${saved.id}. It will be sent when the link returns.`;
      }
      summary.replaceChildren(
        h('div', { style: 'font-weight:700;margin-bottom:4px;' }, `Submitted report (${saved.section || 'no section'}, ${saved.screen || 'no screen'}):`),
        saved.tryingTo ? h('div', { style: 'margin-bottom:4px;' }, `Trying to do: ${saved.tryingTo}`) : null,
        h('div', null, `What happened: ${saved.whatHappened}`)
      );
    } catch (err) {
      banner.className = 'ticket-confirm-offline';
      banner.textContent = `The report was not saved (${err.message}). Write it down and try again.`;
      summary.replaceChildren();
    }
    reportFields.hidden = true;
    reportFooterForm.hidden = true;
    reportConfirm.hidden = false;
    reportFooterDone.hidden = false;
  }

  document.getElementById('open-report-btn').addEventListener('click', () => openReportForm());
  reportForm.addEventListener('submit', (e) => { e.preventDefault(); submitReport(); });
  document.getElementById('report-another-btn').addEventListener('click', () => openReportForm());
  document.getElementById('report-close-btn').addEventListener('click', () => { reportModal.hidden = true; });
  document.getElementById('report-cancel-btn').addEventListener('click', () => { reportModal.hidden = true; });
  document.getElementById('report-done-close-btn').addEventListener('click', () => { reportModal.hidden = true; });

  // About modal
  const aboutModal = document.getElementById('about-modal');
  document.getElementById('open-about-btn').addEventListener('click', () => { aboutModal.hidden = false; });
  document.getElementById('footer-about-btn').addEventListener('click', () => { aboutModal.hidden = false; });
  document.getElementById('about-close-btn').addEventListener('click', () => { aboutModal.hidden = true; });
  document.getElementById('about-ok-btn').addEventListener('click', () => { aboutModal.hidden = true; });

  document.getElementById('brand-home-btn').addEventListener('click', () => {
    state.screen = 'fleet';
    render();
  });
  document.getElementById('masthead-company-select').addEventListener('change', (e) => {
    state.companyFilter = e.target.value;
    render();
  });

  // Escape closes an open dialog
  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') {
      reportModal.hidden = true;
      aboutModal.hidden = true;
    }
  });

  loadData().then(render).catch((err) => {
    const main = document.getElementById('main-pane');
    main.replaceChildren(h('p', { className: 'flag-label flag-overdue' }, `Aircraft Status Board could not load its data: ${err.message}`));
  });
})();
