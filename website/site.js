"use strict";
// Static, privacy-friendly: no accounts, tracking, third-party scripts or remote execution.
const pageNames = new Set(["home", "rules", "build", "tournament", "arena"]);
function navigate() {
  const selected = location.hash.slice(1).toLowerCase();
  const anchor = document.getElementById(selected);
  const currentPage=document.querySelector('[data-page]:not([hidden])')?.dataset.page || "home";
  const page = selected==="main-content" ? currentPage : pageNames.has(selected) ? selected : anchor?.closest("[data-page]")?.dataset.page || "home";
  document.querySelectorAll("[data-page]").forEach(el => { el.hidden = el.dataset.page !== page; });
  document.querySelectorAll("[data-nav]").forEach(el => {
    const on = el.dataset.nav === page;
    el.classList.toggle("active", on);
    if (on) el.setAttribute("aria-current", "page"); else el.removeAttribute("aria-current");
  });
  document.getElementById("mobileNav").hidden = true;
  document.getElementById("mobileToggle").setAttribute("aria-expanded", "false");
  document.getElementById("mobileToggle").setAttribute("aria-label", "Open menu");
  window.scrollTo({top:0,behavior:"instant"});
  if (anchor && !pageNames.has(selected)) requestAnimationFrame(() => anchor.scrollIntoView({block:"start",behavior:"instant"}));
  document.title = ({home:"A game of influence",rules:"The rules",build:"Build a bot",tournament:"Standings",arena:"Watch a match"}[page])+" · Coup Arena";
}
window.addEventListener("hashchange",navigate);
navigate();
const menu = document.getElementById("mobileNav");
document.getElementById("mobileToggle").addEventListener("click",() => {
  menu.hidden = !menu.hidden;
  document.getElementById("mobileToggle").setAttribute("aria-expanded",String(!menu.hidden));
  document.getElementById("mobileToggle").setAttribute("aria-label",menu.hidden?"Open menu":"Close menu");
});
document.addEventListener("keydown",event=>{if(event.key==="Escape"&&!menu.hidden){menu.hidden=true;const toggle=document.getElementById("mobileToggle");toggle.setAttribute("aria-expanded","false");toggle.setAttribute("aria-label","Open menu");toggle.focus();}});

function copyValue(text,button) {
  const before = button.textContent;
  const setFeedback = () => { button.textContent="COPIED ✓"; setTimeout(()=>button.textContent=before,1400); };
  if(navigator.clipboard && window.isSecureContext){
    navigator.clipboard.writeText(text).then(setFeedback).catch(()=>fallbackCopy(text,setFeedback));
  }else fallbackCopy(text,setFeedback);
}
function fallbackCopy(text,done){
  const area=document.createElement("textarea");area.value=text;
  area.style.position="fixed";area.style.top="-9999px";document.body.appendChild(area);area.select();
  try{ if(document.execCommand("copy")) done(); }catch(_e){}finally{area.remove();}
}
document.querySelectorAll("[data-copy],[data-copy-target]").forEach(button=>button.addEventListener("click",()=>{
  const ref=button.dataset.copyTarget;
  const text=ref ? document.getElementById(ref)?.innerText||"" : button.dataset.copy;
  if(text)copyValue(text,button);
}));

// Recorded results from the included baseline simulation.
const sample = {"format":"coup-arena-tournament-v1","games":240,"players_per_game":4,"seed":64123,"seating":"balanced-cycle-v1","decision_timeout_s":0.5,"drawn_games":0,"standings":[{"name":"Starter Bot","played":240,"wins":115,"draws":0,"faults":0,"seat_counts":[60,60,60,60],"win_rate":0.479167},{"name":"bots:greedy","played":240,"wins":63,"draws":0,"faults":0,"seat_counts":[60,60,60,60],"win_rate":0.2625},{"name":"bots:aggressive","played":240,"wins":55,"draws":0,"faults":0,"seat_counts":[60,60,60,60],"win_rate":0.229167},{"name":"bots:random_bot","played":240,"wins":7,"draws":0,"faults":0,"seat_counts":[60,60,60,60],"win_rate":0.029167}],"highlights":[{"game":27,"score":60,"winner":"Starter Bot","turns":19,"file":"replays/published_highlight_01.json"},{"game":64,"score":60,"winner":"Starter Bot","turns":20,"file":"replays/published_highlight_02.json"},{"game":207,"score":57,"winner":"bots:greedy","turns":20,"file":"replays/published_highlight_03.json"}],"label":"Baseline simulation"};
const aliases={"starter_bot:decide":"Starter Bot","bots:greedy":"Greedy Bot","bots:aggressive":"Aggressive Bot","bots:random_bot":"Random Bot"};
function safeText(node,text){node.textContent=String(text);return node;}
function validateReport(report){
  if(!report || report.format!=="coup-arena-tournament-v1" || !Array.isArray(report.standings) || !report.standings.length || !Number.isInteger(report.games) || report.games<1 || !Number.isInteger(report.players_per_game)||report.players_per_game<2||report.players_per_game>6) throw Error("Please choose a valid Coup Arena tournament JSON report.");
  const seen=new Set();
  if(report.highlights!=null && (!Array.isArray(report.highlights)||report.highlights.some(item=>!item||typeof item!=="object")))throw Error("The tournament file contains an invalid highlight list.");
  for(const s of report.standings){
    if(typeof s.name!=="string" || !s.name || seen.has(s.name) || !Number.isInteger(s.played) || s.played<0 || !Number.isInteger(s.wins) || s.wins<0 || s.wins>s.played || !Number.isInteger(s.draws)||s.draws<0||s.draws>s.played || s.wins+s.draws>s.played){throw Error("The tournament file contains invalid competitor statistics.");}
    seen.add(s.name);
  }
  return report;
}
function renderHighlights(items){
  const shelf=document.getElementById("highlightShelf");
  const cards=document.getElementById("highlightCards");cards.replaceChildren();
  const valid=(items||[]).filter(item=>typeof item.file==="string" && /^replays\/[A-Za-z0-9_-]+\.json$/.test(item.file));
  shelf.hidden=valid.length===0;
  valid.slice(0,6).forEach((item,index)=>{
    const a=document.createElement("a");a.className="highlight-card";
    a.href="viewer.html?replay="+encodeURIComponent(item.file);a.target="_blank";a.rel="noopener";
    const sub=document.createElement("small");safeText(sub,"MATCH HIGHLIGHT / "+String(index+1).padStart(2,"0"));a.appendChild(sub);
    const h=document.createElement("h4");safeText(h,(aliases[item.winner]||item.winner||"Unknown")+" wins");a.appendChild(h);
    const desc=document.createElement("p");safeText(desc,`${item.turns||"?"} turns · drama score ${item.score??"?"}`);a.appendChild(desc);
    const link=document.createElement("span");safeText(link,"WATCH REPLAY ↗");a.appendChild(link);cards.appendChild(a);
  });
}
function renderReport(report,isSample,source="local"){
  validateReport(report);
  const rows=document.getElementById("leaderboardRows");rows.replaceChildren();
  const standings=report.standings.slice().sort((a,b)=>b.wins/Math.max(1,b.played)-a.wins/Math.max(1,a.played));
  standings.forEach((s,index)=>{
    const fraction=s.played?s.wins/s.played:0;
    const row=document.createElement("div");row.className="lb-row"+(index===0?" top":"");
    row.setAttribute("role","row");
    const rank=document.createElement("span");rank.className="lb-rank";safeText(rank,index+1);row.appendChild(rank);
    const name=document.createElement("div");name.className="lb-name";safeText(name,aliases[s.name]||s.name);
    const detail=document.createElement("small");safeText(detail,isSample?s.name:`${s.played} games played`);name.appendChild(detail);row.appendChild(name);
    const played=document.createElement("span");played.className="lb-played lb-muted";safeText(played,s.played.toLocaleString());row.appendChild(played);
    const wins=document.createElement("span");wins.className="lb-wins lb-muted";safeText(wins,s.wins.toLocaleString());row.appendChild(wins);
    const rate=document.createElement("div");rate.className="lb-rate";
    const val=document.createElement("b");safeText(val,(fraction*100).toFixed(1)+"%");rate.appendChild(val);
    const track=document.createElement("div");track.className="lb-track";
    const bar=document.createElement("span");bar.style.width=Math.min(100,fraction*100)+"%";track.appendChild(bar);track.setAttribute("aria-hidden","true");rate.appendChild(track);row.appendChild(rate);Array.from(row.children).forEach(cell=>cell.setAttribute("role","cell"));rows.appendChild(row);
  });
  safeText(document.getElementById("metricGames"),report.games.toLocaleString());
  safeText(document.getElementById("metricBots"),standings.length);
  safeText(document.getElementById("metricSeats"),report.players_per_game);
  safeText(document.getElementById("metricDraws"),Number(report.drawn_games||0).toLocaleString());
  safeText(document.getElementById("scoreboardStatus"),isSample?"BASELINE RESULTS · SEED 64123":"IMPORTED LOCAL RESULTS");
  renderHighlights(isSample?[]:report.highlights);
  safeText(document.getElementById("leaderboardNote"),isSample?"Recorded results from the included baseline tournament.":source==="published"?"Published simulation results · "+report.games.toLocaleString()+" games. Ranked by win rate.":"Imported from a tournament JSON file on your computer. Not a public ranking.");
}
renderReport(sample,true);
let resultsVersion=0;
document.getElementById("resetResults").addEventListener("click",()=>{resultsVersion++;renderReport(sample,true);document.getElementById("uploadFeedback").textContent="";document.getElementById("leaderboardFile").value="";});
document.getElementById("leaderboardFile").addEventListener("change",async event=>{
  const file=event.target.files?.[0];if(!file)return;
  const version=++resultsVersion;
  try{
    if(file.size>2_000_000)throw Error("Tournament file is too large (maximum 2 MB).");
    const report=JSON.parse(await file.text());if(version!==resultsVersion)return;renderReport(report,false);
    safeText(document.getElementById("uploadFeedback"),"Results loaded from "+file.name+" ✓");
  }catch(error){safeText(document.getElementById("uploadFeedback"),error.message||"Could not read results file.");}
});

// Published scoreboards are fetched only when the site is served over HTTP(S).
// Offline file:// browsing retains the included sample and local JSON importer.
if(location.protocol==="http:"||location.protocol==="https:"){
  fetch("results/public_tournament.json",{cache:"no-store"})
    .then(r=>{if(!r.ok)throw Error("No published results");return r.json()})
    .then(report=>{if(resultsVersion)return;renderReport(report,false,"published");safeText(document.getElementById("scoreboardStatus"),report.label||"PUBLISHED RESULTS")})
    .catch(()=>{});
}

// The embedded match sizes to its content at every breakpoint.
window.addEventListener("message",event=>{
  const frame=document.getElementById("replayFrame");
  if(event.source!==frame.contentWindow||event.origin!==location.origin||event.data?.type!=="coup-replay-height")return;
  const height=event.data.height;
  if(Number.isFinite(height)&&height>=400&&height<=10000)frame.style.height=Math.ceil(height)+"px";
});
