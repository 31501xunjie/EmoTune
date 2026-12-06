'use strict';
const noteBox = (name,value='') => `<textarea name="${name}" rows="3">${esc(value)}</textarea>`;
function campaignForm(edit){
 const c=edit?state.c:{};
 modal(edit?'Edit campaign':'New campaign',form(edit?'editCampaign':'campaign',
 (edit?'':field('Brand name',input('brand_name','',true)))+field('Campaign name',input('campaign_name',c.campaign_name,true))+
 field('Event setting',input('scenario',c.scenario))+field('Music brief',noteBox('brief',c.brief))+actions(submit('Save campaign'))));
}
function rulesForm(){
 const rows=state.tags.map(t=>{
 const r=state.c.tags.find(x=>x.tag_code===t.tag_code);
 return `<div class="rule" data-code="${esc(t.tag_code)}"><span>${esc(t.tag_name)}</span><select aria-label="${esc(t.tag_name)} rule" class="rule-type">${opt('','Unused',r?.rule_type)}${Object.entries(rules).map(([v,l])=>opt(v,l,r?.rule_type)).join('')}</select><input aria-label="${esc(t.tag_name)} preference weight" type="number" min="1" step="1" value="${r?.weight||1}" required ${r?.rule_type==='preferred'?'':'disabled'}></div>`;}).join('');
 modal('Selection rules',form('rules','<p class="hint">Required tags need a confirmed presence. Excluded tags need a confirmed absence. A positive weight sets the contribution of each preference.</p>'+rows+actions(submit('Save rules'))));
}
function detail(s){
 const pairs=[['Artist',s.artist_display],['Album',s.album_title||'Unknown'],['Source categories',s.source_categories.join(', ')||'Unknown'],['Source identifiers',s.source_ids.map(x=>x.source_platform+' / '+x.source_song_id).join(', ')||'Unknown']];
 return `<dl class="detail-list">${pairs.map(([k,v])=>`<dt>${k}</dt><dd>${esc(v)}</dd>`).join('')}</dl><h3>Lyric tags</h3><p class="hint">Based on lyric annotations. GEMS listening ratings are unavailable.</p>
 ${s.annotations.map(x=>`<div class="annotation"><span>${esc(x.tag_name)}</span><small>${x.value===1?'Present':x.value===0?'Confirmed absent':'Unknown'} · ${esc(statuses[x.status]||x.status)}</small></div>`).join('')||empty('Awaiting annotation')}
 <details><summary>Chart observations (${s.chart_observations.length})</summary>${s.chart_observations.map(x=>`<small class="annotation">${esc(x.chart_name)} · ${x.is_member===1?'Observed on chart':x.is_member===0?'Observed off chart':'Unknown'}</small>`).join('')}</details>
 ${s.lyrics_raw?`<details><summary>Original lyrics</summary><pre>${esc(s.lyrics_raw)}</pre></details>`:''}`;
}
async function openAdd(song){
 const campaigns=state.campaigns;
 if(!campaigns.length){modal('Add to playlist',empty('Create a campaign and playlist first.'));return;}
 modal('Add to playlist',form('add',`<input type="hidden" name="song_id" value="${song}">`+
 field('Target campaign',`<select id="addCampaign">${campaigns.map(c=>opt(c.campaign_id,c.campaign_name,state.c?.campaign_id)).join('')}</select>`)+
 '<div id="addTarget"></div>'+field('Selection note',noteBox('selection_note'))+'<button type="submit" class="primary" disabled>Confirm addition</button>'));
 await fillTarget();
}
async function fillTarget(){
 const box=$('#addTarget'), select=$('#addCampaign'), cid=select.value, button=$('button[type=submit]',body);
 box.textContent='Loading playlists…';button.disabled=true;
 try{const lists=await api(`campaigns/${cid}/playlists`);if(!box.isConnected||select.value!==cid)return;
 box.innerHTML=lists.total?field('Target playlist',`<select name="list">${lists.items.map(x=>opt(x.playlist_id,x.playlist_name+' · '+statuses[x.status],'')).join('')}</select>`):
 empty('This campaign has no playlists yet.')+`<a class="button" href="${url('studio',{c:cid})}" data-act="gotoCampaign" data-id="${cid}">Open campaign to create a playlist</a>`;
 button.disabled=!lists.total;
 }catch(err){if(box.isConnected&&select.value===cid)box.textContent=err.message;}
}
async function clickAction(el){
 const act=el.dataset.act,id=Number(el.dataset.id), s=state;
 if(act==='retry')return render();
 if(act==='page')return go(s.tab,{...Object.fromEntries(s.params),page:id});
 if(act==='campaign'||act==='editCampaign')return campaignForm(act==='editCampaign');
 if(act==='gotoCampaign'){close();return go('studio',{c:id});}
 if(act==='rules')return rulesForm();
 if(act==='newList')return modal('New playlist',form('newList',field('Playlist name',input('playlist_name','',true))+submit('Create playlist')));
 if(act==='song'){
   modal('Song details','<p>Loading track…</p>');const version=dialogVersion;
   try{const song=await api('songs/'+id);if(dialog.open&&version===dialogVersion)modal(song.title,detail(song));}
   catch(err){if(version===dialogVersion)showError(err,body);}return;
 }
 if(act==='add')return openAdd(id);
 if(act==='listSettings')return modal('Playlist settings',form('listSettings',field('Playlist name',input('playlist_name',s.list.playlist_name,true))+field('Status',`<select name="status">${opt('draft','Draft',s.list.status)}${opt('final','Final',s.list.status)}</select>`)+submit('Save playlist')));
 const item=s.list?.items.find(x=>x.song_id===id);
 if(act==='review')return modal('Review track',form('review',`<h3>${esc(item.title)}</h3><input type="hidden" name="song_id" value="${id}">`+field('Review status',`<select name="review_status">${['pending','approved','rejected'].map(v=>opt(v,statuses[v],item.review_status)).join('')}</select>`)+field('Review note',noteBox('review_note',item.review_note))+submit('Save review')));
 if(act==='remove')return modal('Remove track',form('remove',`<p>Remove “${esc(item.title)}” from this playlist?</p><input type="hidden" name="song_id" value="${id}">`+submit('Confirm removal')));
 if(act==='up'||act==='down'){
  const ids=s.list.items.map(x=>x.song_id), to=id+(act==='up'?-1:1);
  [ids[id],ids[to]]=[ids[to],ids[id]];
  const wrapper=el.closest('section');wrapper.inert=true;
  try{await api(`playlists/${s.list.playlist_id}/order`,'PUT',{song_ids:ids});await render();toast('Order saved');}finally{wrapper.inert=false;}
 }
}
document.addEventListener('click',async e=>{
 const el=e.target.closest('[data-act]');if(!el)return;e.preventDefault();
 try{await clickAction(el);}catch(err){showError(err,dialog.open?body:main);}
});
document.addEventListener('change',e=>{
 if(e.target.id==='campaignChoice')go('studio',{c:e.target.value});
 if(e.target.id==='addCampaign')fillTarget();
 if(e.target.matches('.rule-type'))$('input',e.target.closest('.rule')).disabled=e.target.value!=='preferred';
 if(e.target.matches('input[type=file]')){batch=null;$('#importReport').textContent='';}
});
async function previewFile(f){
 const file=f.elements.file.files[0];
 const raw=await file.text();const parsed=JSON.parse(raw.replace(/^\uFEFF/,''));
 const records=Array.isArray(parsed)?parsed:parsed?.records;
 if(!Array.isArray(records)||!records.length)throw Error('Include at least one record. See the example JSON.');
 const report=await api('imports/preview','POST',{records});
 if(!f.isConnected||f.elements.file.files[0]!==file)return;
 const digest=await crypto.subtle.digest('SHA-256',await file.arrayBuffer());
 if(!f.isConnected||f.elements.file.files[0]!==file)return;
 batch={records,file_name:file.name,preview_hash:report.preview_hash,file_hash:Array.from(new Uint8Array(digest),b=>b.toString(16).padStart(2,'0')).join('')};
 $('#importReport').innerHTML=`<h3>Preview · ${esc(file.name)}</h3><p>Rows: ${report.row_count}. Valid: ${report.valid_rows}. Invalid: ${report.invalid_rows}. Duplicate ID groups: ${report.duplicate_source_ids.length}. Conflicting groups: ${report.duplicate_conflict_groups}.</p>`+
 (report.errors.length?'<details open><summary>Validation errors</summary><pre>'+esc(report.errors.map(x=>'Row '+x.row_number+' · '+x.errors.join(' / ')).join('\n'))+'</pre></details>':'')+
 (report.duplicate_source_ids.length?'<details><summary>Duplicate identifiers and conflicting values</summary><pre>'+esc(JSON.stringify({duplicates:report.duplicate_source_ids,conflicts:report.duplicate_conflicts},null,2))+'</pre></details>':'')+
 (report.valid_rows>0?form('commit','<label class="confirm"><input type="checkbox" required> Import valid records and log invalid rows</label>'+submit('Confirm import')):empty('Correct the file and preview it again.'));
}
async function handleForm(f){
 const type=f.dataset.form,s=state,v=Object.fromEntries(new FormData(f));
 if(type==='filter')return go(s.tab,{...v,...(s.c?{c:s.c.campaign_id}:{}),page:1});
 if(type==='preview'){batch=null;$('#importReport').textContent='';return previewFile(f);}
 if(type==='commit'){
  if(!batch)throw Error('Preview the file again.');const data=batch;
  const r=await api('imports','POST',data);if(!f.isConnected||batch!==data)return;batch=null;
  const n=r.counts;
  $('#importReport').innerHTML=`<h3>Batch #${r.import_batch_id} processed</h3><p>Inserted ${n.insert} · Updated ${n.update} · Skipped ${n.skip} · Conflicts ${n.conflict} · Failed ${n.fail}</p><a class="button" href="${esc(url('library',{q:data.records.find(x=>x?.title)?.title||''}))}">Find imported tracks</a>`;return;
 }
 if(type==='campaign'||type==='editCampaign'){
 const c=await api(type==='campaign'?'campaigns':'campaigns/'+s.c.campaign_id,type==='campaign'?'POST':'PATCH',v);
 close();go('studio',{c:c.campaign_id});toast('Campaign saved');return;
 }
 if(type==='rules'){const tags=[];
 for(const row of f.querySelectorAll('.rule')){const rule_type=$('select',row).value;if(!rule_type)continue;const r={tag_code:row.dataset.code,rule_type};if(rule_type==='preferred')r.weight=Number($('input',row).value);tags.push(r);}
 await api(`campaigns/${s.c.campaign_id}/tags`,'PUT',{tags});}
 if(type==='newList'){const p=await api(`campaigns/${s.c.campaign_id}/playlists`,'POST',v);close();go('playlist',{id:p.playlist_id});toast('Playlist created');return;}
 if(type==='add'){await api(`playlists/${Number(v.list)}/items`,'POST',{song_id:Number(v.song_id),selection_note:v.selection_note});}
 if(type==='listSettings')await api('playlists/'+s.list.playlist_id,'PATCH',v);
 if(type==='review')await api(`playlists/${s.list.playlist_id}/items/${v.song_id}`,'PATCH',{review_status:v.review_status,review_note:v.review_note});
 if(type==='remove')await api(`playlists/${s.list.playlist_id}/items/${v.song_id}`,'DELETE');
 close();await render();toast(type==='add'?'Added to playlist for review':'Saved');
}
document.addEventListener('submit',async e=>{
 const f=e.target.closest('form[data-form]');if(!f)return;e.preventDefault();if(f.dataset.busy)return;
 f.dataset.busy='true';const b=$('[type=submit]',f);if(b)b.disabled=true;
 const file=f.querySelector('input[type=file]');if(file)file.disabled=true;
 const commitFile=f.dataset.form==='commit'?main.querySelector('input[type=file]'):null;
 const previewButton=commitFile?.form.querySelector('[type=submit]');
 if(commitFile){commitFile.disabled=true;previewButton.disabled=true;}
 const error=$('.error',f);if(error)error.textContent='';
 try{await handleForm(f);}catch(err){if(f.isConnected)showError(err,f);}
 finally{delete f.dataset.busy;if(b)b.disabled=false;if(file)file.disabled=false;if(commitFile){commitFile.disabled=false;previewButton.disabled=false;}}
});
window.addEventListener('hashchange',render);
render();

