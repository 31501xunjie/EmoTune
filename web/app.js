'use strict';
const $ = (s, root=document) => root.querySelector(s);
const main = $('#main'), dialog = $('#dialog'), body = $('#dialogBody');
const esc = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const statuses = {eligible:'Eligible',needs_review:'Needs review',excluded:'Excluded',approved:'Approved',pending:'Pending',rejected:'Rejected',draft:'Draft',final:'Final',consistent_unverified:'Consistent, awaiting human verification',conflict:'Conflicting annotation',unknown:'Unknown',human_reviewed:'Human verified'};
const rules = {required:'Required',preferred:'Preferred',excluded:'Excluded'};
const mark = text => `<span class="chip">${esc(text)}</span>`;
const btn = (act, label, value='', cls='') => `<button type="button" class="${cls}" data-act="${act}" data-id="${esc(value)}">${esc(label)}</button>`;
const names = rows => rows.map(x=>x.tag_name).join(', ');
const field = (label,control,cls='') => `<label class="field ${cls}">${label}${control}</label>`;
const input = (name,value='',required=false) => `<input name="${name}" value="${esc(value)}" ${required?'required':''}>`;
const opt = (value,label,current) => `<option value="${esc(value)}" ${String(current)===String(value)?'selected':''}>${esc(label)}</option>`;
const empty = msg => `<p class="empty">${esc(msg)}</p>`;
const actions = html => `<div class="actions">${html}</div>`;
const submit = label => `<button class="primary" type="submit">${label}</button>`;
const form = (name,html) => `<form class="form" data-form="${name}">${html}<p class="error" role="alert"></p></form>`;
const hero = (kicker,title,sub) => `<section class="hero"><div class="record" aria-hidden="true"></div><span class="kicker">${esc(kicker)}</span><h1>${esc(title)}</h1><p>${esc(sub)}</p></section>`;
const labels = {studio:'Campaigns',library:'Song library',playlist:'Playlist review',imports:'Imports'};
const duplicate = {duplicate_playlist_item:'This track is already in the selected playlist.',incomplete_order:'The playlist has changed. Refresh before reordering.'};
let state={}, generation=0, dialogVersion=0, toastTimer, batch=null;
function toast(message){$('#toast').textContent=message;clearTimeout(toastTimer);toastTimer=setTimeout(()=>$('#toast').textContent='',3800);}
async function api(path,method='GET',data){
  const opts={method};
  if(data!==undefined){opts.headers={'Content-Type':'application/json'};opts.body=JSON.stringify(data);}
  const response=await fetch('/api/'+path,opts);
  const result=await response.json();
  if(!response.ok) throw Error(duplicate[result.error?.code]||result.error?.message||`Request failed (${response.status})`);
  return result;
}
function route(){const [tab,query='']=location.hash.slice(1).split('?');return {tab:labels[tab]?tab:'studio',params:new URLSearchParams(query)};}
function url(tab,params={}){const q=new URLSearchParams();for(const [k,v] of Object.entries(params))if(v!==null&&v!==undefined&&v!=='')q.set(k,v);return '#'+tab+(q.size?'?'+q:'');}
function go(tab,params){const next=url(tab,params);if(location.hash===next)render();else location.hash=next;}
function modal(title,html){dialogVersion++;$('#dialogTitle').textContent=title;body.innerHTML=html;if(!dialog.open)dialog.showModal();}
function close(){dialogVersion++;if(dialog.open)dialog.close();}
$('#closeDialog').onclick=close;
dialog.addEventListener('cancel',()=>dialogVersion++);
function showError(err,root=main){let box=$('.error',root);if(!box){box=document.createElement('p');box.className='error';box.setAttribute('role','alert');root.prepend(box);}box.textContent=err.message;box.scrollIntoView({block:'nearest'});}
function pageControls(data){return `<div class="pager"><button data-act="page" data-id="${data.page-1}" ${data.page<=1?'disabled':''}>Previous</button><span>Page ${data.page} / ${Math.max(1,Math.ceil(data.total/data.page_size))} · Total ${data.total} tracks</span><button data-act="page" data-id="${data.page+1}" ${data.page*data.page_size>=data.total?'disabled':''}>Next</button></div>`;}
function filters(s){
 const lib=s.tab==='library', p=s.params;
 return `<form class="filter" data-form="filter">${field('Title, artist or album',input('q',p.get('q')),'wide')}
 ${field('Chart',`<select name="chart_code">${opt('','All charts','')}${s.charts.map(x=>opt(x.chart_code,x.chart_name,p.get('chart_code'))).join('')}</select>`)}
 ${lib?field('Lyric tags',`<select name="tag_code">${opt('','All tags','')}${s.tags.map(x=>opt(x.tag_code,x.tag_name,p.get('tag_code'))).join('')}</select>`)+field('Tag value',`<select name="tag_value">${opt('1','Present',p.get('tag_value')||'1')}${opt('0','Confirmed absent',p.get('tag_value'))}</select>`):
 field('Show',`<select name="include_unmatched">${opt('false','Eligible only',p.get('include_unmatched')||'false')}${opt('true','All decisions',p.get('include_unmatched'))}</select>`)}
 ${submit('Search')}</form>`;
}
function songRows(s){return `<ul class="songs">${s.data.items.map(x=>{
 const proof=x.eligibility?`<details><summary>${esc(statuses[x.eligibility])} · Preference score ${esc(x.score)}</summary>${[['Required tags present',x.matched_required_tags],['Excluded tags confirmed absent',x.verified_exclusion_checks],['Preferred tags present',x.matched_preferred_tags],['Failed hard rules',x.failed_hard_conditions],['Unresolved hard rules',x.unresolved_hard_conditions],['Unknown preferred tags',x.unknown_preferred_tags]].filter(a=>a[1].length).map(([n,a])=>`<small>${n} · ${esc(names(a))}</small>`).join('')||'<small>No preference hits or hard-rule evidence to display.</small>'}</details>`:'';
 return `<li class="song"><div>${btn('song',x.title,x.song_id,'link')}<small>${esc(x.artist_display)} · ${esc(x.album_title||'Unknown album')}</small>${proof}</div>${btn('add','Add to playlist',x.song_id)}</li>`;
 }).join('')}</ul>${s.data.items.length?'':empty('No tracks found. Try another search or filter.')}${pageControls(s.data)}`;}
function sidebar(s){
 return `<aside class="stack">${field('Current campaign',`<select id="campaignChoice">${s.campaigns.map(c=>opt(c.campaign_id,c.campaign_name,s.c?.campaign_id)).join('')}</select>`)}
 ${btn('campaign','New campaign') }${s.c?`<div class="section"><h3>Selection rules</h3>${s.c.tags.map(x=>mark(rules[x.rule_type]+' · '+(s.tags.find(t=>t.tag_code===x.tag_code)?.tag_name||x.tag_name)+(x.rule_type==='preferred'?' ×'+x.weight:''))).join('')||'<p class="hint">No rules specified</p>'}${actions(btn('rules','Edit rules')+btn('editCampaign','Edit campaign'))}</div>
 <div class="section"><h3>Campaign playlists</h3>${s.lists.map(x=>`<a class="playlist-link" href="${url('playlist',{id:x.playlist_id})}">${esc(x.playlist_name)}<small>${statuses[x.status]} · ${x.song_count} tracks</small></a>`).join('')||'<p class="hint">No playlists yet</p>'}${btn('newList','New playlist')}</div>`:''}</aside>`;
}
async function load(tab,params){
 const page=Math.max(1,Number.parseInt(params.get('page'),10)||1);
 if(tab==='imports')return {tab,params};
 if(tab==='playlist')return {tab,params,list:await api('playlists/'+Number(params.get('id')))};
 const [campaigns,tags,charts]=await Promise.all([api('campaigns'),api('tags'),api('charts')]);
 const s={tab,params,campaigns:campaigns.items,tags:tags.items,charts:charts.items,lists:[]};
 const query=new URLSearchParams({page,page_size:12});
 for(const key of ['q','chart_code',...(tab==='studio'?['include_unmatched']:['tag_code','tag_value'])])if(params.get(key))query.set(key,params.get(key));
 if(tab==='library'){s.data=await api('songs?'+query);return s;}
 const id=Number(params.get('c')||s.campaigns[0]?.campaign_id);
 if(id)[s.c,s.lists,s.data]=await Promise.all([api('campaigns/'+id),api(`campaigns/${id}/playlists`).then(r=>r.items),api(`campaigns/${id}/matches?${query}`)]);
 return s;
}
function playlist(s){
 const p=s.list, base=`/api/playlists/${p.playlist_id}/export.csv`;
 return hero(p.brand_name,p.playlist_name,p.campaign_name+' · '+statuses[p.status])+`<section class="panel solo"><div class="row between panel-head"><h2>Playlist tracks · ${p.items.length}</h2>${actions(`<a class="button" href="${url('studio',{c:p.campaign_id})}">Back to campaign</a>`+btn('listSettings','Playlist settings'))}</div>
 <div class="row">${mark('Approved '+p.items.filter(x=>x.review_status==='approved').length)}${mark('Pending '+p.items.filter(x=>x.review_status==='pending').length)}<a class="button primary" download href="${base}?approved_only=true">Export approved as CSV</a><a class="button" download href="${base}?approved_only=false">Export all as CSV</a></div>
 <ul class="songs">${p.items.map((x,i)=>`<li class="song"><div><small>Track ${i+1} · ${esc(statuses[x.review_status])}</small>${btn('song',x.title,x.song_id,'link')}<small>${esc(x.artist_display)}</small>${x.selection_note?`<small>Selection note · ${esc(x.selection_note)}</small>`:''}${x.review_note?`<small>Review note · ${esc(x.review_note)}</small>`:''}</div><div class="actions"><button data-act="up" data-id="${i}" ${i===0?'disabled':''}>Move up</button><button data-act="down" data-id="${i}" ${i===p.items.length-1?'disabled':''}>Move down</button>${btn('review','Review',x.song_id)}${btn('remove','Remove',x.song_id)}</div></li>`).join('')}</ul>${p.items.length?'':empty('This playlist is empty. Open the campaign to add tracks.')}</section>`;
}
function imports(){return hero('Library maintenance','Import tracks','Select a normalized JSON file, review the preview, then confirm the import.')+`<section class="panel solo stack"><h2>Import song records</h2><p>Each record needs a source platform, platform track ID, title and artist. The sample contains one unlabelled synthetic track.</p><div><a class="button" href="/sample.json" download="emotune-demo.json">Download sample JSON</a></div>${form('preview',field('Song file','<input type="file" name="file" accept=".json,application/json" required>')+actions(submit('Preview file')))}<div id="importReport" aria-live="polite"></div></section>`;}
async function render(){
 const token=++generation;close();batch=null;const {tab,params}=route();
 document.querySelectorAll('nav a').forEach(a=>{if(a.hash==='#'+(tab==='playlist'?'studio':tab))a.setAttribute('aria-current','page');else a.removeAttribute('aria-current');});
 main.innerHTML='<p role="status">Loading workspace…</p>';
 try{const s=await load(tab,params);if(token!==generation)return;state=s;
 if(tab==='imports')main.innerHTML=imports();
 else if(tab==='playlist')main.innerHTML=playlist(s);
 else if(tab==='library')main.innerHTML=hero('Discovery','Song library','Search by title, artist, album or lyric tag.')+`<section class="panel solo"><h2>Search tracks</h2>${filters(s)}${songRows(s)}</section>`;
 else{const c=s.c, d=s.data?.decision_counts;
 main.innerHTML=hero(c?.brand_name||'Campaign workspace',c?.campaign_name||'Campaigns', [c?.scenario,c?.brief].filter(Boolean).join(' · ')||'Set selection rules and review matching tracks.')+
 `<div class="layout">${sidebar(s)}<section class="panel"><h2>Matching tracks</h2>${c?`<div class="metricgrid">${Object.entries(d).map(([k,v])=>`<div class="metric">${statuses[k]}<strong>${v.toLocaleString('en-US')}</strong></div>`).join('')}</div><p class="hint">Matching uses lyric annotations. Preference weights rank candidates. Unknown or conflicting hard rules need review.</p>${filters(s)}${songRows(s)}`:empty('Create a campaign to start matching tracks.')}</section></div>`;}
 document.title=(s.list?.playlist_name||s.c?.campaign_name||labels[tab])+' · EmoTune';
 }catch(err){if(token!==generation)return;main.innerHTML=empty('This page could not be loaded.')+actions(btn('retry','Retry')+'<a class="button" href="#studio">Campaign home</a>');showError(err);}
}

