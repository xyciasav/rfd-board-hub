import {confirmDialog} from './ui-dialog.js';

const fileData=file=>new Promise((resolve,reject)=>{
 const reader=new FileReader();
 reader.onload=()=>resolve(reader.result);
 reader.onerror=()=>reject(Error('Could not read the file'));
 reader.readAsDataURL(file);
});
const size=value=>value>1e6?`${(value/1e6).toFixed(1)} MB`:`${Math.ceil(value/1000)} KB`;
const groupOf=item=>item.group||'General';
const supported=new Set(['image/png','image/jpeg','image/webp','application/pdf']);

export async function renderMarketingWorkspace({api,esc}){
 const root=document.querySelector('#marketing-board');
 const canEdit=document.body.dataset.canEdit==='true';
 let library={items:[],folders:[]},current=null;
 async function refresh(message=''){
  try{library=await api('/api/marketing-assets');render(message);}
  catch(error){root.textContent=error.message;}
 }
 function render(message=''){
  const folders=[...new Set([...(library.folders||[]),...library.items.map(groupOf)])].sort((a,b)=>a.localeCompare(b));
  const files=current===null?[]:library.items.filter(item=>groupOf(item)===current);
  root.innerHTML=`<article class="print-library">
   <div class="section-head"><div><p class="eyebrow">Print library</p><h3>${current===null?'Flyers &amp; handouts':esc(current)}</h3></div>${current!==null?'<button type="button" class="secondary" data-folder-home>All folders</button>':''}</div>
   ${current===null&&canEdit?'<form class="asset-folder-form"><label>New folder<input name="name" required maxlength="80" placeholder="Brand assets"></label><button>Create folder</button></form>':''}
   ${current!==null&&canEdit?'<form class="asset-folder-form"><label>Files to upload<input name="files" type="file" accept="image/jpeg,image/png,image/webp,application/pdf" multiple required></label><button>Upload files</button></form>':''}
   <p class="asset-library-status muted" role="status"></p>
   ${current===null?`<div class="asset-folder-grid">${folders.map((folder,index)=>{
    const count=library.items.filter(item=>groupOf(item)===folder).length;
    return `<button class="asset-folder-card" type="button" data-folder="${index}"><span class="asset-folder-icon" aria-hidden="true"></span><strong>${esc(folder)}</strong><small>${count} ${count===1?'file':'files'}</small></button>`;
   }).join('')||'<p class="muted">No folders yet.</p>'}</div>`:`<div class="asset-gallery">${files.map(item=>`<div class="asset-card"><div class="asset-thumb">${item.mime.startsWith('image/')?`<img src="/api/marketing-assets/${encodeURIComponent(item.id)}/preview" alt="${esc(item.name)}" loading="lazy">`:'<span class="pdf-tile">PDF</span>'}</div><div class="asset-info"><b>${esc(item.name)}</b><small>${size(item.size)} · ${new Date(item.uploadedAt).toLocaleDateString()}</small><div class="row-actions"><a class="ui-button secondary" href="/api/marketing-assets/${encodeURIComponent(item.id)}/download">Download</a>${canEdit?`<button type="button" class="danger secondary" data-delete-asset="${esc(item.id)}">Delete</button>`:''}</div></div></div>`).join('')||'<p class="muted">This folder is empty.</p>'}</div>`}
  </article>`;
  const status=root.querySelector('.asset-library-status');
  status.textContent=message;
  root.querySelectorAll('[data-folder]').forEach(button=>button.onclick=()=>{current=folders[Number(button.dataset.folder)];render();root.querySelector('[data-folder-home]').focus();});
  const back=root.querySelector('[data-folder-home]');
  if(back)back.onclick=()=>{const previous=current;current=null;render();root.querySelector(`[data-folder="${folders.indexOf(previous)}"]`)?.focus();};
  root.querySelectorAll('[data-delete-asset]').forEach(button=>button.onclick=async()=>{
   const item=files.find(file=>file.id===button.dataset.deleteAsset);
   if(!item||!await confirmDialog({title:'Delete this asset?',message:`“${item.name}” will be removed from this folder.`,confirmLabel:'Delete asset',danger:true}))return;
   button.disabled=true;
   try{await api('/api/marketing-assets/'+encodeURIComponent(item.id),{method:'DELETE'});await refresh('Asset deleted.');}
   catch(error){button.disabled=false;status.textContent=error.message;}
  });
  const form=root.querySelector('form');
  if(!form)return;
  form.onsubmit=async event=>{
   event.preventDefault();
   const controls=[...form.elements],folder=current;
   controls.forEach(control=>control.disabled=true);
   if(back)back.disabled=true;
   try{
    if(folder===null){
     const result=await api('/api/marketing-folders',{method:'POST',body:JSON.stringify({name:form.elements.name.value})});
     current=result.name;
     await refresh();
     return;
    }
    const selected=[...form.elements.files.files],failed=[];
    let uploaded=0;
    for(const [index,file] of selected.entries()){
     status.textContent=`Uploading ${index+1} of ${selected.length}…`;
     try{
      if(!supported.has(file.type)||file.size>20_000_000||!file.size)throw Error('Choose a JPG, PNG, WebP, or PDF up to 20 MB.');
      await api('/api/marketing-assets',{method:'POST',body:JSON.stringify({name:file.name,group:folder,mime:file.type,data:await fileData(file)})});
      uploaded++;
     }catch(error){failed.push(`${file.name}: ${error.message}`);}
    }
    await refresh(`Uploaded ${uploaded} of ${selected.length} files.${failed.length?' '+failed.join(' '):''}`);
   }catch(error){status.textContent=error.message;}
   finally{controls.forEach(control=>control.disabled=false);if(back)back.disabled=false;}
  };
 }
 root.textContent='Loading folders…';
 await refresh();
}
