import contract from '../public/article-links.json';
const notes = {
  meili:'第二篇的 70° 纹理模拟与本站针孔示意渲染不同；整体填谷 100% 随曲率变形，不等同文章 flat_to_eye 的平地。文章山墙按 ±50°、14–29 km 分区；本站 W/T 为 ±30° 内量线以上的连续宽／总宽，不能互换数值。',
  gongga:'文章第二篇比较 +175/+185 m（相隔 10 m）；本站为 25 m 离散站，用 +175 → +200 观察。7508.9 m 仅是假设点，未拔高 DSM；角窗为正不保证峰尖可见。',
  namcha:'第一篇用标称 7782 m、R=6371 km、折射 k=0.13，并略去峰周 500 m；本站用 7354.9 m 表面代理、R=6371008.8 m、无折射，并检查近峰末段。两者的通视、高差与最优眼位不应混用。'
};
export function mountReading(mountain) {
  const config = contract.experiments[mountain];
  if (!config || document.querySelector('#reading')) return;
  const section=document.createElement('section');section.id='reading';section.className='article-reading';
  section.setAttribute('aria-label','阅读文章与实验条件');
  section.innerHTML=`<h2>带着实验回到文章</h2><ul>${config.links.map(([id,anchor])=>{
    const a=contract.articles.find(a=>a.id===id);
    return `<li><a data-article-return href="${a.url}#${anchor}">寻找高山（${['','一','二','三','四'][id]}）· ${a.sections[anchor]}</a></li>`;
  }).join('')}</ul><p>${notes[mountain]}</p><p><a href="/method.html#${config.method}">本站方法与本实验条件</a> · <a href="${contract.guide}">系列导读</a> · <a href="${contract.project}">项目介绍</a></p><p>四篇研究资料：${contract.articles.map(a=>`<a href="https://github.com/LoveDaisy/Altiora/blob/main/${a.research}">${["","一","二","三","四"][a.id]}</a>`).join(" · ")}</p>`;
  document.querySelector('main').append(section);
}

// Context links reuse the published contract; no second URL/anchor authority.
const contexts = {
  meili: {
    overall: [2, 'hidden-valley', '正文：澜沧江大峡谷', '比较同机位、同光照的原貌与填谷。半填约抬高718米；100%是沿曲率网格变形，文章的同高平地另有定义。'],
    local: [2, 'hidden-valley', '正文：看不见的深谷', '每个补丁都从未填谷的原始地形出发，不叠加整体填谷。原貌与挖填统一采用固定逐面诊断光照；与整体模式的颜色不可直接比较。'],
    wall: [2, 'mountain-wall', '正文：山墙有多宽', '三态保留整条穿峰切面与峰顶，比较真实两翼、降低两翼、抬宽两翼。抬宽也改变高度、坡度和雪色，并非只改宽度。本站量线指标与文章角域不同。'],
  },
  gongga: { default: [2, 'viewpoint-parallax', '正文：在哪里看山', notes.gongga] },
  namcha: {
    parallax: [2, 'viewpoint-parallax', '正文：在哪里看山', 'A、B瞄准同一表面代理，画幅与角尺度相同；各站地面+2米，眼睛的绝对高度与朝向也在变。这不是等高平移，不能把变化全部归于横移。'],
    eyes: [1, 'relative-height', '正文：相对高差', notes.namcha],
  },
};
export function setReadingContext(mountain, mode = 'default') {
  const [id, anchor, label, condition] = contexts[mountain][mode];
  const article = contract.articles.find(a => a.id === id);
  for (const root of document.querySelectorAll('[data-reading-context]')) {
    root.innerHTML = `<a data-context-article href="${article.url}#${anchor}">${label} ↗</a>
      <details><summary>本组比较条件与方法</summary><p>${condition}</p>
      <p><a href="/method.html#${contract.experiments[mountain].method}">方法与文章条件差异</a> · <a href="https://github.com/LoveDaisy/Altiora/blob/main/${article.research}">研究资料与复算</a></p></details>`;
  }
}
