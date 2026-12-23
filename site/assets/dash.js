// A small stand-in for the page runtime: loads the data files, works out declared
// calculations, and (re)draws every [data-draw] element when data or width changes.
// The page scripts call the same few functions: dash.data, dash.calc, dash.draw, dash.colors.
window.dash = (function () {
  const SOURCES = {
    statement: 'data/statement.json',
    programs: 'data/programs.json',
    program_detail: 'data/program_detail.json',
    walk: 'data/walk.json',
    growth: 'data/growth.json',
    reserves: 'data/reserves.json',
    latest: 'data/latest.json',
    other_revenue: 'data/other_revenue.json',
    parking: 'data/parking.json',
    links: 'data/links.json',
    moves: 'data/moves.json',
    positions: 'data/positions.json',
    staffing: 'data/staffing.json',
    surplus_by_funding: 'data/surplus_by_funding.json',
    organization: 'data/organization.json',
    functions: 'data/functions.json',
    labels: 'data/labels.json',
    notes: 'data/notes.json',
  };
  const state = {};
  const calcs = {};
  const calcCache = {};
  const draws = new Map();

  for (const id of Object.keys(SOURCES)) state[id] = { status: 'loading', data: [] };

  function data(id) {
    if (state[id]) return state[id];
    const spec = calcs[id];
    if (!spec) return { status: 'missing', data: [] };
    if (calcCache[id]) return calcCache[id];
    const inputs = spec.inputs.map(data);
    if (inputs.some((i) => i.status === 'error')) return { status: 'error', data: null };
    if (inputs.some((i) => i.status !== 'ok')) return { status: 'loading', data: null };
    calcCache[id] = { status: 'ok', data: spec.fn(...inputs.map((i) => i.data)) };
    return calcCache[id];
  }

  function run(name) {
    const fn = draws.get(name);
    if (!fn) return;
    document.querySelectorAll('[data-draw="' + name + '"]').forEach((el) => {
      try { fn(el); } catch (e) { console.error('draw ' + name, e); }
    });
  }
  const runAll = () => draws.forEach((_, name) => run(name));

  Promise.all(Object.entries(SOURCES).map(([id, url]) =>
    fetch(url).then((r) => {
      if (!r.ok) throw new Error(url + ': ' + r.status);
      return r.json();
    }).then((j) => { state[id] = { status: 'ok', data: j.rows, meta: j.meta }; })
      .catch((e) => { console.error(e); state[id] = { status: 'error', data: [], message: String(e) }; })
  )).then(() => {
    Object.keys(calcCache).forEach((k) => delete calcCache[k]);
    document.querySelectorAll('.dash-skeleton').forEach((el) => el.classList.remove('dash-skeleton'));
    runAll();
    if (location.hash) document.querySelector(location.hash)?.scrollIntoView();
  });

  let lastW = window.innerWidth, t;
  window.addEventListener('resize', () => {
    clearTimeout(t);
    t = setTimeout(() => { if (window.innerWidth !== lastW) { lastW = window.innerWidth; runAll(); } }, 150);
  });

  return {
    colors: ['var(--series-1)', 'var(--series-2)'],
    data,
    calc(id, spec) { calcs[id] = spec; },
    draw(name, fn) {
      if (fn) { draws.set(name, fn); if (document.readyState !== 'loading') run(name); }
      else run(name);
    },
  };
})();
