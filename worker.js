const LOGIN = `<!doctype html><meta name=viewport content="width=device-width,initial-scale=1">
<title>Guild Glory</title>
<style>body{background:#0d1117;color:#c9d1d9;font:15px system-ui;display:grid;place-items:center;height:100vh;margin:0}
form{background:#161b22;border:1px solid #30363d;border-radius:10px;padding:28px;display:grid;gap:14px;width:280px}
input,button{font:inherit;padding:10px;border-radius:7px;border:1px solid #30363d;background:#0d1117;color:#c9d1d9}
button{background:#238636;border-color:#2ea043;cursor:pointer}</style>
<form method=post action=/login><b>Guild Glory</b>
<input type=password name=p placeholder="passphrase" autofocus required><button>Enter</button></form>`;

const APP = `<!doctype html><meta name=viewport content="width=device-width,initial-scale=1">
<title>Guild Glory</title>
<style>
*{box-sizing:border-box}body{background:#0d1117;color:#c9d1d9;font:14px/1.5 ui-monospace,monospace;margin:0;padding:18px;max-width:900px}
h1{font:600 18px system-ui;margin:0 0 16px}
.card{background:#161b22;border:1px solid #30363d;border-radius:10px;padding:16px;margin-bottom:16px}
.row{display:flex;gap:10px;flex-wrap:wrap;align-items:end}
label{display:grid;gap:5px;font-size:12px;color:#8b949e}
input,select,button{font:inherit;padding:8px;border-radius:7px;border:1px solid #30363d;background:#0d1117;color:#c9d1d9}
input[type=number]{width:90px}
button{background:#238636;border-color:#2ea043;cursor:pointer;font-family:system-ui;font-weight:600}
button:disabled{opacity:.5;cursor:not-allowed}
#log{background:#010409;border:1px solid #21262d;border-radius:8px;padding:12px;height:340px;overflow:auto;white-space:pre-wrap;font-size:12.5px;margin:0}
.j{display:flex;justify-content:space-between;padding:7px 0;border-bottom:1px solid #21262d;font-size:13px}
.j:last-child{border:0}.ok{color:#3fb950}.bad{color:#f85149}.run{color:#d29922}
</style>
<h1>Guild Glory</h1>
<div class=card><div class=row>
<label>Region<select id=region><option value=IND>IND</option><option value=BD>BD</option></select></label>
<label>Guild ID<input id=clan placeholder="optional" inputmode=numeric></label>
<label>Accounts<input id=acc type=number value=4 min=1 max=8></label>
<label>Matches each<input id=matches type=number value=3 min=1 max=20></label>
<button id=go>Start</button></div></div>
<div class=card><div id=list>loading…</div></div>
<div class=card><pre id=log>pick a job…</pre></div>
<script>
const $=s=>document.querySelector(s);let es=null,cur=null;
async function load(){
  const r=await fetch('/api/jobs');const j=await r.json();
  $('#list').innerHTML=j.length?j.map(x=>\`<div class=j data-id="\${x.id}"><span>\${x.id} · \${x.region} · \${x.accounts}a · \${x.matches}m</span><b class="\${x.status==='done'?'ok':x.status==='failed'?'bad':'run'}">\${x.status}</b></div>\`).join(''):'no jobs yet';
  document.querySelectorAll('.j').forEach(e=>e.onclick=()=>watch(e.dataset.id));
}
function watch(id){
  if(es)es.close();cur=id;$('#log').textContent='';es=new EventSource('/api/jobs/'+id+'/stream');
  es.onmessage=e=>{const l=$('#log');l.textContent+=e.data+'\\n';l.scrollTop=l.scrollHeight};
  es.onerror=()=>{es.close();load()};
}
$('#go').onclick=async()=>{
  $('#go').disabled=true;
  try{
    const r=await fetch('/api/jobs',{method:'POST',headers:{'content-type':'application/json'},
      body:JSON.stringify({region:$('#region').value,clan:$('#clan').value.trim(),
        accounts:+$('#acc').value,matches:+$('#matches').value})});
    if(!r.ok)throw new Error(await r.text());
    const {id}=await r.json();await load();watch(id);
  }catch(e){alert(e.message)}finally{$('#go').disabled=false}
};
load();setInterval(load,5000);
</script>`;

const html = b => new Response(b, {headers:{'content-type':'text/html;charset=utf-8'}});
const eq = (a,b) => a && b && a.length===b.length && a.split('').every((c,i)=>c===b[i]);

export default {
  async fetch(req, env) {
    const url = new URL(req.url);

    if (url.pathname === '/login' && req.method === 'POST') {
      const p = (await req.formData()).get('p') || '';
      if (!eq(p, env.PASS)) return new Response('wrong passphrase', {status:401});
      return new Response(null, {status:303, headers:{
        location:'/', 'set-cookie':`k=${env.PASS}; Path=/; HttpOnly; Secure; SameSite=Lax; Max-Age=2592000`}});
    }

    const authed = (req.headers.get('Cookie')||'').split(';').some(c=>eq(c.trim().replace(/^k=/,''), env.PASS));
    if (!authed) return url.pathname === '/' ? html(LOGIN) : new Response('unauthorized',{status:401});
    if (url.pathname === '/') return html(APP);
    if (url.pathname === '/logout') return new Response(null,{status:303,headers:{location:'/','set-cookie':'k=; Path=/; Max-Age=0'}});

    if (url.pathname.startsWith('/api/')) {
      const h = new Headers(req.headers);
      h.set('X-Auth', env.SECRET);
      h.delete('cookie');
      const up = new URL(url.pathname + url.search, env.UPSTREAM);
      return fetch(up, {method:req.method, headers:h,
        body:['GET','HEAD'].includes(req.method)?null:req.body, redirect:'manual'});
    }
    return new Response('not found',{status:404});
  }
};
