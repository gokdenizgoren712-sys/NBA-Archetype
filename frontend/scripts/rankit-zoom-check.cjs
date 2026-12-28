// RankIt yazı ölçeği kontrolü (scaling-plan.md Faz 2/6).
// Vite dev sunucusu 5179'da açıkken: node scripts/rankit-zoom-check.cjs <çıktı-klasörü> <etiket> <yüzde>
// Kök font-size'ı yüzdeye çeker (Android textZoom benzetimi: rem metin + rem kutular büyür),
// telefon ve qa/rankit.html ekranlarının görüntüsünü alır, kutusundan taşan metni raporlar.
const { chromium } = require('playwright');
const [,, out, tag, zoom] = process.argv;
const BASE='http://localhost:5179';
const detect = () => {
  const res=[]; const seen=new Set();
  for (const el of document.querySelectorAll('.rankit-app *')) {
    const cs=getComputedStyle(el); if (cs.display==='none'||cs.visibility==='hidden') continue;
    const r=el.getBoundingClientRect(); if (!r.width||!r.height) continue;
    const txt=[...el.childNodes].some(n=>n.nodeType===3&&n.textContent.trim());
    if (!txt) continue;
    if (cs.textOverflow==='ellipsis'||cs.webkitLineClamp!=='none') continue;
    const clipX=/(hidden|clip)/.test(cs.overflowX), clipY=/(hidden|clip)/.test(cs.overflowY);
    const ox=el.scrollWidth>el.clientWidth+1, oy=el.scrollHeight>el.clientHeight+1;
    // kendi kutusundan taşan metin (sabit yükseklik/genişlik)
    let bad='';
    if ((clipX&&ox)) bad='clipX'; else if (clipY&&oy) bad='clipY';
    else if (cs.height!=='auto' && oy && !/(auto|scroll)/.test(cs.overflowY)) bad='overflowY';
    else if (ox && !/(auto|scroll)/.test(cs.overflowX) && cs.whiteSpace==='nowrap') bad='overflowX';
    if (!bad) continue;
    const key=(el.className&&el.className.baseVal===undefined?String(el.className):el.tagName)+bad;
    if (seen.has(key)) continue; seen.add(key);
    res.push({bad, cls:String(el.className).slice(0,60)||el.tagName, text:el.textContent.trim().slice(0,40), sw:el.scrollWidth, cw:el.clientWidth, sh:el.scrollHeight, ch:el.clientHeight});
  }
  return {hscroll: document.documentElement.scrollWidth>innerWidth+1, items: res};
};
(async () => {
  const b = await chromium.launch();
  const ctx = await b.newContext({ viewport:{width:360,height:780}, isMobile:true, hasTouch:true });
  await ctx.addInitScript(z => document.addEventListener('DOMContentLoaded', () => { document.documentElement.style.fontSize = z + '%'; }), zoom);
  const p = await ctx.newPage(); const report={};
  const shot = async (name) => { await p.waitForTimeout(900); report[name]=await p.evaluate(detect); await p.screenshot({path:`${out}/${tag}-${name}.png`}); };
  await p.goto(BASE+'/rankit/app',{waitUntil:'networkidle'}).catch(()=>{}); await p.waitForTimeout(1500);
  await shot('home');
  await p.click('.ri-bottom-nav button:nth-child(2)').catch(()=>{}); await shot('discover');
  await p.click('.ri-bottom-nav button:nth-child(4)').catch(()=>{}); await shot('activity');
  await p.click('.ri-bottom-nav button:nth-child(5)').catch(()=>{}); await shot('profile');
  await p.click('.ri-bottom-nav button.rank').catch(()=>{}); await shot('ranksheet');
  await p.goto(BASE+'/qa/rankit.html',{waitUntil:'networkidle'}).catch(()=>{}); await p.waitForTimeout(1500);
  await p.click('text=390px preview').catch(()=>{}); await p.evaluate(()=>window.scrollTo(0,0));
  await shot('qa-cards');
  await p.click('text=Toggle profile 6b').catch(()=>{}); await shot('qa-profile');
  await p.click('text=Toggle profile 6b').catch(()=>{});
  await p.click('text=Open test match').catch(()=>{}); await shot('qa-match');
  await p.keyboard.press('Escape'); await p.waitForTimeout(400);
  await p.click('text=Open test search').catch(()=>{}); await shot('qa-search');
  require('fs').writeFileSync(`${out}/${tag}.json`, JSON.stringify(report,null,1));
  for (const [k,v] of Object.entries(report)) console.log(k, 'hscroll='+v.hscroll, 'issues='+v.items.length);
  await b.close();
})();
