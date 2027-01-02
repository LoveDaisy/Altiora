import { mountReading } from './reading.js';
import './navigation.css';

const mountains = [
  ['meili', '/', '梅里雪山'],
  ['gongga', '/gongga.html', '贡嘎'],
  ['namcha', '/namcha.html', '南迦巴瓦'],
];

// One navigation definition for all three independent entry points.
export function mountNavigation() {
  const header = document.querySelector('[data-altiora-nav]');
  if (!header) return;
  const { mountain, method } = header.dataset;
  mountReading(mountain);
  header.className = 'site-header';
  header.innerHTML = `<a class="site-brand" href="/">Altiora · 寻找高山</a>
    <nav aria-label="山名导航">${mountains.map(([id, href, name]) =>
      `<a href="${href}"${id === mountain ? ' aria-current="page"' : ''}>${name}</a>`).join('')}</nav>
    <a class="wonderloom-link" href="https://wonderloom.space/projects/altiora/">← Wonderloom</a><a class="method-link" href="${method}">数据与方法</a><a class="reading-jump reading-nav" href="#reading">文章·研究 ↗</a>`;
  const revealHash = () => {
    let id;
    try { id = decodeURIComponent(location.hash.slice(1)); } catch { return; }
    const target = document.getElementById(id);
    if (!target) return;
    for (let parent = target; parent; parent = parent.parentElement)
      if (parent.tagName === 'DETAILS') parent.open = true;
  };
  revealHash();
  window.addEventListener('hashchange', revealHash);
  // Hash links reveal their destination and provide a keyboard return path.
  header.querySelector('.method-link').addEventListener('click', () => {
    const target = document.querySelector(method);
    if (target?.tagName === 'DETAILS') target.open = true;
    if (target) {
      target.tabIndex = -1;
      target.focus({ preventScroll: true });
    }
  });
  document.querySelectorAll('[data-return-scene]').forEach(link => link.addEventListener('click', event => {
    event.preventDefault();
    const control = document.body.dataset.namchaMode === 'parallax'
      ? document.querySelector('#track-distance') ?? document.querySelector('#mode-parallax')
      : document.body.dataset.namchaMode === 'eyes' && !window.namcha?.ready
      ? document.querySelector('#legacy-retry:not([hidden])') ?? document.querySelector('#mode-eyes')
      : document.querySelector('#mode-overall, #station, #stations button[aria-pressed="true"]')
      ?? document.querySelector('#mountain');
    window.scrollTo(0, 0);
    control?.focus({ preventScroll: true });
    if (control) {
      const box = control.getBoundingClientRect();
      if (box.top < 8 || box.bottom > innerHeight - 8) control.scrollIntoView({ block: 'center' });
    }
    history.replaceState(null, '', location.pathname + location.search);
  }));
}
