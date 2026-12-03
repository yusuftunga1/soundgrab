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
const qualityOptions = document.querySelector('#quality-options');
const submitLabel = document.querySelector('#submit-label');
const queuePanel = document.querySelector('#download-queue');
const queueList = document.querySelector('#queue-list');
const queueTemplate = document.querySelector('#queue-item');
const queueMessage = document.querySelector('#queue-message');
const clearQueue = document.querySelector('#clear-queue');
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
const queue = [];
const queueLimit = 5;
const historyPanel = document.querySelector('#recent-downloads');
const historyList = document.querySelector('#history-list');
const historyKey = 'soundgrab.recentDownloads';
const waitingKey = 'soundgrab.waitingQueue';
const historyPreference = 'soundgrab.rememberHistory';
const queuePreference = 'soundgrab.rememberQueue';
const historyLimit = 5;
const canonicalVideo = /^https:\/\/www\.youtube\.com\/watch\?v=[A-Za-z0-9_-]{11}$/;
let timer;
let pending;
let activeJob;
let queuePaused = false;
let leaveWarningActive = false;
let previewUrl;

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
  if (!['mp3', 'm4a', 'flac', 'wav'].includes(settings.format)) return null;
  const link = canonicalizeForStorage(settings.url);
  if (!link) return null;
  const quality = settings.format === 'mp3' ? settings.quality : null;
  if (settings.format === 'mp3' && !['128', '192', '320'].includes(quality)) return null;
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
  preview.hidden = true;
  thumbnail.removeAttribute('src');
  status.textContent = '';

  const value = url.value.trim();
  if (!value) return;
  if (!url.validity.valid) {
    status.textContent = 'Geçerli bir YouTube video bağlantısı gir.';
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
      body: JSON.stringify({url: value}),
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
    channel.textContent = result.channel || 'Kanal bilgisi yok';
    duration.textContent = formatDuration(result.duration);
    thumbnail.hidden = false;
    thumbnail.src = result.thumbnail;
    preview.hidden = false;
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
  const isMp3 = format.value === 'mp3';
  qualityOptions.hidden = !isMp3;
  qualityOptions.disabled = !isMp3;
  updateSubmitLabel();
}

function updateSubmitLabel() {
  submitLabel.textContent = activeJob || queue.length ? 'Sıraya ekle' : `${format.value.toUpperCase()} indir`;
}

format.addEventListener('change', updateFormat);
updateFormat();

function showDownloadStage(job, stage, percent = null, message) {
  job.row.dataset.stage = stage;
  const label = {
    preparing: 'İndirme hazırlanıyor…',
    downloading: 'Ses indiriliyor…',
    converting: 'Ses dosyası oluşturuluyor…',
    ready: 'Dosya hazır.',
  }[stage] ?? message;
  if (job.status.textContent !== label) job.status.textContent = label;
  job.progress.hidden = stage === 'waiting' || stage === 'failed';
  if (percent === null) {
    job.progress.removeAttribute('value');
  } else {
    job.progress.value = percent;
  }
  job.percent.textContent = percent === null ? '' : `%${percent}`;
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

clearQueue.addEventListener('click', () => {
  for (const row of queueList.querySelectorAll('[data-stage="ready"], [data-stage="failed"]')) {
    row.remove();
  }
  clearQueue.hidden = true;
  queuePanel.hidden = queueList.childElementCount === 0;
  url.focus();
});

async function downloadRequest(path, options) {
  let response;
  try {
    response = await fetch(path, {cache: 'no-store', signal: AbortSignal.timeout(15000), ...options});
  } catch (error) {
    throw new Error(error.name === 'TimeoutError'
      ? 'SoundGrab zamanında yanıt vermedi. Biraz sonra tekrar dene.'
      : 'SoundGrab’a ulaşılamadı. Uygulamanın çalıştığını kontrol et.');
  }

  const result = await response.json().catch(() => null);
  if (!response.ok) {
    return {error: result?.error || `SoundGrab isteği tamamlayamadı (HTTP ${response.status}).`};
  }
  if (!result || typeof result !== 'object') throw new Error('SoundGrab geçerli bir yanıt vermedi.');
  return result;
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

async function processJob(job) {
  job.remove.hidden = true;
  job.up.hidden = true;
  showDownloadStage(job, 'preparing');
  let retryAllowed = false;
  try {
    const result = await downloadRequest('/downloads', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify(job.settings),
    });
    if (result.error) throw new Error(result.error);

    const path = `/downloads/${encodeURIComponent(result.id)}`;
    while (true) {
      await new Promise(resolve => setTimeout(resolve, 750));
      const current = await downloadRequest(path);
      retryAllowed = current.stage === 'failed' && current.retryable !== false;
      if (current.error) throw new Error(current.error);
      showDownloadStage(job, current.stage, current.percent);
      if (current.stage === 'ready') {
        if (canonicalVideo.test(result.url) && typeof current.filename === 'string') {
          saveHistory([
            {url: result.url, filename: current.filename},
            ...recentDownloads.filter(entry => entry.url !== result.url),
          ].slice(0, historyLimit));
        }
        job.save.href = `${path}/file`;
        job.save.hidden = false;
        job.save.click();
        break;
      }
    }
  } catch (error) {
    showDownloadStage(job, 'failed', null, error.message);
    job.retry.hidden = !retryAllowed;
  } finally {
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

function addDownload(settings) {
  const row = queueTemplate.content.firstElementChild.cloneNode(true);
  const job = {
    row,
    settings,
    status: row.querySelector('[role="status"]'),
    progress: row.querySelector('progress'),
    percent: row.querySelector('.queue-percent'),
    save: row.querySelector('.queue-save'),
    retry: row.querySelector('.queue-retry'),
    remove: row.querySelector('.queue-remove'),
    up: row.querySelector('.queue-up'),
  };
  if (!enqueue(job)) return false;
  const name = previewUrl === settings.url.trim() ? title.textContent : settings.url;
  row.querySelector('.queue-name').textContent = name;
  row.querySelector('.queue-format').textContent = settings.format.toUpperCase();
  job.progress.setAttribute('aria-label', `${name} indirme ilerlemesi`);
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
      clearQueue.hidden = !queueList.querySelector('[data-stage="ready"], [data-stage="failed"]');
      queueList.append(row);
      void runQueue();
    }
  });
  queuePanel.hidden = false;
  queueList.append(row);
  return true;
}

form.addEventListener('submit', event => {
  event.preventDefault();
  addDownload(Object.fromEntries(new FormData(form)));
  void runQueue();
});

batchPanel.hidden = false;
batchPanel.addEventListener('toggle', () => {
  batchSubmit.hidden = !batchPanel.open;
});

batchSubmit.addEventListener('click', async () => {
  batchMessage.textContent = '';
  const links = batchLinks.value;
  if (!links.trim()) {
    batchMessage.textContent = 'Önce listeye bir YouTube bağlantısı yapıştır.';
    batchLinks.focus();
    return;
  }
  if (!permission.reportValidity()) return;

  const settings = Object.fromEntries(new FormData(form));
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
restoreWaitingQueue();
