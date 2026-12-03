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
const submit = form.querySelector('button[type="submit"]');
const format = document.querySelector('#audio-format');
const qualityOptions = document.querySelector('#quality-options');
const submitLabel = document.querySelector('#submit-label');
const downloadPanel = document.querySelector('#download-panel');
const downloadStatus = document.querySelector('#download-status');
const downloadProgress = document.querySelector('#download-progress');
const downloadLink = document.querySelector('#download-link');
const retryDownload = document.querySelector('#retry-download');
const historyPanel = document.querySelector('#recent-downloads');
const historyList = document.querySelector('#history-list');
const historyKey = 'soundgrab.recentDownloads';
const historyLimit = 5;
const canonicalVideo = /^https:\/\/www\.youtube\.com\/watch\?v=[A-Za-z0-9_-]{11}$/;
let timer;
let pending;

function readHistory() {
  try {
    const entries = JSON.parse(localStorage.getItem(historyKey));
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
  try {
    if (entries.length) {
      localStorage.setItem(historyKey, JSON.stringify(entries));
    } else {
      localStorage.removeItem(historyKey);
    }
  } catch {
    // Keep history usable for the current page when browser storage is unavailable.
  }
  renderHistory();
}

document.querySelector('#clear-history').addEventListener('click', () => {
  saveHistory([]);
  url.focus();
});
renderHistory();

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
    const query = new URLSearchParams({url: value});
    const response = await fetch(`/metadata?${query}`, {signal: controller.signal, cache: 'no-store'});
    const result = await response.json();
    if (pending !== controller || controller.signal.aborted) return;
    if (!response.ok) {
      status.textContent = result.error || 'Önizleme yüklenemedi.';
      return;
    }

    title.textContent = result.title;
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
  submitLabel.textContent = `${format.value.toUpperCase()} indir`;
}

format.addEventListener('change', updateFormat);
updateFormat();

function showDownloadStage(stage, percent, formatLabel) {
  const label = {
    preparing: 'İndirme hazırlanıyor…',
    downloading: 'Ses indiriliyor…',
    converting: `${formatLabel} dosyası oluşturuluyor…`,
    ready: `${formatLabel} dosyası hazır.`,
  }[stage];
  if (downloadStatus.textContent !== label) downloadStatus.textContent = label;
  if (percent === null) {
    downloadProgress.removeAttribute('value');
  } else {
    downloadProgress.value = percent;
  }
  document.querySelector('#download-percent').textContent = percent === null ? '' : `%${percent}`;
}

async function downloadRequest(path, options) {
  const response = await fetch(path, {cache: 'no-store', ...options});
  const result = await response.json();
  if (!response.ok) {
    return {error: result.error || 'İndirme başarısız. Tekrar dene.'};
  }
  return result;
}

function downloadSettings() {
  return JSON.stringify(Object.fromEntries(new FormData(form)));
}

form.addEventListener('input', () => { retryDownload.hidden = true; });
retryDownload.addEventListener('click', () => form.requestSubmit());

form.addEventListener('submit', async event => {
  event.preventDefault();
  if (submit.disabled) return;

  const formatLabel = format.value.toUpperCase();
  const settings = downloadSettings();
  submit.disabled = true;
  downloadPanel.hidden = false;
  downloadProgress.hidden = false;
  downloadLink.hidden = true;
  retryDownload.hidden = true;
  showDownloadStage('preparing', null, formatLabel);

  try {
    const result = await downloadRequest('/downloads', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: settings,
    });
    if (result.error) throw new Error(result.error);

    const path = `/downloads/${encodeURIComponent(result.id)}`;
    while (true) {
      await new Promise(resolve => setTimeout(resolve, 750));
      const current = await downloadRequest(path);
      if (current.stage === 'failed') retryDownload.hidden = settings !== downloadSettings();
      if (current.error) throw new Error(current.error);
      showDownloadStage(current.stage, current.percent, formatLabel);
      if (current.stage === 'ready') {
        if (canonicalVideo.test(result.url) && typeof current.filename === 'string') {
          saveHistory([
            {url: result.url, filename: current.filename},
            ...recentDownloads.filter(entry => entry.url !== result.url),
          ].slice(0, historyLimit));
        }
        downloadLink.href = `${path}/file`;
        downloadLink.textContent = `${formatLabel} dosyasını kaydet`;
        downloadLink.hidden = false;
        downloadLink.click();
        break;
      }
    }
  } catch (error) {
    showDownloadStage('preparing', null, formatLabel);
    downloadProgress.hidden = true;
    downloadStatus.textContent = error instanceof TypeError
      ? 'Sunucuya ulaşılamadı. SoundGrab’ın çalıştığını kontrol et.'
      : error.message;
  } finally {
    submit.disabled = false;
  }
});
