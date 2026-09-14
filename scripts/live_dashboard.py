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
            "walk": _walk(), "results": _results(), "ts": time.strftime("%H:%M:%S")}


def _results():
    try:
        import sys
        sys.path.insert(0, str(ROOT))
        from flybrain.runlog import results
        return results(10)
    except Exception:
        return []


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
.feed{margin-top:24px}.feed h3{font-family:var(--mono);text-transform:uppercase;letter-spacing:.14em;font-size:12px;color:var(--quiet);font-weight:500;margin:0 0 6px}
.row{display:grid;grid-template-columns:auto 1fr auto;gap:14px;align-items:center;padding:9px 4px;border-bottom:1px solid var(--line)}
.tag{font-family:var(--mono);font-size:11px;padding:3px 8px;border-radius:6px;border:1px solid var(--line);color:var(--soft)}
.tag.c{color:var(--learned)}.tag.r{color:var(--sensory)}.tag.o{color:var(--teacher)}
.row .desc{font-size:13.5px;color:var(--ink)}.row .desc small{color:var(--quiet);font-family:var(--mono)}
.st{font-family:var(--mono);font-size:12px;color:var(--quiet)}
.legend{font-family:var(--mono);font-size:11.5px;color:var(--quiet);margin-top:10px}
video{width:100%;max-width:440px;border-radius:10px;border:1px solid var(--line);background:#000;display:block}
a{color:var(--sensory)}
</style></head><body><div class=wrap>
<div class=head><div><div class=eyebrow>Virtual fly &middot; live</div><h1>FlyBrain Live</h1></div>
<div class=rec><span class=dot id=dot></span><span id=clock>&mdash;</span></div></div>

<div class=now id=hero>
  <div class=eyebrow id=eye>waiting</div>
  <h2 id=title>Waiting for a run</h2>
  <div class=meta id=meta></div>
  <div style="margin-top:14px"><video id=fly autoplay loop muted playsinline hidden></video></div>
  <div id=curve style="margin-top:14px"></div>
  <div class=legend id=legend hidden></div>
</div>

<div class=feed><h3>Experiments &amp; clips</h3><div id=results></div></div>
<div class=feed><h3>Sessions</h3><div id=hist></div></div>
<div class=feed><h3>Activity</h3><div id=activity></div></div>
</div>
<script>
const $=s=>document.querySelector(s);
let curClip=null;
function spark(arr,w,h){
  if(!arr||!arr.length) return "";
  const mx=Math.max(1,...arr.map(Math.abs)),n=arr.length,z=h/2;
  const pts=arr.map((v,i)=>`${(i/Math.max(1,n-1))*w},${z-(v/mx)*(z-3)}`).join(" ");
  return `<svg width="${w}" height="${h}" viewBox="0 0 ${w} ${h}" style="max-width:100%">
   <line x1=0 y1=${z} x2=${w} y2=${z} stroke="var(--line)"/>
   <polyline points="${pts}" fill=none stroke="var(--learned)" stroke-width=2 stroke-linejoin=round/>
   ${arr.map((v,i)=>`<circle cx=${(i/Math.max(1,n-1))*w} cy=${z-(v/mx)*(z-3)} r=2.4 fill="${v>=0?'var(--good)':'var(--teacher)'}"/>`).join("")}</svg>`;
}
function setText(id,t){const e=$('#'+id); if(e.textContent!==t) e.textContent=t;}
function setHTML(el,h){if(el.dataset.h!==h){el.innerHTML=h; el.dataset.h=h;}}
function tick(){
  fetch('/live',{cache:'no-store'}).then(r=>r.json()).then(d=>{
    $('#clock').textContent=d.ts;
    const wk=d.walk||{}, c=wk.current, hist=(wk.history||[]);
    const live=c && c.status==='running' && (Date.now()/1000-c.ts)<10;
    $('#dot').className='dot'+(live?' on':'');
    if(c){
      const rw=c.reward||'';
      const kind=rw.indexOf('chemotaxis')>=0?'chemotaxis, smell a sugar':rw.indexOf('ES')>=0||rw.indexOf('population')>=0?'population evolution':'reward learning';
      setText('eye',(live?'now learning to walk':'last run')+' \u00b7 '+kind);
      setText('title', rw.indexOf('chemotaxis')>=0?'Reaching the sugar it smells':'Learning to move');
      setText('meta', ['try '+c.episode+'/'+c.episodes_planned, 'best '+(c.best>=0?'+':'')+c.best+' mm', c.premotor_synapses+' synapses'].join('   \u00b7   '));
      const v=$('#fly'), clip=c.best_clip;
      if(clip && clip!==curClip){ curClip=clip; v.src='/clip/'+clip; v.hidden=false; }
      if(!clip){ v.hidden=true; }
      setHTML($('#curve'), spark(c.forward_per_episode, Math.min(520,(c.forward_per_episode||[]).length*30||40), 90));
      const lg=$('#legend'); lg.hidden=false;
      lg.textContent='green dot = a good try \u00b7 amber = wrong way \u00b7 the fly keeps the tries that worked';
    } else {
      setText('eye','waiting'); setText('title','Waiting for a run');
      setText('meta','Start a trainer and it shows up here.');
      $('#fly').hidden=true; setHTML($('#curve'),''); $('#legend').hidden=true;
    }
    setHTML($('#hist'), hist.length ? hist.map(s=>'<div class=row><span class="tag c">'+s.episodes+'</span>'
      +'<span class=desc>best <b style="color:var(--good)">'+(s.best>=0?'+':'')+s.best+'</b> mm '+spark(s.forward_per_episode,110,20)
      +(s.best_clip?' \u00b7 <a href="/clip/'+s.best_clip+'" target=_blank>clip</a>':'')+'</span>'
      +'<span class=st>'+(s.session||'').slice(9,15)+'</span></div>').join('')
      : '<div class=row><span class=desc style="color:var(--quiet)">no sessions yet</span></div>');
    const res=d.results||[];
    setHTML($('#results'), res.length ? res.map(r=>{
      const mt=Object.entries(r.metrics||{}).slice(0,3).map(([k,v])=>k+' '+v).join(' · ');
      return '<div class=row><span class="tag o">'+(r.clock||'')+'</span>'
        +'<span class=desc>'+r.title+(mt?' <small>'+mt+'</small>':'')
        +(r.clip?' · <a href="/clip/'+r.clip+'" target=_blank>watch</a>':'')+'</span></div>';
    }).join('') : '<div class=row><span class=desc style="color:var(--quiet)">no experiment clips yet</span></div>');
    const act=d.activity||[], kc={run:'c',gait:'o',body:'o',brain:'r',result:'c'};
    setHTML($('#activity'), act.length ? act.slice(0,12).map(a=>'<div class=row><span class="tag '+(kc[a.kind]||'r')+'">'+(a.clock||'')+'</span>'
      +'<span class=desc>'+a.event+'</span></div>').join('')
      : '<div class=row><span class=desc style="color:var(--quiet)">quiet</span></div>');
  }).catch(()=>{ $('#clock').textContent='offline'; });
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
