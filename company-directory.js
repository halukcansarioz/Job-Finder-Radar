// Şirket dizini ve CV becerilerine göre platform araması (Platform Arama sekmesi).
(function (root) {
  const STORAGE_KEY = 'is_bulucu_company_applied_v1';
  const PLATFORMS = [
    ['LinkedIn', q => `https://www.linkedin.com/jobs/search/?keywords=${q}&location=T%C3%BCrkiye`],
    ['Kariyer.net', q => `https://www.kariyer.net/is-ilanlari?kw=${q}`],
    ['Indeed', q => `https://tr.indeed.com/jobs?q=${q}&l=T%C3%BCrkiye`],
    ['Youthall', q => `https://www.youthall.com/tr/jobs/?q=${q}`]
  ];
  const lower = value => String(value ?? '').toLocaleLowerCase('tr-TR');

  function splitSkills(text, limit = 8) {
    return [...new Set(String(text || '').split(/[,;|\n]+/).map(s => s.trim()).filter(Boolean))].slice(0, limit);
  }

  function filterCompanies(companies, query, sector) {
    const q = lower(query).trim();
    return companies.filter(c => (!sector || c.sector === sector) && lower(`${c.name} ${c.city}`).includes(q));
  }

  function searchLinks(skills) {
    return PLATFORMS.map(([name, build]) => ({
      name,
      links: skills.map(skill => ({ skill, url: build(encodeURIComponent(skill)) }))
    }));
  }

  function mailtoLink(company, profile) {
    const name = String(profile.name || '').trim();
    const skills = splitSkills(profile.skills, 6).join(', ');
    const body = `Sayın ${company.name} İşe Alım Ekibi,\n\nUygun açık pozisyonlarınız için başvurmak istiyorum.` +
      `${skills ? ` Öne çıkan yetkinliklerim: ${skills}.` : ''}\n\nÖzgeçmişim ektedir.\n\nSaygılarımla,\n${name || '[Ad Soyad]'}`;
    return `mailto:${company.email}?subject=${encodeURIComponent(`İş başvurusu${name ? ` - ${name}` : ''}`)}&body=${encodeURIComponent(body)}`;
  }

  function normalizeApplied(value) {
    if (!value || typeof value !== 'object' || Array.isArray(value)) {
      throw new Error('Şirket başvuru işaretleri geçerli bir nesne olmalıdır.');
    }
    const entries = Object.entries(value);
    if (entries.length > 1000) throw new Error('En fazla 1000 şirket başvuru işareti saklanabilir.');
    const result = Object.create(null);
    for (const [rawName, rawDate] of entries) {
      const name = String(rawName).trim();
      if (!name) continue;
      if (name.length > 200 || typeof rawDate !== 'string' || rawDate.length > 40) {
        throw new Error('Şirket başvuru kaydında geçersiz alan var.');
      }
      result[name] = rawDate.trim();
    }
    return result;
  }

  const api = { splitSkills, filterCompanies, searchLinks, mailtoLink, normalizeApplied };
  if (typeof module !== 'undefined' && module.exports) { module.exports = api; return; }
  root.CompanyDirectory = api;

  let companies = [];
  let profile = {};
  let applied = {};
  try { applied = normalizeApplied(JSON.parse(localStorage.getItem(STORAGE_KEY)) || {}); } catch (_) { applied = Object.create(null); }

  const $ = id => document.getElementById(id);
  const el = (tag, className, text) => {
    const node = document.createElement(tag);
    node.className = className;
    if (text) node.textContent = text;
    return node;
  };
  const link = (url, text, className) => {
    const node = el('a', className, text);
    node.href = url;
    node.target = '_blank';
    node.rel = 'noopener noreferrer';
    return node;
  };
  const BUTTON = 'inline-flex items-center justify-center px-3 py-2 rounded-lg text-xs font-semibold';

  function renderCompanies() {
    const shown = filterCompanies(companies, $('companySearch').value, $('companySector').value);
    $('companyCount').textContent = `${shown.length} şirket · ${Object.keys(applied).length} başvuru işaretli`;
    $('companyGrid').replaceChildren(...shown.map(company => {
      const card = el('div', 'bg-white border border-slate-200 rounded-xl p-4 flex flex-col gap-2 break-words');
      const date = applied[company.name];
      card.append(
        el('h3', 'text-sm font-bold text-slate-900', company.name),
        el('p', 'text-xs text-slate-600', [company.sector, company.city, date && `Başvuru: ${date}`].filter(Boolean).join(' · ')),
        link(company.url, 'Kariyer sayfasını aç', `${BUTTON} bg-slate-900 text-white mt-auto`)
      );
      if (company.email) {
        const mail = el('a', `${BUTTON} border border-slate-300 text-slate-800`, 'E-posta taslağı aç (CV ekle)');
        mail.href = mailtoLink(company, profile);
        card.append(mail);
      }
      const mark = el('button', `${BUTTON} border border-slate-300 text-slate-800 cursor-pointer`, date ? 'İşareti kaldır' : 'Başvurdum');
      mark.type = 'button';
      mark.addEventListener('click', () => {
        if (applied[company.name]) delete applied[company.name];
        else applied[company.name] = new Date().toLocaleDateString('tr-TR');
        try { localStorage.setItem(STORAGE_KEY, JSON.stringify(applied)); } catch (_) {}
        renderCompanies();
      });
      card.append(mark);
      return card;
    }));
  }

  api.getApplied = () => ({ ...applied });
  api.setApplied = (value, options = {}) => {
    const normalized = normalizeApplied(value);
    if (options.persist !== false) {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(normalized));
    }
    applied = normalized;
    if ($('companyGrid')) renderCompanies();
    return api.getApplied();
  };

  function renderSearches() {
    const skills = splitSkills(profile.skills);
    if (!skills.length) {
      $('skillSearches').replaceChildren(el('p', 'text-xs text-slate-500', 'Önce CV yükle veya Ayarlar sekmesinden beceri ekle.'));
      return;
    }
    $('skillSearches').replaceChildren(...searchLinks(skills).map(platform => {
      const row = el('div', 'flex flex-wrap items-center gap-2 mt-2');
      row.append(el('strong', 'text-xs text-slate-900 w-20', platform.name),
        ...platform.links.map(item => link(item.url, item.skill, 'px-3 py-1.5 rounded-full bg-sky-50 text-sky-800 border border-sky-200 text-xs')));
      return row;
    }));
  }

  api.render = currentProfile => {
    profile = currentProfile || {};
    renderSearches();
    renderCompanies();
  };

  document.addEventListener('DOMContentLoaded', async () => {
    $('companySearch').addEventListener('input', renderCompanies);
    $('companySector').addEventListener('change', renderCompanies);
    try {
      const res = await fetch('./data/companies.json', { cache: 'no-store' });
      if (!res.ok) throw new Error(res.status);
      companies = await res.json();
      $('companySector').append(...[...new Set(companies.map(c => c.sector))].map(sector => {
        const option = el('option', '', sector);
        option.value = sector;
        return option;
      }));
      renderCompanies();
    } catch (_) {
      $('companyCount').textContent = 'Şirket listesi yüklenemedi.';
    }
  });
})(typeof window !== 'undefined' ? window : globalThis);
