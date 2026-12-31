// CV metni ve ilan başlığı eşleştirme. Tarayıcıda ve testte aynı dosya kullanılır.
export const lower = s => String(s ?? '').replace(/İ/g, 'i').toLowerCase();

// alan: [CV'de aranan beceriler], [ilan başlığında aranan ifadeler]
export const FIELDS = {
  'Yazılım': [['python','java','c#','c++','javascript','typescript','react','node.js','django','flask','spring','.net','git','sql','nesne tabanlı'],
              ['yazılım','software','developer','geliştirici','backend','arka uç','frontend','full stack','nesne tabanlı','rails']],
  'Veri ve Yapay Zeka': [['makine öğrenmesi','machine learning','derin öğrenme','deep learning','tensorflow','pytorch','pandas','numpy','görüntü işleme','optimizasyon','yapay zeka','veri analizi'],
              ['yapay zeka','veri','data','makine öğrenmesi','machine learning','görüntü işleme']],
  'Gömülü ve Elektronik': [['gömülü','embedded','stm32','arduino','fpga','vhdl','pcb','altium','elektronik','rtos','matlab'],
              ['gömülü','embedded','elektronik','fpga','donanım','elektro-optik']],
  'DevOps ve Sistem': [['docker','kubernetes','linux','ci/cd','aws','azure','devops','jenkins','ansible'],
              ['devops','sre','sistem','bulut','cloud','ağ','siber']],
  'Mekanik ve Üretim': [['solidworks','catia','ansys','cnc','autocad','imalat','kompozit','kaynak'],
              ['mekanik','imalat','üretim','cnc','kompozit','bakım','boya','proses']],
};

// Kelime başından eşleşir; kısa ifadeler yalnızca tam kelime olarak.
export function has(text, term) {
  const esc = term.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
  const end = term.length <= 4 ? '(?![\\p{L}\\p{N}+#])' : '';
  return new RegExp('(?<![\\p{L}\\p{N}])' + esc + end, 'u').test(text);
}

export function extractSkills(cvText) {
  const t = lower(cvText);
  return [...new Set(Object.values(FIELDS).flatMap(([skills]) => skills).filter(s => has(t, s)))];
}

export function matchJob(job, skills) {
  const title = lower(job.title);
  const reasons = [];
  let score = 0;
  for (const [field, [fieldSkills, titleTerms]] of Object.entries(FIELDS)) {
    const mine = fieldSkills.filter(s => skills.includes(s));
    if (mine.length && titleTerms.some(k => has(title, k))) {
      score = Math.max(score, 40 + Math.min(mine.length, 5) * 8);
      reasons.push(field);
    }
  }
  const direct = skills.filter(s => has(title, s));
  if (direct.length) { score += 20; reasons.push(...direct); }
  if (/teknisyen|tekniker/.test(title)) score = Math.round(score / 2);
  return { score: Math.min(score, 100), reasons };
}

export function coverLetter(job, name, skills) {
  const mine = skills.slice(0, 6).join(', ');
  return `Sayın ${job.company} İşe Alım Ekibi,

"${job.title}" pozisyonu için başvuruyorum.${mine ? ` Özgeçmişimde öne çıkan yetkinlikler: ${mine}.` : ''}

Deneyimimi ve ekibinize katkımı bir görüşmede anlatmak isterim. Özgeçmişim ektedir.

Saygılarımla,
${name || '[Ad Soyad]'}`;
}
