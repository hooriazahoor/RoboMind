const $=id=>document.getElementById(id), J=u=>fetch(u).then(r=>r.json());
document.addEventListener('pointermove',e=>document.querySelectorAll('.glass').forEach(c=>{const r=c.getBoundingClientRect();c.style.setProperty('--mx',e.clientX-r.left+'px');c.style.setProperty('--my',e.clientY-r.top+'px')}));
document.querySelectorAll('[data-n]').forEach(el=>{const n=+el.dataset.n;let i=0;const t=setInterval(()=>{el.textContent=++i;if(i>=n)clearInterval(t)},90)});
const glass=(tag,cls,html)=>{const d=document.createElement(tag);d.className='glass '+cls;d.innerHTML=html;return d};

J('/api/overview').then(({layers,scenarios,team})=>{
  const show=i=>{[...$('pipe').children].forEach((c,k)=>c.classList.toggle('on',k===i));const l=layers[i];
    $('detail').innerHTML=`<h3>${l.icon} ${l.name} <span class="tag">${l.tech}</span></h3><p style="margin:6px 0 10px">${l.text}</p>`+l.tags.map(t=>`<span class="tag">${t}</span>`).join('')};
  layers.forEach((l,i)=>{const b=glass('button','node',`<i>${l.icon}</i><br><b>${l.name}</b><small>${l.tech}</small>`);b.onclick=()=>show(i);$('pipe').append(b)});show(6);
  scenarios.forEach((s,i)=>{const b=glass('button','node',`<b>S${String(i+1).padStart(2,'0')} <span class="pill ${s[1]}">${s[1]}</span></b><small>${s[0]}</small>`);
    b.onclick=()=>{[...$('sc').children].forEach(c=>c.classList.remove('on'));b.classList.add('on');$('sd').innerHTML=`<h3>${s[0]}</h3><p style="margin:0">${s[2]}</p>`};$('sc').append(b)});
  $('sd').innerHTML='<p style="margin:0;color:var(--mut)">Select a scenario above.</p>';
  team.forEach(m=>$('tm').append(glass('div','',`<div class="av">${m[0][0]}</div><b>${m[0]}</b><br><small style="color:var(--mut)">2023-BS-AI-${m[1]}</small>`)));
});

// MDP lab (policy comes from Flask /api/mdp)
const IC={G:'🍵',H:'🔥',T:'🪜',C:'🔌',W:'💧'},AR=['↑','→','↓','←'],MV=[[-1,0],[0,1],[1,0],[0,-1]],TERM='GHTC';
let S=null,pos=[3,0],showV=false,timer;
const mv=(r,c,a)=>{const n=[r+MV[a][0],c+MV[a][1]];return n[0]<0||n[0]>3||n[1]<0||n[1]>5||S.map[n[0]][n[1]]==='#'?[r,c]:n};
function draw(){const g=$('g');g.innerHTML='';S.map.forEach((row,r)=>[...row].forEach((t,c)=>{
  const d=document.createElement('div'),v=S.V[r][c],rob=r===pos[0]&&c===pos[1];d.className='cell'+(t==='#'?' wall':'')+(rob?' rob':'');
  if(t!=='#'){const a=Math.min(Math.abs(v)/10,1)*.45;d.style.background=v>=0?`rgba(52,211,153,${a})`:`rgba(244,63,94,${a})`}
  let h=rob?'<span class="ic">🤖</span>':IC[t]?`<span class="ic">${IC[t]}</span>`:(t!=='#'&&S.pi[r][c]>=0?`<span class="ar">${AR[S.pi[r][c]]}</span>`:'');
  if(showV&&t!=='#')h+=`<span>${v.toFixed(1)}</span>`;d.innerHTML=h;g.append(d)}))}
async function solve(){clearInterval(timer);const g=$('gam').value,c=$('cost').value,s=$('slip').value;
  $('gv').textContent=g;$('cv').textContent=c;$('sv').textContent=s;
  S=await J(`/api/mdp?gamma=${g}&cost=${c}&slip=${s}`);draw();
  $('mout').innerHTML=`<span class="tag">Start value ≈ ${S.V[3][0]}</span><span class="tag">First move ${AR[S.pi[3][0]]||'-'}</span>`}
['gam','cost','slip'].forEach(i=>$(i).oninput=solve);
$('vals').onclick=()=>{showV=!showV;draw()};$('rst').onclick=()=>{clearInterval(timer);pos=[3,0];draw()};
$('run').onclick=()=>{clearInterval(timer);pos=[3,0];draw();let n=0;const sl=+$('slip').value;
  timer=setInterval(()=>{const t=S.map[pos[0]][pos[1]];if(TERM.includes(t)||n++>40)return clearInterval(timer);
    let a=S.pi[pos[0]][pos[1]];const x=Math.random();if(x<sl/2)a=(a+1)%4;else if(x<sl)a=(a+3)%4;pos=mv(...pos,a);draw()},450)};
solve();

// safe speed (Flask /api/speed)
async function speed(){const d=$('dist').value,r=$('risk').value,w=$('wet').value;
  $('dv').textContent=d+' m';$('rv').textContent=r;$('wv').textContent=w;
  const {speed:s,stop}=await J(`/api/speed?dist=${d}&risk=${r}&wet=${w}`);
  $('spd').textContent=s.toFixed(2)+' m/s';$('sb').style.width=s/.6*100+'%';
  const a=stop||s===0?'STOP':s<.3?'SLOW':'GO';$('act').className='pill '+a;$('act').textContent=a}
['dist','risk','wet'].forEach(i=>$(i).oninput=speed);speed();