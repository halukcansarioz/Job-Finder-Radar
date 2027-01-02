const test = require('node:test');
const assert = require('node:assert/strict');
const visa = require('../visa-support.js');

test('açıkça sunulan vize sponsorluğunu tanır', () => {
  for (const summary of [
    'Visa sponsorship available for qualified candidates.',
    'We will sponsor work visas for this role.',
    'Work permit support is provided.',
    'Çalışma izni desteği sağlanır.'
  ]) {
    assert.equal(visa.classify({ summary }).status, 'available', summary);
  }
});

test('açıkça sunulmayan vize sponsorluğunu tanır', () => {
  for (const summary of [
    'We do not sponsor work visas.',
    'Visa sponsorship is not available.',
    'No visa sponsorship.',
    'Vize sponsorluğu sağlanmamaktadır.'
  ]) {
    assert.equal(visa.classify({ summary }).status, 'not_available', summary);
  }
});

test('mevcut çalışma izni şartını sponsorluk yok ifadesinden ayrı tutar', () => {
  assert.equal(visa.classify({ summary: 'Applicants must already be authorized to work in the UK.' }).status, 'authorization_required');
  assert.equal(visa.classify({ summary: 'Must have existing work authorisation.' }).status, 'authorization_required');
});

test('çelişkiyi doğrulama gerektiren durum olarak işaretler', () => {
  assert.equal(visa.classify({ summary: 'Visa sponsorship available, but we do not sponsor work visas.' }).status, 'verify');
  assert.equal(visa.classify({ summary: 'We sponsor visas; candidates must already be authorized to work.' }).status, 'verify');
});

test('sinyal olmayan metni bilinmiyor olarak bırakır', () => {
  assert.equal(visa.classify({ summary: 'Remote role open to applicants worldwide.' }).status, 'unknown');
  assert.equal(visa.classify({ summary: '' }).status, 'unknown');
});
