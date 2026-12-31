const test = require('node:test');
const assert = require('node:assert/strict');
const ProfileTransfer = require('../profile-transfer.js');

test('profile export contains only the supported personal profile fields', () => {
  const result = ProfileTransfer.createExport({
    name: ' Ada Lovelace ',
    email: 'ada@example.com',
    phone: '+90 555 111 22 33',
    edu: 'Computer Science',
    skills: 'Python, JavaScript',
    password: 'should-not-export'
  }, '2026-12-31T00:00:00.000Z');

  assert.equal(result.format, 'is-bulucu-profile');
  assert.equal(result.version, 1);
  assert.equal(result.exportedAt, '2026-12-31T00:00:00.000Z');
  assert.deepEqual(Object.keys(result.profile), ['name', 'email', 'phone', 'edu', 'skills']);
  assert.equal(result.profile.name, 'Ada Lovelace');
  assert.equal('password' in result.profile, false);
});

test('profile import round-trips supported fields', () => {
  const exported = ProfileTransfer.createExport({
    name: 'Ada',
    email: 'ada@example.com',
    phone: '555',
    edu: 'CS',
    skills: 'Python'
  });
  assert.deepEqual(ProfileTransfer.parseImport(JSON.stringify(exported)), exported.profile);
});

test('profile import rejects an unrecognised format and version', () => {
  assert.throws(
    () => ProfileTransfer.parseImport(JSON.stringify({ format: 'other', version: 1, profile: {} })),
    /tanınan İş Bulucu profil yedeği/
  );
  assert.throws(
    () => ProfileTransfer.parseImport(JSON.stringify({ format: 'is-bulucu-profile', version: 2, profile: {} })),
    /sürümü desteklenmiyor/
  );
});

test('profile import rejects invalid email and non-string fields', () => {
  assert.throws(
    () => ProfileTransfer.createExport({ email: 'not-an-email' }),
    /e-posta/
  );
  assert.throws(
    () => ProfileTransfer.createExport({ name: 123 }),
    /geçersiz alan türü/
  );
});

test('profile import enforces per-field limits', () => {
  assert.throws(
    () => ProfileTransfer.createExport({ skills: 'x'.repeat(2501) }),
    /2500 karakteri/
  );
});

test('profile import enforces total file-size limit', () => {
  const huge = JSON.stringify({
    format: 'is-bulucu-profile',
    version: 1,
    profile: { skills: 'x'.repeat(ProfileTransfer.MAX_FILE_BYTES + 100) }
  });
  assert.throws(
    () => ProfileTransfer.parseImport(huge),
    /24 KB sınırını/
  );
});

test('profile import rejects invalid JSON and malformed profile values', () => {
  assert.throws(() => ProfileTransfer.parseImport('{broken'), /geçerli JSON değil/);
  assert.throws(
    () => ProfileTransfer.parseImport(JSON.stringify({
      format: 'is-bulucu-profile',
      version: 1,
      profile: []
    })),
    /geçerli bir nesne/
  );
});
