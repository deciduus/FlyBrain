"""Live run monitor: a security-camera view of FlyBrain runs as they execute.

Stdlib only (no installs). Reads the JSON that the probes write into outputs/
as they run (the conditioning driver rewrites run.json after every arm, so arms
appear live), and serves a page that polls it. Run in any venv:

    .runtime/brain/venv/Scripts/python.exe scripts/live_dashboard.py

then open http://127.0.0.1:8770 . It shows the currently-running probe with its
arms ticking in, the latest resting vitals, and a feed of recent runs.
"""
from __future__ import annotations

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import glob
import json
import os
from pathlib import Path
import time

ROOT = Path(__file__).resolve().parents[1]
HOST, PORT = "127.0.0.1", 8770
ARM_ORDER = ["forward", "backward", "unpaired", "no_teacher_current", "frozen"]
ARM_LABEL = {"forward": "forward", "backward": "backward", "unpaired": "unpaired",
             "no_teacher_current": "no teacher", "frozen": "frozen"}


def _load(path: str):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return None


def _cond_summary(run_dir: str, r: dict) -> dict:
    cues = r.get("cue_types", {})
    base = r.get("baseline", {})
    arms = []
    for name in ARM_ORDER:
        arm = r.get("conditions", {}).get(name)
        if arm and "tests" in arm:
            arms.append({"name": ARM_LABEL[name], "done": True,
                         "A": round(arm["tests"].get("A", {}).get("mbon_response_spikes", 0.0), 1),
                         "B": round(arm["tests"].get("B", {}).get("mbon_response_spikes", 0.0), 1)})
        else:
            arms.append({"name": ARM_LABEL[name], "done": False, "A": None, "B": None})
    done = sum(1 for a in arms if a["done"])
    return {
        "kind": "conditioning", "id": os.path.basename(run_dir.rstrip("/\\")),
        "status": r.get("status", "?"), "rule": r.get("rule", ""),
        "cue_a": cues.get("A", "A"), "cue_b": cues.get("B", "B"),
        "baseline": {"A": round(base.get("A", {}).get("mbon_response_spikes", 0.0), 1),
                     "B": round(base.get("B", {}).get("mbon_response_spikes", 0.0), 1)} if base else None,
        "arms": arms, "progress": [done, len(arms)],
        "wall": round(r.get("wall_seconds", 0)) or None,
        "workers": r.get("workers"), "gpu": r.get("gpu_workers"),
    }


def _rest_summary(run_dir: str, r: dict) -> dict:
    rates = r.get("rates_hz_per_window", {})
    last = {k: (round(v[-1], 1) if v else None) for k, v in rates.items()
            if k in ("olfactory", "ALPN", "Kenyon_Cell", "PPL101", "MBON11", "all")}
    return {"kind": "long-rest", "id": os.path.basename(run_dir.rstrip("/\\")),
            "status": r.get("status", "?"), "vitals": last,
            "windows": len(next(iter(rates.values()), [])), "wall": round(r.get("wall_seconds", 0)) or None}


def _scan():
    entries = []
    for pat, kind in (("outputs/conditioning-probe-v2/*/run.json", "conditioning"),
                      ("outputs/long-rest/*/run.json", "long-rest"),
                      ("outputs/olfactory-route/*/run.json", "olfactory")):
        for path in glob.glob(str(ROOT / pat)):
            entries.append((os.path.getmtime(path), kind, os.path.dirname(path), path))
    entries.sort(reverse=True)
    now = time.time()
    active, recent = None, []
    for mtime, kind, run_dir, path in entries[:16]:
        r = _load(path)
        if r is None:
            continue
        if kind == "conditioning":
            s = _cond_summary(run_dir, r)
        elif kind == "long-rest":
            s = _rest_summary(run_dir, r)
        else:
            s = {"kind": "olfactory", "id": os.path.basename(run_dir), "status": r.get("status", "?")}
        s["age"] = round(now - mtime)
        live = s.get("status") not in ("complete", "technical_failure") or (now - mtime) < 25
        if active is None and live:
            s["live"] = True
            active = s
        else:
            recent.append(s)
    return {"active": active, "recent": recent[:8], "activity": _activity(),
            "walk": _walk(), "ts": time.strftime("%H:%M:%S")}


def _walk():
    """Live learn-to-walk session and recent history (forward mm per episode)."""
    out = {}
    cur = ROOT / "outputs/walk-learning/current.json"
    hist = ROOT / "outputs/walk-learning/history.json"
    out["current"] = _load(str(cur))
    try:
        out["history"] = json.loads(hist.read_text(encoding="utf-8"))[-6:][::-1] if hist.exists() else []
    except Exception:
        out["history"] = []
    return out


def _activity():
    try:
        import sys
        sys.path.insert(0, str(ROOT))
        from flybrain.runlog import tail
        return tail(20)
    except Exception:
        return []


PAGE = """<!doctype html><html lang=en><head><meta charset=utf-8>
<meta name=viewport content="width=device-width,initial-scale=1"><title>FlyBrain Live</title>
<link rel=preconnect href=https://fonts.googleapis.com><link rel=preconnect href=https://fonts.gstatic.com crossorigin>
<link rel=stylesheet href="https://fonts.googleapis.com/css2?family=Fraunces:opsz,wght@9..144,600;9..144,900&family=IBM+Plex+Mono:wght@400;500&family=IBM+Plex+Sans:wght@400;500;600&display=swap">
<style>
:root{--bg:#0d1219;--panel:#141c27;--panel2:#1b2531;--line:#28323f;--ink:#e6edf6;--soft:#93a3b8;--quiet:#5d6d81;
--sensory:#3ac6df;--teacher:#f0a94a;--learned:#f0709e;--good:#54d68a;--mono:"IBM Plex Mono",monospace}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font-family:"IBM Plex Sans",system-ui,sans-serif;
font-variant-numeric:tabular-nums}.wrap{max-width:960px;margin:0 auto;padding:22px 20px 60px}
h1{font-family:Fraunces,serif;font-weight:900;font-size:clamp(26px,5vw,40px);margin:0;letter-spacing:-.02em}
.head{display:flex;align-items:baseline;justify-content:space-between;flex-wrap:wrap;gap:10px;border-bottom:1px solid var(--line);padding-bottom:16px}
.rec{display:inline-flex;align-items:center;gap:8px;font-family:var(--mono);font-size:13px;color:var(--quiet)}
.dot{width:9px;height:9px;border-radius:50%;background:var(--quiet)}
.dot.on{background:var(--learned);animation:pulse 1.4s infinite}
@keyframes pulse{0%,100%{opacity:1}50%{opacity:.25}}
.eyebrow{font-family:var(--mono);text-transform:uppercase;letter-spacing:.16em;font-size:11.5px;color:var(--sensory)}
.now{margin-top:22px;background:var(--panel);border:1px solid var(--line);border-radius:16px;padding:22px;box-shadow:0 12px 40px rgba(0,0,0,.35)}
.now.idle{opacity:.7}
.now h2{font-family:Fraunces,serif;font-weight:600;font-size:22px;margin:6px 0 2px}
.meta{font-family:var(--mono);font-size:12.5px;color:var(--soft);display:flex;gap:14px;flex-wrap:wrap;margin-top:4px}
.arms{margin-top:18px;display:grid;gap:8px}
.arm{display:grid;grid-template-columns:120px 1fr auto;align-items:center;gap:14px;background:var(--panel2);
border:1px solid var(--line);border-radius:10px;padding:11px 14px}
.arm .nm{font-weight:600;font-size:14px}
.arm .track{height:22px;position:relative;border-radius:6px;background:#0c1017;overflow:hidden}
.arm .ba,.arm .bb{position:absolute;top:3px;height:8px;border-radius:4px}
.arm .ba{top:3px;background:var(--sensory)}.arm .bb{top:12px;background:color-mix(in srgb,var(--sensory) 45%,var(--quiet))}
.arm .val{font-family:var(--mono);font-size:13px;color:var(--soft);white-space:nowrap}
.arm.pending{opacity:.5}.arm.pending .val{color:var(--quiet)}
.arm.key{border-color:color-mix(in srgb,var(--learned) 55%,var(--line))}
.spin{width:13px;height:13px;border:2px solid var(--line);border-top-color:var(--teacher);border-radius:50%;display:inline-block;animation:sp .8s linear infinite}
@keyframes sp{to{transform:rotate(360deg)}}
.vitals{display:flex;flex-wrap:wrap;gap:10px;margin-top:14px}
.vit{background:var(--panel2);border:1px solid var(--line);border-radius:10px;padding:9px 13px}
.vit .n{font-family:Fraunces,serif;font-size:20px;font-weight:600}.vit .l{font-size:11px;color:var(--soft)}
.feed{margin-top:30px}.feed h3{font-family:var(--mono);text-transform:uppercase;letter-spacing:.14em;font-size:12px;color:var(--quiet);font-weight:500}
.row{display:grid;grid-template-columns:auto 1fr auto;gap:14px;align-items:center;padding:12px 4px;border-bottom:1px solid var(--line)}
.tag{font-family:var(--mono);font-size:11px;padding:3px 8px;border-radius:6px;border:1px solid var(--line);color:var(--soft)}
.tag.c{color:var(--learned)}.tag.r{color:var(--sensory)}.tag.o{color:var(--teacher)}
.row .desc{font-size:14px;color:var(--ink)}.row .desc small{color:var(--quiet);font-family:var(--mono)}
.st{font-family:var(--mono);font-size:12px}.st.ok{color:var(--good)}.st.run{color:var(--teacher)}
.legend{font-family:var(--mono);font-size:11.5px;color:var(--quiet);margin-top:8px}
</style></head><body><div class=wrap>
<div class=head><div><div class=eyebrow>Virtual fly &middot; run monitor</div><h1>FlyBrain Live</h1></div>
<div class=rec><span class=dot id=dot></span><span id=clock>&mdash;</span></div></div>
<div id=now></div>
<div id=walk></div>
<div class=feed><h3>Backend activity &middot; live</h3><div id=activity></div></div>
<div class=feed><h3>Recent runs</h3><div id=feed></div></div>
</div>
<script>
const $=s=>document.querySelector(s), MAXA=36;
function bar(v){return v==null?0:Math.max(1,Math.min(100,v/MAXA*100));}
function armRow(a){
  const done=a.done, key=a.name==="forward";
  return `<div class="arm ${done?'':'pending'} ${key?'key':''}">
    <div class=nm>${a.name}</div>
    <div class=track>${done?`<span class=ba style="width:${bar(a.A)}%"></span><span class=bb style="width:${bar(a.B)}%"></span>`:''}</div>
    <div class=val>${done?`A ${a.A.toFixed(0)} &middot; B ${a.B.toFixed(0)}`:'<span class=spin></span> waiting'}</div></div>`;
}
function renderNow(a){
  const el=$("#now");
  if(!a){el.className="now idle";el.innerHTML="<div class=eyebrow>idle</div><h2>No run in flight</h2><div class=meta>Start a probe and it appears here live.</div>";return;}
  if(a.kind==="conditioning"){
    const live=a.live;
    el.className="now";
    el.innerHTML=`<div class=eyebrow>${live?'now running':'last run'} &middot; conditioning</div>
      <h2>${a.cue_a} vs ${a.cue_b}${live?' &nbsp;<span class=spin></span>':''}</h2>
      <div class=meta><span>${a.rule}</span><span>arms ${a.progress[0]}/${a.progress[1]}</span>
        ${a.baseline?`<span>baseline A ${a.baseline.A} &middot; B ${a.baseline.B}</span>`:''}
        ${a.workers?`<span>${a.workers} workers${a.gpu?` +${a.gpu} gpu`:''}</span>`:''}${a.wall?`<span>${a.wall}s</span>`:''}</div>
      <div class=arms>${a.arms.map(armRow).join('')}</div>
      <div class=legend>bars: read-out response to odor A (bright) and B (dim), shorter = more forgotten</div>`;
  } else if(a.kind==="long-rest"){
    const v=a.vitals||{};
    const cell=(k,l)=>v[k]==null?'':`<div class=vit><span class=n>${v[k]}</span><span class=l>${l} Hz</span></div>`;
    el.className="now";
    el.innerHTML=`<div class=eyebrow>${a.live?'now running':'last run'} &middot; resting vitals</div>
      <h2>Brain at rest${a.live?' &nbsp;<span class=spin></span>':''}</h2>
      <div class=meta><span>window ${a.windows}</span>${a.wall?`<span>${a.wall}s</span>`:''}</div>
      <div class=vitals>${cell('olfactory','receptors')}${cell('ALPN','projection')}${cell('Kenyon_Cell','Kenyon')}${cell('PPL101','teacher')}${cell('MBON11','read-out')}${cell('all','whole brain')}</div>`;
  } else { el.className="now";el.innerHTML=`<div class=eyebrow>now running</div><h2>${a.kind} run</h2><div class=meta>${a.id}</div>`; }
}
function renderFeed(list){
  $("#feed").innerHTML=list.map(a=>{
    const tag=a.kind==="conditioning"?'c':a.kind==="long-rest"?'r':'o';
    let desc="";
    if(a.kind==="conditioning"){const f=(a.arms||[]).find(x=>x.name==="forward");
      desc=`${a.cue_a} vs ${a.cue_b} <small>${f&&f.done?`forward A&rarr;${f.A.toFixed(0)}`:''}</small>`;}
    else if(a.kind==="long-rest"){const v=a.vitals||{};desc=`rest <small>KC ${v.Kenyon_Cell??'?'} &middot; teacher ${v.PPL101??'?'} Hz</small>`;}
    else desc=`olfactory screen`;
    const ok=(a.status==="complete");
    return `<div class=row><span class="tag ${tag}">${a.kind}</span>
      <span class=desc>${desc}</span>
      <span class="st ${ok?'ok':'run'}">${ok?'done':(a.status||'')}${a.wall?` &middot; ${a.wall}s`:''}</span></div>`;
  }).join('')||"<div class=row><span class=desc style=color:var(--quiet)>no runs yet</span></div>";
}
function renderActivity(list){
  const el=$("#activity");
  if(!list||!list.length){el.innerHTML="<div class=row><span class=desc style=color:var(--quiet)>no backend activity logged yet</span></div>";return;}
  const kc={brain:'r',run:'c',body:'o',gait:'o',result:'c',note:'r'};
  el.innerHTML=list.map(a=>{
    const dt=a.detail||{}; const bits=Object.entries(dt).slice(0,4).map(([k,v])=>`${k} ${v}`).join(' &middot; ');
    return `<div class=row><span class="tag ${kc[a.kind]||'r'}">${a.clock||''}</span>
      <span class=desc>${a.event}${bits?` <small>${bits}</small>`:''}</span>
      <span class="st" style=color:var(--quiet)>${a.kind||''}</span></div>`;
  }).join('');
}
function spark(arr,w,h){
  if(!arr||!arr.length) return "";
  const mx=Math.max(1,...arr.map(Math.abs)); const n=arr.length;
  const pts=arr.map((v,i)=>`${(i/(Math.max(1,n-1)))*w},${h/2 - (v/mx)*(h/2-3)}`).join(" ");
  const zero=h/2;
  return `<svg width="${w}" height="${h}" viewBox="0 0 ${w} ${h}">
    <line x1="0" y1="${zero}" x2="${w}" y2="${zero}" stroke="var(--line)" stroke-width="1"/>
    <polyline points="${pts}" fill="none" stroke="var(--learned)" stroke-width="2" stroke-linejoin="round"/>
    ${arr.map((v,i)=>`<circle cx="${(i/Math.max(1,n-1))*w}" cy="${zero-(v/mx)*(zero-3)}" r="2.4" fill="${v>=0?'var(--good)':'var(--teacher)'}"/>`).join("")}</svg>`;
}
function renderWalk(wk){
  const el=$("#walk");
  const c=wk&&wk.current; const hist=(wk&&wk.history)||[];
  if(!c && !hist.length){el.innerHTML="";return;}
  const live=c && c.status==="running" && (Date.now()/1000-c.ts)<8;
  const arr=c?c.forward_per_episode:[];
  const bestClip=(c&&c.best_clip)||(hist[0]&&hist[0].best_clip)||"";
  const vid=bestClip?`<video src="/clip/${bestClip.replace('walk-learning/','walk-learning/')}" autoplay loop muted playsinline
     style="width:100%;max-width:440px;border-radius:10px;border:1px solid var(--line);background:#000"></video>`
    :`<div style="color:var(--quiet);font-family:var(--mono);font-size:12.5px;padding:20px 0">no clip yet — the fly renders once a run finishes an episode</div>`;
  let rows=hist.map(s=>`<div class=row><span class="tag c">${s.episodes} ep</span>
    <span class=desc>best <b style=color:var(--good)>${s.best>=0?'+':''}${s.best}</b> mm ${spark(s.forward_per_episode,120,22)}
      ${s.best_clip?`&middot; <a href="/clip/${s.best_clip}" target=_blank style=color:var(--sensory)>clip</a>`:''}</span>
    <span class=st style=color:var(--quiet)>${s.session||''}</span></div>`).join("");
  el.innerHTML=`<div class=now>
    <div class=eyebrow>${live?'now learning to walk':'learn to walk'} &middot; octopamine reward${live?' &nbsp;<span class=spin></span>':''}</div>
    <h2>The fly, best try</h2>
    <div class=meta><span>${c?`episode ${c.episode}/${c.episodes_planned}`:''}</span>${c?`<span>best ${c.best>=0?'+':''}${c.best} mm forward</span>`:''}${c?`<span>${c.premotor_synapses} synapses learning</span>`:''}</div>
    <div style="margin-top:14px;display:grid;grid-template-columns:minmax(0,1fr);gap:14px">${vid}</div>
    <div style="margin-top:14px">${spark(arr,Math.min(520,arr.length*40||40),90)}</div>
    <div class=legend>green dot = moved forward that try &middot; amber = drifted back &middot; the fly keeps the tries that carried it forward</div>
    ${rows?`<div class=feed style=margin-top:16px><h3>Past sessions &middot; replay clips</h3>${rows}</div>`:''}
  </div>`;
}
async function tick(){
  try{const d=await (await fetch('/live',{cache:'no-store'})).json();
    $("#clock").textContent=d.ts; $("#dot").className="dot"+((d.active&&d.active.live)||(d.walk&&d.walk.current&&d.walk.current.status==='running'&&(Date.now()/1000-d.walk.current.ts)<8)||(d.activity&&d.activity[0]&&(Date.now()/1000-d.activity[0].ts)<8)?" on":"");
    renderNow(d.active); renderWalk(d.walk); renderFeed(d.recent); renderActivity(d.activity);
  }catch(e){$("#clock").textContent="offline";}
}
tick(); setInterval(tick,2000);
</script></body></html>"""


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):  # quiet
        pass

    def do_GET(self):
        if self.path.startswith("/live"):
            body = json.dumps(_scan()).encode("utf-8")
            self.send_response(200); self.send_header("Content-Type", "application/json")
            self.send_header("Cache-Control", "no-store"); self.send_header("Content-Length", str(len(body)))
            self.end_headers(); self.wfile.write(body)
        elif self.path.startswith("/clip/"):
            self._serve_clip(self.path[len("/clip/"):])
        elif self.path in ("/", "/index.html"):
            body = PAGE.encode("utf-8")
            self.send_response(200); self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)
        else:
            self.send_response(404); self.end_headers()

    def _serve_clip(self, rel):
        from urllib.parse import unquote
        rel = unquote(rel)
        base = (ROOT / "outputs").resolve()
        target = (ROOT / "outputs" / rel).resolve()
        if not str(target).startswith(str(base)) or not target.is_file() or target.suffix != ".mp4":
            self.send_response(404); self.end_headers(); return
        data = target.read_bytes()
        self.send_response(200); self.send_header("Content-Type", "video/mp4")
        self.send_header("Content-Length", str(len(data))); self.send_header("Cache-Control", "no-store")
        self.end_headers(); self.wfile.write(data)


def main():
    srv = ThreadingHTTPServer((HOST, PORT), Handler)
    print(f"FlyBrain live monitor: http://{HOST}:{PORT}  (Ctrl+C to stop)")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        srv.shutdown()


if __name__ == "__main__":
    main()
