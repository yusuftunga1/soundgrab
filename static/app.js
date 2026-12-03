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
