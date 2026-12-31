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
