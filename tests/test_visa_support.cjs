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

test('common negative sponsorship wording and apostrophes are normalized correctly', () => {
  for (const summary of [
    "We don't offer visa sponsorship.",
    "We can't provide visa sponsorship.",
    "This position does not offer visa sponsorship.",
    "The employer is unable to provide immigration sponsorship.",
    "Not eligible for visa sponsorship.",
    "Candidates must not require sponsorship.",
    "We don't sponsor work visas.",
    "Vize sponsorluğu yapmıyoruz.",
    "Çalışma izni desteği sunulmuyor."
  ]) {
    assert.equal(visa.classify({ summary }).status, 'not_available', summary);
  }
});

test('possible sponsorship is not presented as a firm offer', () => {
  for (const summary of [
    'Visa sponsorship may be available.',
    'Visa sponsorship may be considered.',
    'We might be able to provide visa sponsorship.'
  ]) {
    assert.equal(visa.classify({ summary }).status, 'verify', summary);
  }
});

test('standard existing work-authorisation requirements are detected', () => {
  assert.equal(visa.classify({ summary: 'Candidates must be authorized to work in the United States.' }).status, 'authorization_required');
  assert.equal(visa.classify({ summary: 'Applicants must be legally entitled to work.' }).status, 'authorization_required');
});


test('tentative can/may sponsor wording is not treated as a firm offer', () => {
  for (const summary of [
    'The company may sponsor visas.',
    'We can sponsor work visas.',
    'The employer might sponsor a visa.',
    'Visa sponsorship could be offered.',
    'Visa sponsorship may be provided.'
  ]) {
    assert.equal(visa.classify({ summary }).status, 'verify', summary);
  }
  assert.equal(visa.classify({ summary: 'The company will sponsor work visas.' }).status, 'available');
});
