'use strict';
const paste = document.querySelector('#paste');
const url = document.querySelector('#url');
const hint = document.querySelector('#paste-hint');
const status = document.querySelector('#preview-status');
const preview = document.querySelector('#video-preview');
const title = document.querySelector('#preview-title');
const channel = document.querySelector('#preview-channel');
const duration = document.querySelector('#preview-duration');
const thumbnail = document.querySelector('#preview-thumbnail');
const form = document.querySelector('#convert-form');
const format = document.querySelector('#audio-format');
const modeNavigation = document.querySelector('#download-mode');
const videoSettings = document.querySelector('#video-settings');
const videoQualityList = document.querySelector('#video-quality-list');
const videoOptionsHint = document.querySelector('#video-options-hint');
const includeCover = document.querySelector('#include-cover');
const saveCover = document.querySelector('#save-cover');
const subtitleSettings = document.querySelector('#subtitle-settings');
const subtitleLanguage = document.querySelector('#subtitle-language');
const saveSubtitle = document.querySelector('#save-subtitle');
const submitButton = form.querySelector('button[type="submit"]');
const qualityOptions = document.querySelector('#quality-options');
const submitLabel = document.querySelector('#submit-label');
const queuePanel = document.querySelector('#download-queue');
const queueList = document.querySelector('#queue-list');
const queueTemplate = document.querySelector('#queue-item');
const queueMessage = document.querySelector('#queue-message');
const clearQueue = document.querySelector('#clear-queue');
const saveQueueArchive = document.querySelector('#save-queue-archive');
const archiveStatus = document.querySelector('#archive-status');
const outputFolderControls = document.querySelector('#output-folder-controls');
const chooseFolder = document.querySelector('#choose-output-folder');
const currentFolder = document.querySelector('#output-folder-current');
const folderStatus = document.querySelector('#output-folder-status');
const pauseQueue = document.querySelector('#pause-queue');
const queueSummary = document.querySelector('#queue-summary');
const restorePermissionRow = document.querySelector('#restore-permission-row');
const restorePermission = document.querySelector('#restore-permission');
const rememberHistory = document.querySelector('#remember-history');
const rememberQueue = document.querySelector('#remember-queue');
const privacyStatus = document.querySelector('#privacy-status');
const batchPanel = document.querySelector('#batch-panel');
const batchLinks = document.querySelector('#batch-links');
const batchSubmit = document.querySelector('#batch-submit');
const batchMessage = document.querySelector('#batch-message');
const permission = form.querySelector('[name="permission"]');
const downloadToken = form.querySelector('[name="download_token"]').value;
const activeDownloadKey = 'soundgrab.activeDownload';
const queue = [];
const queueLimit = 5;
const historyPanel = document.querySelector('#recent-downloads');
const historyList = document.querySelector('#history-list');
const historyKey = 'soundgrab.recentDownloads';
const waitingKey = 'soundgrab.waitingQueue';
const historyPreference = 'soundgrab.rememberHistory';
const queuePreference = 'soundgrab.rememberQueue';
const historyLimit = 5;
const canonicalVideo = /^https:\/\/www\.(?:youtube\.com\/watch\?v=[A-Za-z0-9_-]{11}|instagram\.com\/(?:p|reel|tv)\/[A-Za-z0-9_-]{5,30}\/)$/;
let timer;
let pending;
let activeJob;
let queuePaused = false;
let leaveWarningActive = false;
let previewUrl;
let previewPlatform;
let mode = 'audio';
let outputFolder = null;
let archiveSaving = false;
const videoQualityKey = /^[1-9][0-9]{0,3}:(?:0|[1-9][0-9]{0,2}(?:\.[0-9]{1,3})?)$/;
const subtitleKey = /^(?:manual|auto):[A-Za-z0-9_-]{1,40}$/;

function readLocal(key) {
  try {
    return localStorage.getItem(key);
  } catch {
    return null;
  }
}

function writeLocal(key, value) {
  try {
    if (value === null) localStorage.removeItem(key);
    else localStorage.setItem(key, value);
    return true;
  } catch {
    privacyStatus.textContent = 'Tarayıcı yerel depolamaya izin vermedi.';
    return false;
  }
}

rememberHistory.checked = (readLocal(historyPreference) ?? (readLocal(historyKey) ? 'on' : 'off')) === 'on';
rememberQueue.checked = readLocal(queuePreference) === 'on';
document.querySelector('#privacy-options').hidden = false;

function readHistory() {
  try {
    const entries = rememberHistory.checked ? JSON.parse(readLocal(historyKey)) : null;
    return Array.isArray(entries) ? entries.filter(entry => entry &&
      typeof entry.url === 'string' && canonicalVideo.test(entry.url) &&
      typeof entry.filename === 'string').slice(0, historyLimit) : [];
  } catch {
    return [];
  }
}

let recentDownloads = readHistory();

function renderHistory() {
  historyList.replaceChildren();
  historyPanel.hidden = recentDownloads.length === 0;
  for (const entry of recentDownloads) {
    const item = document.createElement('li');
    const button = document.createElement('button');
    button.type = 'button';
    button.textContent = entry.filename;
    button.addEventListener('click', () => {
      url.value = entry.url;
      url.dispatchEvent(new Event('input', {bubbles: true}));
      url.focus();
    });
    item.append(button);
    historyList.append(item);
  }
}

function saveHistory(entries) {
  recentDownloads = entries;
  writeLocal(historyKey, rememberHistory.checked && entries.length ? JSON.stringify(entries) : null);
  renderHistory();
}

document.querySelector('#clear-history').addEventListener('click', () => {
  saveHistory([]);
  url.focus();
});
renderHistory();

function canonicalizeForStorage(value) {
  let link;
  try {
    link = new URL(value.trim());
  } catch {
    return null;
  }
  if (link.protocol !== 'https:' || link.username || link.password || link.port) return null;
  let id;
  if (['instagram.com', 'www.instagram.com'].includes(link.hostname)) {
    const post = link.pathname.match(/^\/(p|reels?|tv)\/([A-Za-z0-9_-]{5,30})\/?$/);
    return post ? `https://www.instagram.com/${post[1] === 'reels' ? 'reel' : post[1]}/${post[2]}/` : null;
  }
  if (link.hostname === 'youtu.be') {
    id = link.pathname.match(/^\/([A-Za-z0-9_-]{11})\/*$/)?.[1];
  } else if (['youtube.com', 'www.youtube.com', 'm.youtube.com', 'music.youtube.com'].includes(link.hostname)) {
    if (link.pathname === '/watch' && link.searchParams.getAll('v').length === 1) {
      id = link.searchParams.get('v');
    } else {
      id = link.pathname.match(/^\/(?:shorts|live|embed|v)\/([A-Za-z0-9_-]{11})\/*$/)?.[1];
    }
  }
  return /^[A-Za-z0-9_-]{11}$/.test(id ?? '') ? `https://www.youtube.com/watch?v=${id}` : null;
}

function queueSettingsToStore(settings) {
  if (!settings || typeof settings.url !== 'string') return null;
  if (!['mp3', 'm4a', 'flac', 'wav', 'mp4', 'video_zip', 'jpg', 'srt'].includes(settings.format)) return null;
  const link = canonicalizeForStorage(settings.url);
  if (!link) return null;
  const isVideo = ['mp4', 'video_zip'].includes(settings.format);
  const quality = isVideo || ['mp3', 'srt'].includes(settings.format) ? settings.quality : null;
  if (settings.format === 'mp3' && !['128', '192', '320'].includes(quality)) return null;
  if (isVideo && (typeof quality !== 'string' || !videoQualityKey.test(quality))) {
    if (settings.format !== 'mp4' || quality !== 'source' || !link.startsWith('https://www.instagram.com/')) return null;
  }
  if (settings.format === 'srt' && (typeof quality !== 'string' || !subtitleKey.test(quality))) return null;
  return {url: link, format: settings.format, quality};
}

function saveWaitingQueue() {
  const entries = rememberQueue.checked
    ? queue.map(job => queueSettingsToStore(job.settings)).filter(Boolean)
    : [];
  writeLocal(waitingKey, entries.length ? JSON.stringify(entries) : null);
}

function restoreWaitingQueue() {
  if (!rememberQueue.checked) return;
  let entries;
  try {
    entries = JSON.parse(readLocal(waitingKey));
  } catch {
    return;
  }
  if (!Array.isArray(entries)) return;
  for (const settings of entries.slice(0, queueLimit)) {
    const safe = queueSettingsToStore(settings);
    if (safe) addDownload(safe);
  }
  if (queue.length) {
    queuePaused = true;
    restorePermission.checked = false;
    updateQueueControls();
  }
}

rememberHistory.addEventListener('change', () => {
  privacyStatus.textContent = '';
  writeLocal(historyPreference, rememberHistory.checked ? 'on' : 'off');
  saveHistory(recentDownloads);
});
rememberQueue.addEventListener('change', () => {
  privacyStatus.textContent = '';
  writeLocal(queuePreference, rememberQueue.checked ? 'on' : null);
  saveWaitingQueue();
});
document.querySelector('#clear-local-data').addEventListener('click', () => {
  privacyStatus.textContent = 'Yerel kayıtlar silindi. Açık sekmedeki sıra korunur.';
  rememberHistory.checked = false;
  rememberQueue.checked = false;
  writeLocal(historyPreference, null);
  writeLocal(queuePreference, null);
  saveHistory([]);
  saveWaitingQueue();
  rememberActiveDownload(null);
});

function formatDuration(seconds) {
  if (seconds === null) return 'Süre bilinmiyor';
  const hours = Math.floor(seconds / 3600);
  const minutes = Math.floor(seconds / 60) % 60;
  const rest = String(seconds % 60).padStart(2, '0');
  return hours ? `${hours}:${String(minutes).padStart(2, '0')}:${rest}` : `${minutes}:${rest}`;
}

function schedulePreview() {
  clearTimeout(timer);
  pending?.abort();
  pending = undefined;
  previewUrl = undefined;
  previewPlatform = undefined;
  preview.hidden = true;
  thumbnail.removeAttribute('src');
  status.textContent = '';
  renderVideoOptions([]);
  renderSubtitles([]);

  const value = url.value.trim();
  if (!value) return;
  if (!url.validity.valid) {
    status.textContent = 'Geçerli bir YouTube veya Instagram video bağlantısı gir.';
    return;
  }
  timer = setTimeout(() => loadPreview(value), 450);
}

async function loadPreview(value) {
  const controller = new AbortController();
  pending = controller;
  status.textContent = 'Video bilgileri yükleniyor…';
  const deadline = setTimeout(() => controller.abort(), 15000);

  try {
    const response = await fetch('/metadata', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({url: value, mode}),
      signal: controller.signal,
      cache: 'no-store',
    });
    const result = await response.json();
    if (pending !== controller || controller.signal.aborted) return;
    if (!response.ok) {
      status.textContent = result.error || 'Önizleme yüklenemedi.';
      return;
    }

    title.textContent = result.title;
    previewUrl = value;
    previewPlatform = result.platform ?? 'youtube';
    channel.textContent = result.channel || 'Kanal bilgisi yok';
    duration.textContent = formatDuration(result.duration);
    thumbnail.hidden = !result.thumbnail;
    if (result.thumbnail) thumbnail.src = result.thumbnail;
    preview.hidden = false;
    if (mode === 'video') {
      renderVideoOptions(result.qualities ?? [], true);
      renderSubtitles(result.subtitles ?? []);
    }
    status.textContent = 'Video önizlemesi hazır.';
  } catch {
    if (pending === controller) {
      status.textContent = controller.signal.aborted
        ? 'Önizleme zaman aşımına uğradı. Bağlantıyı tekrar gir.'
        : 'Önizleme yüklenemedi. Bağlantıyı tekrar gir.';
    }
  } finally {
    clearTimeout(deadline);
    if (pending === controller) pending = undefined;
  }
}

function qualityLabel(key) {
  if (key === 'source') return 'Kaynak kalitesi';
  const [resolution, fps] = key.split(':').map(Number);
  const label = resolution === 2160 ? '4K (2160p)' : `${resolution}p`;
  return fps > 0 ? `${label} · ${fps.toLocaleString('tr-TR')} FPS` : label;
}

function renderSubtitles(tracks) {
  subtitleLanguage.replaceChildren();
  for (const track of tracks) {
    const option = document.createElement('option');
    option.value = track.key;
    option.textContent = track.automatic ? `${track.name} (otomatik)` : track.name;
    subtitleLanguage.append(option);
  }
  subtitleSettings.hidden = mode !== 'video' || tracks.length === 0;
}

function renderVideoOptions(qualities, loaded = false) {
  videoQualityList.replaceChildren();
  const preferred = qualities.filter(item => item.resolution <= 1080).at(-1) ?? qualities[0];
  for (const quality of qualities) {
    const label = document.createElement('label');
    const input = document.createElement('input');
    const name = document.createElement('strong');
    const size = document.createElement('span');
    input.type = 'radio';
    input.name = 'video-quality';
    input.value = quality.key;
    input.checked = quality === preferred;
    name.textContent = qualityLabel(quality.key);
    size.textContent = quality.size === null ? 'Boyut bilinmiyor' :
      `${quality.estimated ? '~' : ''}${(quality.size / 1048576).toLocaleString('tr-TR', {maximumFractionDigits: 1})} MiB`;
    label.append(input, name, size);
    videoQualityList.append(label);
  }
  videoOptionsHint.textContent = qualities.length ? 'Tahmini boyutlar ~ ile gösterilir.' :
    loaded ? 'Bu video için uygun MP4 kalitesi bulunamadı.' : 'Kaliteleri görmek için video önizlemesini yükle.';
  updateSubmitLabel();
}

thumbnail.addEventListener('error', () => { thumbnail.hidden = true; });
url.addEventListener('input', () => {
  hint.textContent = '';
  schedulePreview();
});

paste.addEventListener('click', async () => {
  try {
    url.value = (await navigator.clipboard.readText()).trim();
    url.dispatchEvent(new Event('input', {bubbles: true}));
    hint.textContent = url.value ? 'Bağlantı yapıştırıldı.' : 'Pano boş.';
  } catch {
    hint.textContent = 'Panoya erişilemedi. Ctrl+V ile bağlantıyı yapıştır.';
  }
  url.focus();
});

function updateFormat() {
  const isVideo = mode === 'video';
  const isMp3 = !isVideo && format.value === 'mp3';
  document.querySelector('#audio-settings').hidden = isVideo;
  format.disabled = isVideo;
  qualityOptions.hidden = !isMp3;
  qualityOptions.disabled = !isMp3;
  videoSettings.hidden = !isVideo;
  videoSettings.disabled = !isVideo;
  batchPanel.hidden = isVideo;
  batchSubmit.hidden = isVideo || !batchPanel.open;
  form.classList.toggle('video-mode', isVideo);
  updateSubmitLabel();
}

function updateSubmitLabel() {
  const isVideo = mode === 'video';
  submitButton.disabled = isVideo && !videoQualityList.querySelector(':checked');
  const hasCover = isVideo && previewPlatform === 'youtube';
  saveCover.hidden = !hasCover;
  includeCover.disabled = !hasCover;
  includeCover.closest('label').hidden = !hasCover;
  if (!hasCover) includeCover.checked = false;
  const output = isVideo ? (includeCover.checked ? 'ZIP' : 'MP4') : format.value.toUpperCase();
  submitLabel.textContent = activeJob || queue.length ? `${output} sıraya ekle` : `${output} indir`;
}

for (const button of modeNavigation.querySelectorAll('[data-mode]')) {
  button.addEventListener('click', () => {
    if (mode === button.dataset.mode) return;
    mode = button.dataset.mode;
    for (const option of modeNavigation.querySelectorAll('[data-mode]')) {
      option.setAttribute('aria-pressed', String(option === button));
    }
    const video = mode === 'video';
    document.querySelector('#mode-heading').textContent = video ? 'Video indir' : 'Ses dönüştürücü';
    document.querySelector('#mode-description').textContent = video
      ? 'Videonun sunduğu kaliteyi seç ve istersen kapağını ekle.'
      : 'YouTube veya Instagram videosunu MP3, M4A, FLAC veya WAV olarak indir.';
    document.querySelector('#mode-note').textContent = video
      ? 'Büyük videolar ve ZIP dosyaları için yeterli disk alanı gerekir.'
      : 'Yüksek bit hızı, kaynak sesin kalitesini artırmaz.';
    updateFormat();
    schedulePreview();
  });
}
modeNavigation.hidden = false;
format.addEventListener('change', updateFormat);
includeCover.addEventListener('change', updateSubmitLabel);
saveCover.addEventListener('click', () => {
  if (!previewUrl || !permission.reportValidity()) return;
  addDownload({url: previewUrl, format: 'jpg', permission: 'on'});
  void runQueue();
});
saveSubtitle.addEventListener('click', () => {
  if (!previewUrl || !subtitleLanguage.value || !permission.reportValidity()) return;
  addDownload({url: previewUrl, format: 'srt', quality: subtitleLanguage.value, permission: 'on'});
  void runQueue();
});
updateFormat();

function showDownloadStage(job, stage, percent = null, message, transfer = {}) {
  job.row.dataset.stage = stage;
  const label = {
    preparing: 'İndirme hazırlanıyor…',
    downloading: 'İçerik indiriliyor…',
    converting: 'Dosya oluşturuluyor…',
    merging: 'Ses ve video birleştiriliyor…',
    packaging: 'Video ve kapak ZIP’e ekleniyor…',
    saving: 'Seçilen klasöre yazılıyor…',
    ready: 'Dosya hazır.',
  }[stage] ?? message;
  if (job.status.textContent !== label) job.status.textContent = label;
  job.progress.hidden = ['waiting', 'failed', 'expired', 'saved'].includes(stage);
  if (percent === null) {
    job.progress.removeAttribute('value');
  } else {
    job.progress.value = percent;
  }
  job.percent.textContent = percent === null ? '' : `%${percent}`;
  const metrics = [];
  if (stage === 'downloading') {
    if (Number.isFinite(transfer.speed) && transfer.speed > 0) {
      const mebibytes = transfer.speed >= 1048576;
      const value = transfer.speed / (mebibytes ? 1048576 : 1024);
      metrics.push(`${value.toLocaleString('tr-TR', {maximumFractionDigits: 1})} ${mebibytes ? 'MiB/sn' : 'KiB/sn'}`);
    }
    if (Number.isFinite(transfer.eta) && transfer.eta >= 0) {
      metrics.push(`Tahmini kalan ${formatDuration(transfer.eta)}`);
    }
  }
  job.transfer.textContent = metrics.join(' · ');
  job.transfer.hidden = metrics.length === 0;
}

function warnBeforeLeaving(event) {
  event.preventDefault();
  event.returnValue = true;
}

function updateQueueControls() {
  const hasWork = Boolean(activeJob) || queue.length > 0;
  if (hasWork !== leaveWarningActive) {
    if (hasWork) {
      window.addEventListener('beforeunload', warnBeforeLeaving);
    } else {
      window.removeEventListener('beforeunload', warnBeforeLeaving);
    }
    leaveWarningActive = hasWork;
  }
  if (!hasWork) queuePaused = false;
  restorePermissionRow.hidden = !queue.some(job => job.settings.permission !== 'on');
  pauseQueue.hidden = !hasWork;
  pauseQueue.textContent = queuePaused ? 'Sürdür' : 'Duraklat';
  const summary = hasWork
    ? [queuePaused ? 'Duraklatıldı' : '', activeJob ? '1 işleniyor' : '', `${queue.length} bekliyor`]
      .filter(Boolean).join(' · ')
    : '';
  if (queueSummary.textContent !== summary) queueSummary.textContent = summary;

  for (const [index, job] of queue.entries()) {
    job.up.disabled = index === 0;
    showDownloadStage(job, 'waiting', null, `Sıra ${index + 1}`);
  }
  updateSubmitLabel();
}

pauseQueue.addEventListener('click', () => {
  if (queuePaused && !restorePermissionRow.hidden) {
    if (!restorePermission.reportValidity()) return;
    for (const job of queue) job.settings.permission = 'on';
    restorePermission.checked = false;
  }
  queuePaused = !queuePaused;
  void runQueue();
});

const finishedRows = '[data-stage="ready"], [data-stage="failed"], [data-stage="expired"], [data-stage="saved"]';

clearQueue.addEventListener('click', () => {
  for (const row of queueList.querySelectorAll(finishedRows)) {
    if (row.dataset.jobId === readActiveDownload()) rememberActiveDownload(null);
    row.remove();
  }
  clearQueue.hidden = true;
  archiveStatus.textContent = '';
  updateArchiveLink();
  queuePanel.hidden = queueList.childElementCount === 0;
  url.focus();
});

function updateArchiveLink() {
  const ids = new URLSearchParams();
  const now = Date.now();
  for (const row of queueList.querySelectorAll('[data-stage="ready"]')) {
    if (Number(row.dataset.readyUntil) > now) ids.append('job', row.dataset.jobId);
  }
  saveQueueArchive.hidden = ids.size === 0;
  if (!saveQueueArchive.hidden) {
    saveQueueArchive.href = `/downloads/archive?${ids}`;
    saveQueueArchive.textContent = `Hazır dosyaları ZIP olarak kaydet (${ids.size})`;
  } else {
    saveQueueArchive.removeAttribute('href');
  }
  return ids;
}

saveQueueArchive.addEventListener('click', async event => {
  const ids = updateArchiveLink();
  if (!outputFolder && !saveQueueArchive.hidden) return;
  event.preventDefault();
  if (saveQueueArchive.hidden || archiveSaving) return;
  archiveSaving = true;
  archiveStatus.textContent = 'ZIP seçilen klasöre hazırlanıyor…';
  try {
    const result = await downloadRequest('/downloads/archive', {
      method: 'POST', headers: {'Content-Type': 'application/json', 'X-SoundGrab-Token': downloadToken},
      body: JSON.stringify({jobs: ids.getAll('job')}), signal: undefined,
    });
    archiveStatus.textContent = result.error || `Klasöre kaydedildi: ${result.saved_name}`;
  } catch (error) {
    archiveStatus.textContent = error.message;
  } finally {
    archiveSaving = false;
  }
});

function displayOutputFolder(folder) {
  outputFolder = folder || null;
  currentFolder.textContent = outputFolder || 'Tarayıcının indirme konumu';
  chooseFolder.textContent = outputFolder ? 'Klasörü değiştir' : 'Klasör seç';
}

chooseFolder.addEventListener('click', async () => {
  chooseFolder.disabled = true;
  folderStatus.textContent = 'Windows klasör seçme penceresini açıyor…';
  try {
    const result = await downloadRequest('/downloads/folder', {
      method: 'POST', headers: {'X-SoundGrab-Token': downloadToken}, signal: undefined,
    });
    if (result.error || result.cancelled) {
      folderStatus.textContent = result.error || '';
    } else {
      displayOutputFolder(result.folder);
      folderStatus.textContent = 'Yeni indirmeler bu klasöre kaydedilecek.';
    }
  } catch (error) {
    folderStatus.textContent = error.message;
  } finally {
    chooseFolder.disabled = false;
  }
});

async function loadOutputFolder() {
  chooseFolder.disabled = true;
  outputFolderControls.hidden = false;
  try {
    const result = await downloadRequest('/downloads/folder');
    if (!result.error) displayOutputFolder(result.folder);
  } catch {
    // Downloading through the browser remains available.
  } finally {
    chooseFolder.disabled = false;
  }
}

async function downloadRequest(path, options) {
  let response;
  try {
    response = await fetch(path, {cache: 'no-store', signal: AbortSignal.timeout(15000), ...options});
  } catch (error) {
    const unavailable = new Error(error.name === 'TimeoutError'
      ? 'SoundGrab zamanında yanıt vermedi. Biraz sonra tekrar dene.'
      : 'SoundGrab’a ulaşılamadı. Uygulamanın çalıştığını kontrol et.');
    unavailable.temporary = true;
    throw unavailable;
  }

  const result = await response.json().catch(() => null);
  if (!response.ok) {
    return {error: result?.error || `SoundGrab isteği tamamlayamadı (HTTP ${response.status}).`, httpStatus: response.status};
  }
  if (!result || typeof result !== 'object') throw new Error('SoundGrab geçerli bir yanıt vermedi.');
  return result;
}

function readActiveDownload() {
  try {
    return sessionStorage.getItem(activeDownloadKey);
  } catch {
    return null;
  }
}

function rememberActiveDownload(id) {
  try {
    if (id) sessionStorage.setItem(activeDownloadKey, id);
    else sessionStorage.removeItem(activeDownloadKey);
  } catch {
    // A browser can disable session storage.
  }
}

const delay = milliseconds => new Promise(resolve => setTimeout(resolve, milliseconds));

async function requestUntilConnected(job, path, options) {
  while (true) {
    try {
      const result = await downloadRequest(path, options);
      if (result.httpStatus !== 503 && result.httpStatus !== 502 && result.httpStatus !== 504) return result;
      showDownloadStage(job, 'connecting', null, result.error);
    } catch (error) {
      if (!error.temporary) throw error;
      showDownloadStage(job, 'connecting', null, 'Bağlantı bekleniyor. Aynı indirme yeniden kontrol edilecek.');
    }
    await delay(2000);
  }
}

function enqueue(job) {
  if (availableQueueSlots() === 0) {
    queueMessage.textContent = 'Kuyruk dolu. Yeni bağlantı eklemek için bir indirmenin bitmesini bekle.';
    return false;
  }
  queueMessage.textContent = '';
  queue.push(job);
  saveWaitingQueue();
  job.retry.hidden = true;
  job.remove.hidden = false;
  job.up.hidden = false;
  return true;
}

function availableQueueSlots() {
  return queueLimit - queue.length - Number(Boolean(activeJob));
}

async function processJob(job, existingId) {
  job.remove.hidden = true;
  job.up.hidden = true;
  showDownloadStage(job, 'preparing');
  let retryAllowed = false;
  let ready = false;
  const id = existingId ?? crypto.randomUUID().replaceAll('-', '');
  job.row.dataset.jobId = id;
  if (!existingId) rememberActiveDownload(id);
  try {
    if (!existingId) {
      const result = await requestUntilConnected(job, '/downloads', {
        method: 'POST',
        headers: {'Content-Type': 'application/json', 'X-SoundGrab-Token': downloadToken},
        body: JSON.stringify({...job.settings, id}),
      });
      if (result.error) throw new Error(result.error);
    }
    const path = `/downloads/${id}`;
    while (true) {
      const current = await requestUntilConnected(job, path);
      if (existingId && current.url && current.format) {
        job.settings = {url: current.url, format: current.format, quality: current.quality};
        labelJob(job, current.filename || current.url);
      }
      retryAllowed = ['failed', 'expired'].includes(current.stage) && current.retryable !== false;
      if (current.stage === 'expired') {
        showDownloadStage(job, current.saved_name ? 'saved' : 'expired', null,
          current.saved_name ? `Klasöre kaydedildi: ${current.saved_name}` : current.error);
        break;
      }
      if (current.error) throw new Error(current.error);
      showDownloadStage(job, current.stage, current.percent, undefined, current);
      if (current.stage === 'ready') {
        if (canonicalVideo.test(current.url) && typeof current.filename === 'string') {
          saveHistory([
            {url: current.url, filename: current.filename},
            ...recentDownloads.filter(entry => entry.url !== current.url),
          ].slice(0, historyLimit));
        }
        const remaining = Math.max(0, current.remaining);
        const minutes = Math.ceil(remaining / 60);
        job.status.textContent = current.saved_name ? `Klasöre kaydedildi: ${current.saved_name}` :
          current.save_error || `Dosya hazır. ${minutes} dk içinde kaydedebilirsin.`;
        job.save.href = `${path}/file`;
        job.save.hidden = Boolean(current.saved_name);
        job.row.dataset.readyUntil = String(Date.now() + remaining * 1000);
        updateArchiveLink();
        if (!existingId && !current.saved_name && !current.save_error) job.save.click();
        ready = true;
        setTimeout(() => {
          job.save.hidden = true;
          showDownloadStage(job, current.saved_name ? 'saved' : 'expired', null,
            current.saved_name ? `Klasöre kaydedildi: ${current.saved_name}` : 'Dosyanın saklama süresi doldu.');
          updateArchiveLink();
          if (readActiveDownload() === id) rememberActiveDownload(null);
        }, remaining * 1000);
        break;
      }
      await delay(750);
    }
  } catch (error) {
    showDownloadStage(job, 'failed', null, error.message);
    job.retry.hidden = !retryAllowed;
  } finally {
    if (!ready && readActiveDownload() === id) rememberActiveDownload(null);
    clearQueue.hidden = false;
  }
}

async function runQueue() {
  updateQueueControls();
  if (activeJob) return;
  while (!queuePaused && queue.length) {
    activeJob = queue.shift();
    saveWaitingQueue();
    updateQueueControls();
    await processJob(activeJob);
    activeJob = undefined;
    queueMessage.textContent = '';
  }
  updateQueueControls();
}

function createJob(settings) {
  const row = queueTemplate.content.firstElementChild.cloneNode(true);
  const job = {
    row,
    settings,
    status: row.querySelector('[role="status"]'),
    progress: row.querySelector('progress'),
    percent: row.querySelector('.queue-percent'),
    transfer: row.querySelector('.queue-transfer'),
    save: row.querySelector('.queue-save'),
    retry: row.querySelector('.queue-retry'),
    remove: row.querySelector('.queue-remove'),
    up: row.querySelector('.queue-up'),
  };
  job.remove.addEventListener('click', () => {
    const position = queue.indexOf(job);
    if (position === -1) return;
    queue.splice(position, 1);
    saveWaitingQueue();
    row.remove();
    queueMessage.textContent = '';
    updateQueueControls();
  });
  job.up.addEventListener('click', () => {
    const position = queue.indexOf(job);
    if (position < 1) return;
    const previous = queue[position - 1];
    queue[position - 1] = job;
    queue[position] = previous;
    queueList.insertBefore(row, previous.row);
    saveWaitingQueue();
    updateQueueControls();
    (job.up.disabled ? job.remove : job.up).focus();
  });
  job.retry.addEventListener('click', () => {
    if (enqueue(job)) {
      if (job.settings.permission !== 'on') queuePaused = true;
      clearQueue.hidden = !queueList.querySelector(finishedRows);
      queueList.append(row);
      void runQueue();
    }
  });
  return job;
}

function labelJob(job, name) {
  job.row.querySelector('.queue-name').textContent = name;
  const type = job.settings.format === 'video_zip' ? 'MP4 + JPG · ZIP' : job.settings.format.toUpperCase();
  const isVideo = ['mp4', 'video_zip'].includes(job.settings.format);
  job.row.querySelector('.queue-format').textContent =
    isVideo && job.settings.quality ? `${type} · ${qualityLabel(job.settings.quality)}` :
      job.settings.format === 'srt' && job.settings.quality
        ? `SRT · ${job.settings.quality.split(':')[1].replace(/-orig$/, '')}` : type;
  job.progress.setAttribute('aria-label', `${name} indirme ilerlemesi`);
}

function addDownload(settings) {
  const job = createJob(settings);
  if (!enqueue(job)) return false;
  labelJob(job, previewUrl === settings.url.trim() ? title.textContent : settings.url);
  queuePanel.hidden = false;
  queueList.append(job.row);
  return true;
}

function formSettings() {
  const settings = Object.fromEntries(new FormData(form));
  delete settings.download_token;
  if (mode === 'video') {
    settings.format = includeCover.checked ? 'video_zip' : 'mp4';
    settings.quality = settings['video-quality'];
    delete settings['video-quality'];
  }
  return settings;
}

form.addEventListener('submit', event => {
  event.preventDefault();
  if (mode === 'video' && (previewUrl !== url.value.trim() || submitButton.disabled)) return;
  addDownload(formSettings());
  void runQueue();
});

batchPanel.addEventListener('toggle', () => {
  batchSubmit.hidden = mode !== 'audio' || !batchPanel.open;
});

batchSubmit.addEventListener('click', async () => {
  batchMessage.textContent = '';
  const links = batchLinks.value;
  if (!links.trim()) {
    batchMessage.textContent = 'Önce listeye bir YouTube veya Instagram bağlantısı yapıştır.';
    batchLinks.focus();
    return;
  }
  if (!permission.reportValidity()) return;

  const settings = formSettings();
  batchSubmit.disabled = true;
  batchLinks.readOnly = true;
  try {
    const result = await downloadRequest('/downloads/validate', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({links}),
    });
    if (result.error) {
      batchMessage.textContent = result.error;
      return;
    }
    const count = Math.min(availableQueueSlots(), result.urls.length);
    for (const link of result.urls.slice(0, count)) addDownload({...settings, url: link});

    const invalidLines = links.split('\n').filter((line, index) => result.invalid.includes(index));
    const remaining = result.urls.slice(count);
    batchLinks.value = [...invalidLines, ...remaining].join('\n');
    batchMessage.textContent = [
      `${count} bağlantı sıraya eklendi.`,
      result.duplicates ? `${result.duplicates} yinelenen bağlantı atlandı.` : '',
      invalidLines.length ? `${invalidLines.length} geçersiz satır düzeltmen için listede kaldı.` : '',
      remaining.length ? `${remaining.length} bağlantı için kuyrukta yer açılmasını bekle.` : '',
    ].filter(Boolean).join(' ');
    void runQueue();
  } catch (error) {
    batchMessage.textContent = error.message;
  } finally {
    batchSubmit.disabled = false;
    batchLinks.readOnly = false;
  }
});

async function reconnectDownload() {
  const id = readActiveDownload();
  if (!/^[a-f0-9]{32}$/.test(id ?? '')) return;
  const job = createJob({url: '', format: ''});
  labelJob(job, 'Önceki indirme');
  queuePanel.hidden = false;
  queueList.append(job.row);
  activeJob = job;
  updateQueueControls();
  await processJob(job, id);
  activeJob = undefined;
  void runQueue();
}

void reconnectDownload();
restoreWaitingQueue();
void loadOutputFolder();
