const test = require('node:test');
const assert = require('node:assert');
const directory = require('../company-directory.js');
const companies = require('../data/companies.json');

test('dizin kayıtlarında ad, sektör ve web adresi var', () => {
  for (const c of companies) assert.ok(c.name && c.sector && /^https?:\/\//.test(c.url), c.name);
  assert.strictEqual(new Set(companies.map(c => c.name)).size, companies.length);
});

test('sektör ve şehir filtresi', () => {
  const list = [{ name: 'A', sector: 'Savunma', city: 'İzmir' }, { name: 'B', sector: 'Telekom', city: 'Ankara' }];
  assert.deepStrictEqual(directory.filterCompanies(list, 'izmir', '').map(c => c.name), ['A']);
  assert.deepStrictEqual(directory.filterCompanies(list, '', 'Telekom').map(c => c.name), ['B']);
});

test('beceriler platform aramasına ve e-posta taslağına eklenir', () => {
  const skills = directory.splitSkills('Python, C++, Python');
  assert.deepStrictEqual(skills, ['Python', 'C++']);
  assert.ok(directory.searchLinks(skills)[0].links[1].url.includes('C%2B%2B'));
  assert.ok(directory.mailtoLink({ name: 'X', email: 'ik@example.com' }, { skills: 'Python' }).startsWith('mailto:ik@example.com?subject='));
});


test('şirket başvuru işaretleri güvenli biçimde dışa/içe aktarılır', () => {
  const parsed = directory.normalizeApplied({ ' Şirket A ': '31.12.2026', '': 'ignored' });
  assert.deepStrictEqual({ ...parsed }, { 'Şirket A': '31.12.2026' });
  assert.throws(() => directory.normalizeApplied([]), /geçerli bir nesne/);
  assert.throws(() => directory.normalizeApplied({ X: 123 }), /geçersiz alan/);
  assert.throws(() => directory.normalizeApplied({ X: 'x'.repeat(41) }), /geçersiz alan/);
  assert.throws(() => directory.normalizeApplied(Object.fromEntries(
    Array.from({ length: 1001 }, (_, index) => ['Şirket ' + index, '01.01.2027'])
  )), /En fazla 1000/);
});
