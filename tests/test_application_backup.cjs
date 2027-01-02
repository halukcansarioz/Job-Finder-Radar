const test = require('node:test');
const assert = require('node:assert/strict');
const Backup = require('../application-backup.js');

function sampleState() {
  return {
    jobs: [{
      id: 'job-1',
      title: 'Python Developer',
      company: 'Example',
      source: 'Career page',
      category: 'technology',
      location: 'Kocaeli',
      url: 'https://example.com/jobs/1',
      date: '2026-12-30',
      publishedAt: '2026-12-28T12:00:00.000Z',
      summary: 'Python and API development',
      status: 'mulakat',
      notes: 'İK ile ilk görüşme yapıldı.',
      applicationDate: '2026-12-20',
      interviewDate: '2026-12-29',
      offerDate: '',
      followUpDate: '2027-01-05',
      resultNote: '',
      result: '',
      history: [{
        id: 'event-1',
        type: 'interview',
        date: '2026-12-29',
        note: 'Teknik görüşme planlandı.'
      }],
      availability: 'active',
      availabilityCheckedAt: '2026-12-31T10:00:00.000Z',
      availabilityHttpStatus: 200,
      sourceLinks: [
        {
          source: 'Company Careers',
          url: 'https://company.example/jobs/1',
          first_seen_at: '2026-12-30T10:00:00.000Z',
          last_seen_at: '2026-12-31T10:00:00.000Z'
        },
        {
          source: 'Remote Board',
          url: 'https://board.example/roles/7',
          first_seen_at: '2026-12-31T10:00:00.000Z',
          last_seen_at: '2026-12-31T10:00:00.000Z'
        }
      ]
    }],
    config: {
      keywords: ['Python', 'Backend'],
      excludes: ['Kurye'],
      locations: ['Kocaeli', 'Remote']
    },
    profile: {
      name: 'Ada Lovelace',
      email: 'ada@example.com',
      phone: '+90 555 111 22 33',
      edu: 'Computer Science',
      skills: 'Python, SQL'
    },
    prepItems: [{ id: 'prep-1', text: 'CV dosyasını güncelle', cat: 'Genel', done: true }],
    companyApplications: { 'Example AŞ': '31.12.2026' },
    jobFilterMarks: { favorites: ['job-1', 'job-old-1'], hidden: ['job-old-2'] },
    savedSearches: [{
      id: 'search-1', name: 'Kocaeli Python', company: 'Example', location: 'Kocaeli',
      positionTerms: ['Backend', 'Software'], skillTerms: ['Python', 'SQL'],
      enabled: true, browserNotifications: true, knownJobIds: ['job-old-1', 'job-old-2'],
      createdAt: '2026-12-31T09:00:00.000Z'
    }],
    searchNotifications: [{
      id: 'search-1:job-new-1', searchId: 'search-1', searchName: 'Kocaeli Python',
      jobId: 'job-new-1', jobTitle: 'Python Developer', company: 'Example',
      url: 'https://example.com/jobs/new-1', createdAt: '2026-12-31T10:00:00.000Z',
      read: false
    }]
  };
}

test('tam yedek; başvuru verileriyle kayıtlı aramaları ve bildirimleri korur', () => {
  const exported = Backup.createExport(sampleState(), '2026-12-31T10:00:00.000Z');
  assert.equal(exported.format, 'is-bulucu-application-backup');
  assert.equal(exported.version, 1);
  const imported = Backup.parseImport(JSON.stringify(exported));
  assert.equal(imported.legacy, false);
  assert.deepEqual(imported.state, exported.state);
  assert.equal(imported.state.jobs[0].history[0].note, 'Teknik görüşme planlandı.');
  assert.equal(imported.state.jobs[0].publishedAt, '2026-12-28T12:00:00.000Z');
  assert.equal(imported.state.jobs[0].availability, 'active');
  assert.equal(imported.state.jobs[0].availabilityHttpStatus, 200);
  assert.equal(imported.state.jobs[0].sourceLinks.length, 2);
  assert.equal(imported.state.jobs[0].sourceLinks[1].url, 'https://board.example/roles/7');
  assert.deepEqual(imported.state.companyApplications, { 'Example AŞ': '31.12.2026' });
  assert.deepEqual(imported.state.jobFilterMarks, { favorites: ['job-1', 'job-old-1'], hidden: ['job-old-2'] });
  assert.equal(imported.includesJobFilterMarks, true);
  assert.equal(imported.includesSearchData, true);
  assert.deepEqual(imported.state.savedSearches, exported.state.savedSearches);
  assert.deepEqual(imported.state.searchNotifications, exported.state.searchNotifications);
});

test('dışa aktarma yalnızca izin verilen alanları korur; API anahtarı ve CV gibi alanları dışarıda bırakır', () => {
  const state = sampleState();
  state.profile.apiKey = 'secret-key';
  state.profile.cvText = 'private CV text';
  state.jobs[0].privateInternalToken = 'private-internal-value';
  const serialized = JSON.stringify(Backup.createExport(state));
  assert.equal(serialized.includes('secret-key'), false);
  assert.equal(serialized.includes('private CV text'), false);
  assert.equal(serialized.includes('private-internal-value'), false);
});

test('eski { jobs, config } yedekleri geriye dönük desteklenir', () => {
  const state = sampleState();
  const legacy = Backup.parseImport(JSON.stringify({ jobs: state.jobs, config: state.config }));
  assert.equal(legacy.legacy, true);
  assert.equal(legacy.version, 0);
  assert.equal(legacy.state.jobs.length, 1);
  assert.equal(legacy.state.config.keywords[0], 'Python');
  assert.equal('profile' in legacy.state, false);
});

test('bilinmeyen biçim ve sürüm reddedilir', () => {
  assert.throws(() => Backup.parseImport(JSON.stringify({ format: 'other', version: 1 })), /tanınan İş Bulucu/);
  assert.throws(() => Backup.parseImport(JSON.stringify({ format: 'is-bulucu-application-backup', version: 2 })), /sürümü desteklenmiyor/);
});

test('bozuk JSON ve boyut sınırı reddedilir', () => {
  assert.throws(() => Backup.parseImport('{broken'), /geçerli JSON değil/);
  assert.throws(() => Backup.parseImport(' '.repeat(Backup.MAX_FILE_BYTES + 1)), /8 MB sınırını/);
});

test('job kayıtlarında yinelenen kimlik ve desteklenmeyen durum reddedilir', () => {
  const state = sampleState();
  state.jobs.push({ ...state.jobs[0] });
  assert.throws(() => Backup.createExport(state), /yinelenen ilan kimliği/);
  const invalid = sampleState();
  invalid.jobs[0].status = 'unknown';
  assert.throws(() => Backup.createExport(invalid), /durumu desteklenmiyor/);
});

test('riskli URL şemaları ve geçersiz takvim tarihleri reddedilir', () => {
  const unsafeUrl = sampleState();
  unsafeUrl.jobs[0].url = 'javascript:alert(1)';
  assert.throws(() => Backup.createExport(unsafeUrl), /yalnızca HTTP\/HTTPS/);
  const invalidDate = sampleState();
  invalidDate.jobs[0].followUpDate = '2027-02-30';
  assert.throws(() => Backup.createExport(invalidDate), /geçerli bir YYYY-AA-GG/);
});

test('history türleri, tarihleri, yinelenen event kimlikleri ve alan uzunlukları doğrulanır', () => {
  const invalidType = sampleState();
  invalidType.jobs[0].history[0].type = 'script';
  assert.throws(() => Backup.createExport(invalidType), /desteklenmeyen kayıt türü/);
  const invalidId = sampleState();
  invalidId.jobs[0].history.push({ ...invalidId.jobs[0].history[0] });
  assert.throws(() => Backup.createExport(invalidId), /yinelenen kayıt kimliği/);
  const longNote = sampleState();
  longNote.jobs[0].notes = 'x'.repeat(5001);
  assert.throws(() => Backup.createExport(longNote), /5000 karakteri/);
});

test('profil e-postası ve metin listeleri doğrulanır', () => {
  const invalidEmail = sampleState();
  invalidEmail.profile.email = 'not-an-email';
  assert.throws(() => Backup.createExport(invalidEmail), /e-posta adresi/);
  const invalidConfig = sampleState();
  invalidConfig.config.keywords = 'Python';
  assert.throws(() => Backup.createExport(invalidConfig), /metin listesi/);
});

test('hazırlık listesinde yinelenen kimlik ve geçersiz completed değeri reddedilir', () => {
  const duplicate = sampleState();
  duplicate.prepItems.push({ ...duplicate.prepItems[0] });
  assert.throws(() => Backup.createExport(duplicate), /yinelenen kimlik/);
  const invalid = sampleState();
  invalid.prepItems[0].done = 'true';
  assert.throws(() => Backup.createExport(invalid), /tamamlanma durumu geçersiz/);
});

test('ilan ve hazırlık listesi üst limitleri uygulanır', () => {
  const tooManyJobs = sampleState();
  tooManyJobs.jobs = Array.from({ length: Backup.MAX_JOBS + 1 }, (_, index) => ({
    id: 'job-' + index,
    title: 'Job ' + index
  }));
  assert.throws(() => Backup.createExport(tooManyJobs), /en fazla 5000 ilan/);
  const tooManyPrep = sampleState();
  tooManyPrep.prepItems = Array.from({ length: Backup.MAX_PREP_ITEMS + 1 }, (_, index) => ({
    id: 'prep-' + index, text: 'Task ' + index, cat: 'Genel', done: false
  }));
  assert.throws(() => Backup.createExport(tooManyPrep), /en fazla 500 öğe/);
});

test('şirket başvuru işaretleri güvenli biçimde normalize edilir', () => {
  const state = sampleState();
  state.companyApplications = { ' Şirket A ': '31.12.2026', '': 'ignored' };
  const exported = Backup.createExport(state);
  assert.deepEqual(exported.state.companyApplications, { 'Şirket A': '31.12.2026' });
  const invalid = sampleState();
  invalid.companyApplications = [];
  assert.throws(() => Backup.createExport(invalid), /geçerli bir nesne/);
});

test('favori ve gizlenen ilan işaretleri doğrulanır', () => {
  const state = sampleState();
  state.jobFilterMarks = { favorites: [' job-1 ', 'job-1'], hidden: ['job-x'] };
  assert.deepEqual(Backup.createExport(state).state.jobFilterMarks, {
    favorites: ['job-1'],
    hidden: ['job-x']
  });
  const invalid = sampleState();
  invalid.jobFilterMarks = { favorites: 'job-1', hidden: [] };
  assert.throws(() => Backup.createExport(invalid), /ilan kimliği listesi/);
  const tooMany = sampleState();
  tooMany.jobFilterMarks = { favorites: Array(10001).fill('job'), hidden: [] };
  assert.throws(() => Backup.createExport(tooMany), /en fazla 10000/);
});

test('önceki sürüm tam yedekleri kayıtlı arama, bildirim ve favori listeleri yoksa bunları mevcut tarayıcıda korur', () => {
  const exported = Backup.createExport(sampleState());
  delete exported.state.savedSearches;
  delete exported.state.searchNotifications;
  delete exported.state.jobFilterMarks;
  const imported = Backup.parseImport(JSON.stringify(exported));
  assert.equal(imported.legacy, false);
  assert.equal(imported.includesSearchData, false);
  assert.equal(imported.includesJobFilterMarks, false);
  assert.deepEqual(imported.state.savedSearches, []);
  assert.deepEqual(imported.state.searchNotifications, []);
});

test('kayıtlı aramalar yinelenen kimlikleri, boş ölçütleri ve fazla terimleri reddeder', () => {
  const duplicate = sampleState();
  duplicate.savedSearches.push({ ...duplicate.savedSearches[0] });
  assert.throws(() => Backup.createExport(duplicate), /yinelenen kimlik/);
  const noCriteria = sampleState();
  noCriteria.savedSearches[0].company = '';
  noCriteria.savedSearches[0].location = '';
  noCriteria.savedSearches[0].positionTerms = [];
  noCriteria.savedSearches[0].skillTerms = [];
  assert.throws(() => Backup.createExport(noCriteria), /en az bir arama ölçütü/);
  const tooManyTerms = sampleState();
  tooManyTerms.savedSearches[0].skillTerms = Array.from({ length: 13 }, (_, i) => 'skill-' + i);
  assert.throws(() => Backup.createExport(tooManyTerms), /en fazla 12 terim/);
});

test('bildirimler güvenli URL, benzersiz kimlik ve boolean okunma alanıyla doğrulanır', () => {
  const unsafeUrl = sampleState();
  unsafeUrl.searchNotifications[0].url = 'javascript:alert(1)';
  assert.throws(() => Backup.createExport(unsafeUrl), /yalnızca HTTP\/HTTPS/);
  const duplicate = sampleState();
  duplicate.searchNotifications.push({ ...duplicate.searchNotifications[0] });
  assert.throws(() => Backup.createExport(duplicate), /yinelenen kimlik/);
  const invalidRead = sampleState();
  invalidRead.searchNotifications[0].read = 'false';
  assert.throws(() => Backup.createExport(invalidRead), /okunma durumu geçersiz/);
});

test('kayıtlı arama ve bildirim sayısı üst sınırları uygulanır', () => {
  const tooManySearches = sampleState();
  tooManySearches.savedSearches = Array.from({ length: Backup.MAX_SAVED_SEARCHES + 1 }, (_, i) => ({
    id: 'search-' + i, name: 'Search ' + i, company: 'Example', location: '',
    positionTerms: [], skillTerms: [], enabled: true, browserNotifications: false,
    knownJobIds: [], createdAt: '2026-12-31T09:00:00.000Z'
  }));
  assert.throws(() => Backup.createExport(tooManySearches), /En fazla 100 kayıtlı arama/);
  const tooManyNotifications = sampleState();
  tooManyNotifications.searchNotifications = Array.from({ length: Backup.MAX_SEARCH_NOTIFICATIONS + 1 }, (_, i) => ({
    id: 'search-1:job-' + i, searchId: 'search-1', searchName: 'Kocaeli Python',
    jobId: 'job-' + i, jobTitle: 'Developer', company: 'Example',
    url: 'https://example.com/jobs/' + i, createdAt: '2026-12-31T10:00:00.000Z', read: false
  }));
  assert.throws(() => Backup.createExport(tooManyNotifications), /En fazla 100 arama bildirimi/);
});


test('ilan kayıt türü tam yedekte korunur ve doğrulanır', () => {
  const portalState = sampleState();
  portalState.jobs[0].listingType = 'career_portal';
  const exported = Backup.createExport(portalState);
  const imported = Backup.parseImport(JSON.stringify(exported));
  assert.equal(imported.state.jobs[0].listingType, 'career_portal');

  const legacy = sampleState();
  delete legacy.jobs[0].listingType;
  const legacyImported = Backup.parseImport(JSON.stringify(Backup.createExport(legacy)));
  assert.equal(legacyImported.state.jobs[0].listingType, 'job');

  const invalid = sampleState();
  invalid.jobs[0].listingType = 'unknown-kind';
  assert.throws(() => Backup.createExport(invalid), /kayıt türü desteklenmiyor/);
});

test('alternatif kaynak bağlantılarında güvenli URL ve yinelenmeyen bağlantı zorunludur', () => {
  const unsafe = sampleState();
  unsafe.jobs[0].sourceLinks[0].url = 'javascript:alert(1)';
  assert.throws(() => Backup.createExport(unsafe), /yalnızca HTTP\/HTTPS/);
  const duplicate = sampleState();
  duplicate.jobs[0].sourceLinks.push({ ...duplicate.jobs[0].sourceLinks[0] });
  assert.throws(() => Backup.createExport(duplicate), /yinelenen bağlantı/);
});

test('ilan bağlantı kontrol durumu ve HTTP kodu doğrulanır', () => {
  const invalid = sampleState();
  invalid.jobs[0].availability = 'unknown-ish';
  assert.throws(() => Backup.createExport(invalid), /bağlantı durumu desteklenmiyor/);
  const invalidCode = sampleState();
  invalidCode.jobs[0].availabilityHttpStatus = 99;
  assert.throws(() => Backup.createExport(invalidCode), /HTTP durum kodu geçersiz/);
});


test('geçersiz yayın tarihi tam yedek içe aktarımında reddedilir', () => {
  const state = sampleState();
  state.jobs[0].publishedAt = 'not-a-date';
  assert.throws(() => Backup.createExport(state), /yayın tarihi geçerli değil/);
});
