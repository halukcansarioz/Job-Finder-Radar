// Gelişmiş filtreler, favoriler ve gizlenen ilanlar.
(function (root) {
  const turkeyEligibility = typeof module !== 'undefined' && module.exports
    ? require('./turkey-eligibility.js')
    : root.TurkeyEligibility;
  const visaSupport = typeof module !== 'undefined' && module.exports
    ? require('./visa-support.js')
    : root.VisaSupport;
  const KEY = 'is_bulucu_filters_v1';
  const BASE_IDS = ['filterSearch', 'filterCategory', 'filterStatus', 'filterSort'];
  const CITIES = ['İstanbul', 'Ankara', 'Kocaeli', 'İzmir', 'Bursa', 'Eskişehir', 'Kayseri', 'Sakarya', 'Manisa', 'Konya', 'Antalya', 'Düzce'];
  const EMPTY = { city: '', company: '', level: '', mode: '', days: '', view: '', turkeyEligibility: '', visaSupport: '' };
  const PAGE = 30;
  const MAX_MARKED_JOB_IDS = 10000;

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
      if (f.turkeyEligibility && (!turkeyEligibility || turkeyEligibility.classify(job).status !== f.turkeyEligibility)) return false;
      if (f.visaSupport && (!visaSupport || visaSupport.classify(job).status !== f.visaSupport)) return false;
      return !oldest || String(job.date || '') >= oldest;
    });
  }

  function normalizeMarks(value) {
    if (!value || typeof value !== 'object' || Array.isArray(value)) {
      throw new Error('Favori ve gizlenen ilan kayıtları geçerli bir nesne olmalıdır.');
    }
    const normalizeIds = (items, field) => {
      if (items == null) return [];
      if (!Array.isArray(items)) throw new Error(field + ' bir ilan kimliği listesi olmalıdır.');
      if (items.length > MAX_MARKED_JOB_IDS) {
        throw new Error(field + ' en fazla ' + MAX_MARKED_JOB_IDS + ' ilan içerebilir.');
      }
      const seen = new Set();
      const result = [];
      for (const rawId of items) {
        if (typeof rawId !== 'string') throw new Error(field + ' içindeki ilan kimlikleri metin olmalıdır.');
        const id = rawId.trim();
        if (!id) continue;
        if (id.length > 180) throw new Error(field + ' içindeki ilan kimliği çok uzun.');
        if (!seen.has(id)) {
          seen.add(id);
          result.push(id);
        }
      }
      return result;
    };
    return {
      favorites: normalizeIds(value.favorites, 'Favoriler'),
      hidden: normalizeIds(value.hidden, 'Gizlenen ilanlar')
    };
  }

  function isPriorityVerification(job, minScore = 60) {
    if (!job || typeof job !== 'object' || (job.listingType || 'job') !== 'job') return false;

    const score = Number(job._score ?? job.score ?? 0);
    if (!Number.isFinite(score) || score < minScore) return false;

    const locationStatus = turkeyEligibility?.classify(job)?.status || 'verify';
    const visaStatus = visaSupport?.classify(job)?.status || 'unknown';

    // A clear non-Turkey geographic restriction is not an unresolved lead.
    if (locationStatus === 'restricted') return false;

    const locationNeedsCheck = locationStatus === 'verify';
    const visaNeedsCheck = ['verify', 'unknown', 'authorization_required'].includes(visaStatus);
    return locationNeedsCheck || visaNeedsCheck;
  }

  function comparePracticalFit(a, b) {
    const locationRank = job => job.listingType === 'career_portal' ? 3 : ({ eligible: 0, verify: 1, restricted: 2 }[turkeyEligibility?.classify(job).status] ?? 1);
    const visaRank = job => job.listingType === 'career_portal' ? 5 : ({ available: 0, unknown: 1, verify: 2, authorization_required: 3, not_available: 4 }[visaSupport?.classify(job).status] ?? 2);
    return locationRank(a) - locationRank(b)
      || visaRank(a) - visaRank(b)
      || (b._profileMatch?.score ?? -1) - (a._profileMatch?.score ?? -1)
      || (b._score ?? 0) - (a._score ?? 0)
      || String(b.date || '').localeCompare(String(a.date || ''));
  }

  const api = { level, workMode, filterJobs, normalizeMarks, comparePracticalFit, isPriorityVerification };
  if (typeof module !== 'undefined' && module.exports) { module.exports = api; return; }
  root.JobFilters = api;

  let store = { favorites: [], hidden: [] };
  try { store = normalizeMarks(JSON.parse(localStorage.getItem(KEY)) || {}); } catch (_) {}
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
  api.getMarks = () => ({ favorites: store.favorites.slice(), hidden: store.hidden.slice() });
  api.setMarks = (value, options = {}) => {
    const normalized = normalizeMarks(value);
    if (options.persist !== false) localStorage.setItem(KEY, JSON.stringify(normalized));
    store = normalized;
    if (options.render !== false) rerender();
    return api.getMarks();
  };

  function toggle(list, id) {
    store[list] = store[list].includes(id) ? store[list].filter(x => x !== id) : [...store[list], id];
    persist();
    rerender();
  }

  const CONTROLS = { jfCity: 'city', jfCompany: 'company', jfLevel: 'level', jfMode: 'mode', jfDays: 'days', jfView: 'view', jfTurkeyEligibility: 'turkeyEligibility', jfVisaSupport: 'visaSupport' };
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
