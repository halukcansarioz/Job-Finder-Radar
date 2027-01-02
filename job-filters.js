// Gelişmiş filtreler, favoriler ve gizlenen ilanlar.
(function (root) {
  const KEY = 'is_bulucu_filters_v1';
  const BASE_IDS = ['filterSearch', 'filterCategory', 'filterStatus', 'filterSort'];
  const CITIES = ['İstanbul', 'Ankara', 'Kocaeli', 'İzmir', 'Bursa', 'Eskişehir', 'Kayseri', 'Sakarya', 'Manisa', 'Konya', 'Antalya', 'Düzce'];
  const EMPTY = { city: '', company: '', level: '', mode: '', days: '', view: '' };
  const PAGE = 30;

  const lower = v => String(v ?? '').toLocaleLowerCase('tr-TR');
  const text = job => lower(`${job.title} ${job.summary} ${job.location}`);

  function level(job) {
    const t = lower(job.title);
    if (/(^|[^a-zçğıöşü])(staj|stajyer)|intern(ship)?\b/.test(t)) return 'staj';
    if (/yeni mezun|aday mühendis|junior|\bjr\b|graduate/.test(t)) return 'yeni';
    if (/kıdemli|senior|\bsr\b|\blead\b|müdür|yönetici|manager|principal/.test(t)) return 'kidemli';
    if (/teknisyen|tekniker|technician|operatör/.test(t)) return 'teknisyen';
    return 'diger';
  }

  function workMode(job) {
    const t = text(job);
    if (/hibrit|hybrid/.test(t)) return 'hibrit';
    if (job.category === 'remote' || /remote|uzaktan/.test(t)) return 'uzaktan';
    return 'belirsiz';
  }

  function filterJobs(jobs, filters, marks, today = new Date()) {
    const f = { ...EMPTY, ...filters };
    const favorites = new Set(marks?.favorites || []);
    const hidden = new Set(marks?.hidden || []);
    const oldest = f.days ? new Date(today.getTime() - Number(f.days) * 86400000).toISOString().slice(0, 10) : '';
    return jobs.filter(job => {
      if (f.view === 'hidden') { if (!hidden.has(job.id)) return false; }
      else if (hidden.has(job.id)) return false;
      if (f.view === 'favorites' && !favorites.has(job.id)) return false;
      if (f.city && !lower(job.location).includes(lower(f.city))) return false;
      if (f.company && job.company !== f.company) return false;
      if (f.level && level(job) !== f.level) return false;
      if (f.mode && workMode(job) !== f.mode) return false;
      return !oldest || String(job.date || '') >= oldest;
    });
  }

  const api = { level, workMode, filterJobs };
  if (typeof module !== 'undefined' && module.exports) { module.exports = api; return; }
  root.JobFilters = api;

  let store = { favorites: [], hidden: [], };
  try { store = { ...store, ...JSON.parse(localStorage.getItem(KEY)) }; } catch (_) {}
  let filters = { ...EMPTY };
  let limit = PAGE;
  let rerender = () => {};

  const $ = id => document.getElementById(id);
  const persist = () => { try { localStorage.setItem(KEY, JSON.stringify(store)); } catch (_) {} };
  const option = (value, label) => Object.assign(document.createElement('option'), { value, textContent: label });
  const refresh = () => { limit = PAGE; rerender(); };

  api.apply = jobs => {
    const select = $('jfCompany');
    if (select) {
      const names = [...new Set(jobs.map(j => j.company).filter(Boolean))].sort((a, b) => a.localeCompare(b, 'tr'));
      if (filters.company && !names.includes(filters.company)) names.push(filters.company);
      select.replaceChildren(option('', 'Tüm şirketler'), ...names.map(n => option(n, n)));
      select.value = filters.company;
    }
    return filterJobs(jobs, filters, store);
  };
  api.page = jobs => jobs.slice(0, limit);
  api.moreButton = total => total > limit
    ? `<button type="button" data-jf-more class="px-4 py-2.5 rounded-lg border border-slate-300 bg-white text-sm font-semibold cursor-pointer">Daha fazla göster (${total - limit})</button>`
    : '';
  api.isFavorite = id => store.favorites.includes(id);
  api.isHidden = id => store.hidden.includes(id);

  function toggle(list, id) {
    store[list] = store[list].includes(id) ? store[list].filter(x => x !== id) : [...store[list], id];
    persist();
    rerender();
  }

  const CONTROLS = { jfCity: 'city', jfCompany: 'company', jfLevel: 'level', jfMode: 'mode', jfDays: 'days', jfView: 'view' };
  const syncControls = () => Object.entries(CONTROLS).forEach(([id, key]) => { $(id).value = filters[key]; });

  api.init = onChange => {
    rerender = onChange;
    $('jfCity').append(...CITIES.map(c => option(c, c)));
    Object.entries(CONTROLS).forEach(([id, key]) => $(id).addEventListener('change', e => { filters[key] = e.target.value; refresh(); }));
    BASE_IDS.forEach(id => $(id).addEventListener('input', () => { limit = PAGE; }));
    $('jfClear').addEventListener('click', () => {
      filters = { ...EMPTY };
      BASE_IDS.forEach(id => { $(id).value = id === 'filterSort' ? 'score' : ''; });
      syncControls();
      document.querySelector('.chip-btn[data-chip="all"]').click();
      refresh();
    });
    document.addEventListener('click', e => {
      const fav = e.target.closest('[data-jf-fav]');
      const hide = e.target.closest('[data-jf-hide]');
      if (fav) toggle('favorites', fav.dataset.jfFav);
      else if (hide) toggle('hidden', hide.dataset.jfHide);
      else if (e.target.closest('[data-jf-more]')) { limit += PAGE; rerender(); }
    });
  };
})(typeof window !== 'undefined' ? window : globalThis);
