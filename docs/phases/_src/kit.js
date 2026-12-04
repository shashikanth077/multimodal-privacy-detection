// ---------- helpers ----------
const NS='http://www.w3.org/2000/svg';
function el(tag,a,p){const e=document.createElementNS(NS,tag);for(const k in a)e.setAttribute(k,a[k]);if(p)p.appendChild(e);return e}
function txt(p,x,y,s,cls,anchor){const t=el('text',{x,y,class:cls||'','text-anchor':anchor||'start'},p);t.textContent=s;return t}
const store={get(k,d){try{const v=localStorage.getItem(k);return v?JSON.parse(v):d}catch(e){return d}},set(k,v){try{localStorage.setItem(k,JSON.stringify(v))}catch(e){}}};
(function(){const b=document.getElementById('themeBtn');const t=store.get('theme',null);if(t)document.documentElement.dataset.theme=t;
 b.onclick=()=>{const cur=document.documentElement.dataset.theme||(matchMedia('(prefers-color-scheme: dark)').matches?'dark':'light');const n=cur==='dark'?'light':'dark';document.documentElement.dataset.theme=n;store.set('theme',n)}})();
function arrowDef(svg){const d=el('defs',{},svg);const m=el('marker',{id:svg.id+'-ar',viewBox:'0 0 10 10',refX:9,refY:5,markerWidth:7,markerHeight:7,orient:'auto-start-reverse'},d);el('path',{d:'M0,0 L10,5 L0,10 z',fill:'var(--muted)'},m);return `url(#${svg.id}-ar)`}
function box(svg,{x,y,w,h,t,s,cls},onClick){const g=el('g',{class:'node '+(cls||''),tabindex:0,role:'button','aria-label':t},svg);
 el('rect',{x,y,width:w,height:h,rx:9},g);txt(g,x+w/2,y+(s?h/2-3:h/2+5),t,'','middle').setAttribute('style','font-size:13.5px;font-weight:600');
 if(s)txt(g,x+w/2,y+h/2+14,s,'lbl','middle');
 if(onClick){g.addEventListener('click',()=>onClick(g));g.addEventListener('keydown',e=>{if(e.key==='Enter')onClick(g)})}return g}
function select(svg,g){svg.querySelectorAll('.node').forEach(n=>n.classList.remove('on'));g.classList.add('on')}

// ---------- kit v2 ----------
const Kit=(function(){
 const esc=s=>String(s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;');
 function cmdBlock(c){const where=c.where?`<span class="where">${c.where}</span>`:'';
  return `<div class="cmd"><div class="cmdbar">${where}<button class="copy" type="button">copy</button></div><pre>${esc(c.cmd)}</pre></div>`}
 function item(x){if(typeof x==='string')return `<li>${x}</li>`;
  return `<li>${x.text||''}${x.cmd?cmdBlock(x):''}</li>`}
 function steps(stages,key,diagrams){
  const main=document.getElementById('steps'),rail=document.getElementById('rail');
  const done=store.get(key+'-steps',{}),checks=store.get(key+'-checks',{});
  let total=0;
  stages.forEach(st=>{
   rail.insertAdjacentHTML('beforeend',`<h4>${st.title}</h4>`);
   main.insertAdjacentHTML('beforeend',`<h2 class="stage-h" id="${st.id}">${st.title}<small>${st.sub||''}</small></h2>`);
   st.steps.forEach(s=>{total++;const id='s'+s.n.replace('.','-');
    const meta=[`<span class="pill">${s.week}</span>`,`<span class="pill">${s.hours} h</span>`,
     ...(s.who||[]).map(w=>`<span class="pill ${/annotator|supervisor|you decide/i.test(w)?'human':'who'}">${w}</span>`),
     ...(s.tags||[]).map(t=>`<span class="pill ${t==='GPU'?'gpu':t==='gate'?'gate':/^after /.test(t)?'human':''}">${t==='after splits-v1'?'⏳ '+t:t}</span>`)].join(' ');
    let body='';
    if(s.goal)body+=`<h5>Goal</h5><p>${s.goal}</p>`;
    if(s.why)body+=`<h5>Why it matters</h5><p>${s.why}</p>`;
    if(s.before&&s.before.length)body+=`<h5>Before you start</h5><ul>${s.before.map(item).join('')}</ul>`;
    if(s.diagram)body+=`<div class="mini" id="dg-${id}"></div>`;
    if(s.do&&s.do.length)body+=`<h5>Do this</h5><ol>${s.do.map(item).join('')}</ol>`;
    if(s.expect)body+=`<h5>Expected result</h5><div class="expect">${s.expect.text?`<div>${s.expect.text}</div>`:''}${s.expect.pre?`<pre>${esc(s.expect.pre)}</pre>`:''}${s.expect.src?`<div class="src">${s.expect.src}</div>`:''}</div>`;
    if(s.checks&&s.checks.length)body+=`<h5>Done when</h5><div class="checks">${s.checks.map((c,k)=>{const ck=id+':'+k;return `<label><input type="checkbox" data-ck="${ck}" ${checks[ck]?'checked':''}><span>${c}</span></label>`}).join('')}</div>`;
    if(s.pitfalls&&s.pitfalls.length)body+=`<h5>Pitfalls</h5>${s.pitfalls.map(p=>`<div class="pitfall">⚠ ${p}</div>`).join('')}`;
    if(s.decisions&&s.decisions.length)body+=`<h5>Decisions</h5><p>${s.decisions.join(' · ')}</p>`;
    main.insertAdjacentHTML('beforeend',`<article class="step ${done[id]?'done':''}" id="${id}"><div class="step-head"><span class="n">${s.n}</span><div><h3>${s.title}</h3><div class="meta">${meta}</div></div>
     <button class="btn mark" data-step="${id}" aria-pressed="${!!done[id]}">${done[id]?'✓ Done':'Mark done'}</button></div><div class="step-body">${body}</div></article>`);
    rail.insertAdjacentHTML('beforeend',`<a href="#${id}" data-rail="${id}" class="${done[id]?'done':''}"><span class="num">${s.n}</span><span>${s.title}</span><span class="dot"></span></a>`);
    if(s.diagram&&diagrams[s.diagram])diagrams[s.diagram](document.getElementById('dg-'+id));
   })});
  main.addEventListener('click',e=>{const b=e.target.closest('button.mark');if(b){const id=b.dataset.step;done[id]=!done[id];store.set(key+'-steps',done);
    b.textContent=done[id]?'✓ Done':'Mark done';b.setAttribute('aria-pressed',done[id]);document.getElementById(id).classList.toggle('done',done[id]);
    rail.querySelector(`[data-rail="${id}"]`).classList.toggle('done',done[id]);progress()}
   const c=e.target.closest('button.copy');if(c){const t=c.closest('.cmd').querySelector('pre').textContent;
    (navigator.clipboard?navigator.clipboard.writeText(t):Promise.reject()).then(()=>{c.textContent='copied'},()=>{c.textContent='select ↓'});setTimeout(()=>c.textContent='copy',1500)}});
  main.addEventListener('change',e=>{const k=e.target.dataset&&e.target.dataset.ck;if(k){checks[k]=e.target.checked;store.set(key+'-checks',checks)}});
  function progress(){const n=Object.values(done).filter(Boolean).length;document.getElementById('pbar').style.width=(n/total*100)+'%';
   document.getElementById('ptext').textContent=`${n} of ${total} steps done`}
  progress();
  if('IntersectionObserver' in window){const io=new IntersectionObserver(es=>{es.forEach(en=>{if(en.isIntersecting){rail.querySelectorAll('a').forEach(a=>a.classList.toggle('cur',a.dataset.rail===en.target.id))}})},{rootMargin:'-40% 0px -55% 0px'});
   main.querySelectorAll('.step').forEach(s=>io.observe(s))}
 }
 function checklist(id,items,key){const box=document.getElementById(id);if(!box)return;const st=store.get(key,{});
  items.forEach((it,i)=>{const l=document.createElement('label');const c=document.createElement('input');c.type='checkbox';c.checked=!!st[i];
   l.appendChild(c);l.insertAdjacentHTML('beforeend',`<span class="t">${it}</span>`);if(c.checked)l.classList.add('done');
   c.onchange=()=>{st[i]=c.checked;store.set(key,st);l.classList.toggle('done',c.checked)};box.appendChild(l)})}
 function qbank(Q,key){const list=document.getElementById('qList');const rates=store.get(key,{});const cats=['All',...new Set(Q.map(q=>q[0]))];let filter='All';
  const f=document.getElementById('filters');cats.forEach(c=>{const b=document.createElement('button');b.className='btn';b.textContent=c;b.setAttribute('aria-pressed',c==='All');
   b.onclick=()=>{filter=c;f.querySelectorAll('button').forEach(x=>x.setAttribute('aria-pressed',x===b));render()};f.appendChild(b)});
  function card(q,i){const d=document.createElement('details');d.className='q';if(rates[i])d.dataset.rate=rates[i];
   d.innerHTML=`<summary><span class="n">Q${i+1}</span><span>${q[1]}</span><span class="pill cat">${q[0]}</span></summary><div class="a"><p>${q[2]}</p>${q[3]?`<p class="trap">⚠ Trap: ${q[3]}</p>`:''}<div class="row rate"><span class="muted">How well did you answer?</span><button class="btn" data-r="ok">✓ Confident</button><button class="btn" data-r="shaky">~ Shaky</button><button class="btn" data-r="">Clear</button></div></div>`;
   d.querySelectorAll('[data-r]').forEach(b=>b.onclick=()=>{const r=b.dataset.r;if(r)rates[i]=r;else delete rates[i];store.set(key,rates);if(r)d.dataset.rate=r;else delete d.dataset.rate;summary()});return d}
  function render(){list.innerHTML='';Q.forEach((q,i)=>{if(filter==='All'||q[0]===filter)list.appendChild(card(q,i))})}
  function summary(){const v=Object.values(rates);document.getElementById('rateSummary').textContent=`${v.filter(x=>x==='ok').length} confident · ${v.filter(x=>x==='shaky').length} shaky · ${Q.length-v.length} not yet rated`}
  document.getElementById('drillBtn').onclick=()=>{const pool=Q.map((q,i)=>i).filter(i=>rates[i]!=='ok');const pick=pool.length?pool:Q.map((q,i)=>i);const i=pick[Math.floor(Math.random()*pick.length)];
   const D=document.getElementById('drill');D.style.display='block';D.innerHTML='<p class="muted" style="margin-top:0">Random question (prefers ones not yet rated confident). Answer aloud, then open it.</p>';D.appendChild(card(Q[i],i))};
  render();summary()}
 return {steps,checklist,qbank,esc};
})();
