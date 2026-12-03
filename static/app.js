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
const downloadPanel = document.querySelector('#download-panel');
const downloadStatus = document.querySelector('#download-status');
const downloadProgress = document.querySelector('#download-progress');
const downloadLink = document.querySelector('#download-link');
let timer;
let pending;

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
  hint.textContent = 'YouTube video bağlantısını gir.';
  schedulePreview();
});

paste.addEventListener('click', async () => {
  try {
    url.value = (await navigator.clipboard.readText()).trim();
    hint.textContent = url.value ? 'Bağlantı yapıştırıldı.' : 'Pano boş.';
    schedulePreview();
  } catch {
    hint.textContent = 'Panoya erişilemedi. Ctrl+V ile bağlantıyı yapıştır.';
  }
  url.focus();
});

const stageLabels = {
  preparing: 'İndirme hazırlanıyor…',
  downloading: 'Ses indiriliyor…',
  converting: 'MP3’e dönüştürülüyor…',
  ready: 'MP3 hazır.',
};

function showDownloadStage(stage, percent) {
  const label = stageLabels[stage];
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
  if (!response.ok || result.stage === 'failed') {
    return {error: result.error || 'İndirme başarısız. Tekrar dene.'};
  }
  return result;
}

form.addEventListener('submit', async event => {
  event.preventDefault();
  if (submit.disabled) return;

  submit.disabled = true;
  downloadPanel.hidden = false;
  downloadProgress.hidden = false;
  downloadLink.hidden = true;
  showDownloadStage('preparing', null);

  try {
    const result = await downloadRequest('/downloads', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify(Object.fromEntries(new FormData(form))),
    });
    if (result.error) throw new Error(result.error);

    const path = `/downloads/${encodeURIComponent(result.id)}`;
    while (true) {
      await new Promise(resolve => setTimeout(resolve, 750));
      const current = await downloadRequest(path);
      if (current.error) throw new Error(current.error);
      showDownloadStage(current.stage, current.percent);
      if (current.stage === 'ready') {
        downloadLink.href = `${path}/file`;
        downloadLink.hidden = false;
        downloadLink.click();
        break;
      }
    }
  } catch (error) {
    showDownloadStage('preparing', null);
    downloadProgress.hidden = true;
    downloadStatus.textContent = error instanceof TypeError
      ? 'Sunucuya ulaşılamadı. SoundGrab’ın çalıştığını kontrol et.'
      : error.message;
  } finally {
    submit.disabled = false;
  }
});
