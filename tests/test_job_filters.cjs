const test = require('node:test');
const assert = require('node:assert');
const filters = require('../job-filters.js');

const jobs = [
  { id: '1', title: 'Yazılım Stajyeri', company: 'A', location: 'Ankara', date: '2026-12-30' },
  { id: '2', title: 'Senior Backend Developer', company: 'B', location: 'İstanbul (Hibrit)', date: '2026-11-01' },
  { id: '3', title: 'Elektronik Teknisyeni', company: 'A', location: 'İzmir', category: 'remote', date: '2026-12-31' }
];
const ids = (f, marks) => filters.filterJobs(jobs, f, marks, new Date('2026-12-31T12:00:00Z')).map(j => j.id);

test('şehir, düzey, çalışma şekli, şirket ve tarih filtreleri', () => {
  assert.deepStrictEqual(ids({ city: 'İzmir' }), ['3']);
  assert.deepStrictEqual(ids({ level: 'staj' }), ['1']);
  assert.deepStrictEqual(ids({ level: 'kidemli', mode: 'hibrit' }), ['2']);
  assert.deepStrictEqual(ids({ company: 'A', days: '7' }), ['1', '3']);
  assert.strictEqual(filters.level({ title: 'International Sales' }), 'diger');
});

test('gizlenenler listeden çıkar, favoriler ayrı görüntülenir', () => {
  const marks = { favorites: ['2'], hidden: ['1'] };
  assert.deepStrictEqual(ids({}, marks), ['2', '3']);
  assert.deepStrictEqual(ids({ view: 'favorites' }, marks), ['2']);
  assert.deepStrictEqual(ids({ view: 'hidden' }, marks), ['1']);
});


test('favori ve gizlenen ilan işaretleri dışa aktarım için normalize edilir', () => {
  assert.deepStrictEqual(filters.normalizeMarks({
    favorites: [' 1 ', '2', '1', ''],
    hidden: ['3', '3']
  }), { favorites: ['1', '2'], hidden: ['3'] });
  assert.throws(() => filters.normalizeMarks({ favorites: '1', hidden: [] }), /ilan kimliği listesi/);
  assert.throws(() => filters.normalizeMarks({ favorites: [1], hidden: [] }), /metin olmalıdır/);
  assert.throws(() => filters.normalizeMarks({ favorites: ['x'.repeat(181)], hidden: [] }), /çok uzun/);
  assert.throws(() => filters.normalizeMarks({ favorites: Array(10001).fill('job'), hidden: [] }), /en fazla 10000/);
});


test("Türkiye uygunluğu filtresi yalnızca ilgili sınıftaki ilanları döndürür", () => {
  const candidates = [
    { id: 'tr', title: 'Backend', company: 'A', location: 'İstanbul' },
    { id: 'us', title: 'Backend', company: 'B', location: 'US Only' },
    { id: 'world', title: 'Backend', company: 'C', location: 'Worldwide' },
    { id: 'eu', title: 'Backend', company: 'D', location: 'Europe' }
  ];
  const filter = status => filters.filterJobs(candidates, { turkeyEligibility: status }).map(job => job.id);
  assert.deepStrictEqual(filter('eligible'), ['tr', 'world']);
  assert.deepStrictEqual(filter('restricted'), ['us']);
  assert.deepStrictEqual(filter('verify'), ['eu']);
});

test('vize sponsorluğu filtresi yalnızca istenen sinyali olan ilanları döndürür', () => {
  const candidates = [
    { id: 'sponsored', title: 'Engineer', location: 'Worldwide', summary: 'Visa sponsorship available.' },
    { id: 'no-sponsor', title: 'Engineer', location: 'Worldwide', summary: 'We do not sponsor work visas.' },
    { id: 'permit', title: 'Engineer', location: 'Worldwide', summary: 'Must already be authorized to work.' },
    { id: 'silent', title: 'Engineer', location: 'Worldwide', summary: 'Remote role.' }
  ];
  const filter = status => filters.filterJobs(candidates, { visaSupport: status }).map(job => job.id);
  assert.deepStrictEqual(filter('available'), ['sponsored']);
  assert.deepStrictEqual(filter('not_available'), ['no-sponsor']);
  assert.deepStrictEqual(filter('authorization_required'), ['permit']);
  assert.deepStrictEqual(filter('unknown'), ['silent']);
});

test('pratik uygunluk sıralaması Türkiye konumunu, vize sinyalini ve profil uyumunu birlikte kullanır', () => {
  const candidates = [
    { id: 'restricted', location: 'US Only', summary: 'Visa sponsorship available.', _profileMatch: { score: 100 }, _score: 100 },
    { id: 'unknown-tr', location: 'Türkiye', summary: 'Remote role.', _profileMatch: { score: 60 }, _score: 70 },
    { id: 'sponsored-tr', location: 'Türkiye', summary: 'Visa sponsorship available.', _profileMatch: { score: 55 }, _score: 60 }
  ];
  candidates.sort(filters.comparePracticalFit);
  assert.deepStrictEqual(candidates.map(job => job.id), ['sponsored-tr', 'unknown-tr', 'restricted']);
});


test('öncelikli doğrulama listesi yalnızca 60+ puanlı ve Türkiye/vize koşulu belirsiz ilanları içerir', () => {
  const isPriority = job => filters.isPriorityVerification(job);
  assert.equal(isPriority({ title: 'Software Engineer', location: 'Europe', summary: 'Remote role.', _score: 92 }), true);
  assert.equal(isPriority({ title: 'Backend Engineer', location: 'Worldwide', summary: 'Remote role.', _score: 88 }), true);
  assert.equal(isPriority({ title: 'Platform Engineer', location: 'Türkiye', summary: 'Remote role.', _score: 75 }), true);
  assert.equal(isPriority({ title: 'Software Engineer', location: 'Worldwide', summary: 'Applicants must already be authorized to work in the United States.', _score: 82 }), true);
  assert.equal(isPriority({ title: 'Software Engineer', location: 'Europe', summary: 'Remote role.', _score: 59 }), false);
  assert.equal(isPriority({ title: 'Software Engineer', location: 'US Only', summary: 'Remote role.', _score: 99 }), false);
  assert.equal(isPriority({ title: 'Backend Engineer', location: 'Worldwide', summary: 'Visa sponsorship available for qualified candidates.', _score: 91 }), false);
  assert.equal(isPriority({ title: 'Kariyer portalı', location: 'Türkiye', listingType: 'career_portal', _score: 100 }), false);
});
