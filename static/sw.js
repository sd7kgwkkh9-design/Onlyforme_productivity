// 앱 파일 저장소 (서비스 워커) — 열 때 받는 파일 수를 줄인다
//
// 저장하는 것: 지문 붙은 화면 파일(/static/…?v=…)과 글꼴(.woff2)만. 내용이 바뀌면 주소가 바뀌므로 오래 둬도 옛것이 섞이지 않는다.
// 저장하지 않는 것: 화면 HTML(/), /api/, 아이콘처럼 지문 없는 파일, 공유·구독·위젯 주소 — 늘 서버에서 받는다.
//   일정 같은 개인 데이터는 이 저장소에 절대 들어가지 않는다 (잠금·로그아웃과 부딪히지 않게).
// 브라우저의 보통 저장 공간(HTTP 캐시)은 아이폰이 수시로 비우지만, 이 저장소는 웬만해서는 지우지 않는다.
// 버전이 바뀌면 저장소 이름이 바뀌고 옛 저장소는 지운다. 이 파일은 /sw.js 주소로 나간다 (app.py).

const CACHE = 'onlyforme-assets-__VERSION__';

self.addEventListener('install', () => self.skipWaiting());

self.addEventListener('activate', (event) => {
  event.waitUntil((async () => {
    const old = (await caches.keys()).filter((name) => name.startsWith('onlyforme-assets-') && name !== CACHE);
    await Promise.all(old.map((name) => caches.delete(name)));
    await self.clients.claim();
  })());
});

function cacheable(request) {
  if (request.method !== 'GET') return false;
  const url = new URL(request.url);
  if (url.origin !== self.location.origin || !url.pathname.startsWith('/static/')) return false;
  return url.searchParams.has('v') || url.pathname.endsWith('.woff2');
}

self.addEventListener('fetch', (event) => {
  if (!cacheable(event.request)) return; // 나머지는 브라우저가 평소대로
  event.respondWith((async () => {
    const cache = await caches.open(CACHE);
    const hit = await cache.match(event.request);
    if (hit) return hit;
    const res = await fetch(event.request);
    if (res.ok && res.type === 'basic') event.waitUntil(cache.put(event.request, res.clone()));
    return res;
  })());
});
