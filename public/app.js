import {renderInsightsPage} from './insights-wrapper.js';
import {renderDonationLetters as renderDonationLettersBase} from './marketing-workspace.js';
import {renderMarketingWorkspace} from './marketing-library.js';
import {renderLobbying} from './lobbying.js';
import {renderVolunteers} from './volunteers.js';
import {renderGrants} from './grants.js';
import {openEmailDialog} from './email-dialog.js';
import {confirmDialog,inputDialog,messageDialog} from './ui-dialog.js';
import {renderNewsletterDesk,openNewsletterEditor} from './newsletter-editor.js';
import {setupFinanceWorkspace} from './finance-workspace.js?v=1.16.24';
import {renderBoardRoom} from './board-room.js';
import {renderPrograms} from './programs.js';
import {renderSignup} from './signup.js';
import {renderWebsite} from './website.js';
import {renderLivingLoud} from './living-loud.js';
import {renderEventRegistrations} from './event-registrations.js';
const $=s=>document.querySelector(s), $$=s=>[...document.querySelectorAll(s)];let state={};
async function renderDonationLetters(context){await renderDonationLettersBase(context);const root=$('#donation-letters'),form=root.querySelector('#pdf-form'),business=form.elements.businessName.closest('label');business.insertAdjacentHTML('afterend','<label>Recipient email <span class="muted">Optional; used only when you choose Send email after review</span><input name="recipientEmail" type="email" placeholder="person@example.com"></label>');const {items}=await api('/api/pdf-jobs');root.querySelectorAll('[data-delete-pdf]').forEach(button=>{const item=items.find(x=>x.id===button.dataset.deletePdf),email=document.createElement('button');email.type='button';email.className='secondary';email.textContent='Send email';button.before(email);email.onclick=()=>openEmailDialog({title:'Send donation letter',email:item?.recipientEmail||item?.lastEmailedTo||'',description:'The reviewed PDF will be attached to this email.',send:address=>api(`/api/pdf-jobs/${item.id}/email-safe`,{method:'POST',body:JSON.stringify({email:address})})})})}
const usernameLabel=$('#login-form label');usernameLabel.childNodes[0].textContent='Username';const usernameInput=$('#login-form [name="name"]');usernameInput.autocomplete='username';usernameInput.autocapitalize='none';usernameInput.spellcheck=false;
const passwordLabel=$$('#login-form label')[1];passwordLabel.childNodes[0].textContent='Password';const eventsNav=$('[data-page="living"]');eventsNav.textContent='Events';const eventsHeading=$('#page-living h2');eventsHeading.textContent='Events';$('#page-living .eyebrow').textContent='Event home';
const loginMark=$('.login-card .mark');if(loginMark)loginMark.outerHTML='<img class="login-logo" src="/rfd-logo-color.png" alt="Rage for Democracy">';const sidebarMark=$('.brand .wordmark');if(sidebarMark)sidebarMark.outerHTML='<img class="brand-logo" src="/rfd-logo-white.png" alt="Rage for Democracy">';
$('.privacy')?.remove();$('#settings-form').autocomplete='off';$$('#settings-form input[type="password"]').forEach(input=>{input.autocomplete='new-password';input.setAttribute('data-1p-ignore','true');input.setAttribute('data-lpignore','true')});
const manifest=document.createElement('link');manifest.rel='manifest';manifest.href='/manifest.webmanifest';document.head.append(manifest);for(const href of ['/mobile.css?v=1.16.24','/insights-rich.css?v=1.16.24','/insights-semantic.css?v=1.16.24','/living-loud.css?v=1.16.24','/event-registrations.css?v=1.16.24']){const link=document.createElement('link');link.rel='stylesheet';link.href=href;document.head.append(link)}
if('serviceWorker' in navigator)addEventListener('load',()=>navigator.serviceWorker.register('/service-worker.js?v=1.16.24',{updateViaCache:'none'}));
async function api(path,options={}){const r=await fetch(path,{headers:{'content-type':'application/json'},...options});const d=await r.json().catch(()=>{throw Error(`Hub returned an unexpected response (HTTP ${r.status}). Reload the page and try again.`)});if(r.status===401){showLogin(true);throw Error(d.error)}if(!r.ok)throw Error(d.error||'Request failed');return d}
const money=n=>new Intl.NumberFormat('en-US',{style:'currency',currency:'USD'}).format(Number(n||0)), date=v=>v?new Date(`${v}T12:00:00`).toLocaleDateString('en-US',{month:'short',day:'numeric',year:'numeric'}):'No date';
const loginForm=$('#login-form'),loginAnchor=document.createComment('Login form');
function showLogin(expired=false){if(loginAnchor.isConnected)loginAnchor.replaceWith(loginForm);document.querySelectorAll('dialog[open]').forEach(dialog=>dialog.close());document.querySelectorAll('dialog input[type="password"]').forEach(input=>input.value='');$('#login').classList.remove('hidden');$('#shell').classList.add('hidden');$('#login-error').textContent=expired?'Your session expired. Please sign in again.':''}function showShell(){if(loginForm.isConnected){loginForm.reset();loginForm.replaceWith(loginAnchor);} $('#login').classList.add('hidden');$('#shell').classList.remove('hidden') }
async function boot(){const s=await api('/api/session'),version=`v${s.version||'unknown'}`;state.session=s;document.body.dataset.role=s.role||'viewer';document.body.dataset.canEdit=String(Boolean(s.permissions?.edit));document.title=`RFD Board Hub · ${version}`;const loginVersion=document.createElement('small');loginVersion.className='app-version login-version';loginVersion.textContent=version;$('#login-form').append(loginVersion);const sidebarVersion=document.createElement('small');sidebarVersion.className='app-version';sidebarVersion.textContent=version;$('.aside-foot').prepend(sidebarVersion);if(s.keycloak){const label=$('#login-form label');label.childNodes[0].textContent='Username';$('#login-form [name="name"]').autocomplete='username'}if(!s.authenticated)return showLogin();showShell();$('#member-name').innerHTML=`${esc(s.name)} <small class="role-badge">${esc(s.role||'viewer')}</small>`;settingsNav.hidden=!s.permissions?.admin;if(new URLSearchParams(location.search).get('workspace')==='marketing'){await loadHome();await openPage('marketing');}else await loadHome()}
$('#login-form').addEventListener('submit',async e=>{e.preventDefault();const f=new FormData(e.currentTarget);try{await api('/api/login',{method:'POST',body:JSON.stringify(Object.fromEntries(f))});location.reload()}catch(x){$('#login-error').textContent=x.message}});$('#logout').onclick=async()=>{await api('/api/logout',{method:'POST'});showLogin()};
$$('#nav button').forEach(b=>b.onclick=()=>openPage(b.dataset.page));async function openPage(name){$$('.page').forEach(x=>x.classList.toggle('active',x.id===`page-${name}`));$$('#nav button').forEach(x=>x.classList.toggle('active',x.dataset.page===name));$('aside').classList.remove('open');const titles={home:'Good work starts here.',boardroom:'Prepare, decide, and follow through.',living:'The event at a glance.',programs:'Keep every program organized.',transactions:'Plan and account for every dollar.',marketing:'Coordinate the message and measure results.',newsletter:'Shape the next issue.',volunteers:'Recognize every hour people give.',signup:'Welcome people into the movement.',website:'Keep the public website current.'};$('#page-title').textContent=titles[name];if(name==='home')await loadHome();if(name==='boardroom')await renderBoardRoom({api,esc,date});if(name==='programs')await renderPrograms({api,esc,date});if(name==='signup')await renderSignup({api,esc,date});if(name==='website')await renderWebsite({api,esc,date});if(name==='transactions'){await loadTransactions();await setupFinanceWorkspace({api,esc,date,money,editTransaction:id=>openModal('transaction',state.transactions.find(item=>item.id===id))})}if(name==='marketing')await loadMarketing();if(name==='newsletter')await loadNewsletters();if(name==='living')await loadService('living');if(name==='volunteers')await renderVolunteers({api,esc,date})}
$('#menu').onclick=()=>$('aside').classList.toggle('open');
$$('#modal [value="cancel"]').forEach(button=>button.addEventListener('click',event=>{event.preventDefault();$('#modal').close()}));
$$('#settings-modal [value="cancel"]').forEach(button=>button.addEventListener('click',event=>{event.preventDefault();$('#settings-modal').close()}));
$('#settings').hidden=true;const settingsNav=document.createElement('button');settingsNav.className='text-button settings-nav';settingsNav.textContent='Settings';$('.aside-foot').insertBefore(settingsNav,$('#logout'));settingsNav.onclick=()=>$('#settings').click();
$('#settings').onclick=async()=>{const {integrations:i}=await api('/api/integrations'),f=$('#settings-form');f.elements.kaneoUrl.value=i.kaneo?.url||'';f.elements.kaneoToken.value=i.kaneo?.token||'';f.elements.kaneoProject.value=i.kaneo?.project||'';f.elements.eventbriteEventId.value=i.eventbrite.eventId||'';f.elements.eventbriteToken.value=i.eventbrite.token||'';f.elements.bufferToken.value=i.buffer.token||'';f.elements.facebookChannel.value=i.buffer.facebookChannel||'';f.elements.instagramChannel.value=i.buffer.instagramChannel||'';$('#settings-modal').showModal()};
$('#settings-form').addEventListener('submit',async e=>{e.preventDefault();if(e.submitter?.value==='cancel')return $('#settings-modal').close();const f=e.currentTarget.elements,payload={integrations:{kaneo:{url:f.kaneoUrl.value,token:f.kaneoToken.value,project:f.kaneoProject.value},eventbrite:{eventId:f.eventbriteEventId.value,token:f.eventbriteToken.value},buffer:{token:f.bufferToken.value,facebookChannel:f.facebookChannel.value,instagramChannel:f.instagramChannel.value}}};try{await api('/api/integrations',{method:'PUT',body:JSON.stringify(payload)});$('#settings-modal').close();await loadHome()}catch(x){$('#settings-error').textContent=x.message}});
async function loadHome(){
 const d=await api('/api/dashboard');
 const home=$('#page-home'),header=home.querySelector('.overview-header'),greeting=header.querySelector('h2');
 greeting.textContent=`Welcome back, ${state.session?.name?.trim().split(/\s+/)[0]||'board member'}.`;
 const profile=$('#overview-profile');
 profile.textContent=(state.session?.name||'Board member').trim().split(/\s+/).slice(0,2).map(word=>word[0]).join('').toUpperCase();
 profile.title=state.session?.name||'Board member';
 if(!header.querySelector('.overview-date')){
  const day=document.createElement('p');day.className='overview-date';
  day.textContent=new Intl.DateTimeFormat(undefined,{dateStyle:'full',timeZone:'America/Los_Angeles'}).format(new Date());
  greeting.after(day);
 }
 const theme=$('#overview-theme');
 const themeKey='rfd.overview.theme.'+(state.session?.preferenceKey||'');
 let light=false;
 try{light=localStorage.getItem(themeKey)==='light';}catch{}
 const applyTheme=()=>{
  home.dataset.theme=document.documentElement.dataset.hubTheme=light?'light':'dark';
  theme.textContent=light?'Dark mode':'Light mode';
  theme.setAttribute('aria-pressed',String(light));
 };
 theme.onclick=()=>{light=!light;applyTheme();try{localStorage.setItem(themeKey,home.dataset.theme);}catch{}};
 applyTheme();
 const summary=$('#summary'),projectList=$('#overview-projects');
 summary.replaceChildren();
 projectList.textContent='Loading projects…';
 $('#attention').innerHTML=(d.upcoming||[]).map(item=>`<div class="attention-row"><b>${esc(item.title)}</b> · ${date(item.date.slice(0,10))}</div>`).join('')||'<p class="muted">No upcoming published events.</p>';
 $('#activity').innerHTML=d.activity.filter(item=>item.action!=='integrations.update').map(item=>`<div class="row"><b>${esc(item.user)}</b> · ${esc(item.action.replace(/[._-]/g,' '))}<br><span class="muted">${esc(item.label)}</span></div>`).join('')||'<p class="muted">No recent activity.</p>';
 const links=$('#overview-links');
 const quickLink=(label,value,icon)=>{
  try{const url=new URL(value);if(!['http:','https:'].includes(url.protocol)||url.username||url.password)return;const link=document.createElement('a');link.href=url.href;link.target='_blank';link.rel='noopener noreferrer';link.innerHTML=`<span aria-hidden="true" class="overview-link-icon">${esc(icon)}</span><span>${esc(label)}</span><span class="overview-link-arrow" aria-hidden="true">↗</span>`;links.append(link);}catch{}
 };
 links.replaceChildren();
 quickLink('Project tracker','https://projects.ragefordemocracy.com','▤');
 quickLink('Public website','https://ragefordemocracy.com','◎');
 quickLink('Knowledge base',d.overviewLinks?.notion,'▣');
 $('#refresh-overview').onclick=loadHome;
 const preview=$('#overview-preview');
 preview.textContent='Loading Kaneo tasks…';
 void renderConnectedLibrary($('#overview-docs'),'/api/nootion');
 try{
  const {projects,matched,tasks,error}=await api('/api/kaneo-work');
  if(error)throw Error(error);
  tasks.sort((a,b)=>(a.due_date||'9999').localeCompare(b.due_date||'9999'));
  const today=new Intl.DateTimeFormat('sv-SE',{timeZone:'America/Los_Angeles'}).format(new Date());
  summary.innerHTML=metric('My open tasks',matched?tasks.length:'—')+metric('My overdue tasks',matched?tasks.filter(t=>t.due_date&&t.due_date.slice(0,10)<today).length:'—')+metric('Active projects',projects.length);
  const actionable=tasks.filter(task=>!/\b(?:waiting|awaiting|blocked|on hold)\b/i.test(String(task.status||'').replace(/[-_]+/g,' ')));
  preview.innerHTML=!matched?'<p class="muted">No unique Kaneo account matches your Hub name. Open Kaneo to check your assignments.</p>':actionable.map(task=>`<a class="overview-preview-row" href="${esc(task.url)}" target="_blank" rel="noopener noreferrer"><span><strong>${esc(task.title)}</strong><small>${esc(task.project)}</small></span><span class="overview-chip">${esc(task.due_date?date(task.due_date.slice(0,10)):task.status)}</span></a>`).join('')||'<p class="muted">No tasks need your attention right now.</p>';
  projectList.innerHTML=projects.map(p=>`<div class="overview-project"><strong>${esc(p.title)}</strong><a href="${esc(p.url)}" target="_blank" rel="noopener noreferrer">Kaneo</a></div>`).join('')||'<p class="muted">No active projects.</p>';
 }catch(error){preview.textContent=error.message;projectList.textContent='Projects unavailable.';}
}
async function renderConnectedLibrary(host,path){
 if(!host)return;
 host.textContent='Loading…';
 try{
  const data=await api(path);
  if(!data.configured){host.textContent='This integration has not been configured.';return;}
  const canva=path==='/api/canva';
  host.replaceChildren();
  if(data.error||data.partial||!data.items.length){
   const note=document.createElement('p');note.textContent=data.error||(data.partial?'Some selected documents are unavailable.':'No items to show.');host.append(note);
  }
  const cards=document.createElement('div');
  cards.className='connected-cards';
  host.append(cards);
  const items=host.id==='overview-docs'?data.items.slice(0,3):data.items;
  for(const item of items){
   if(canva){
    const link=connectedCard(item,'Canva design');
    if(!link)continue;
    if(URL.canParse(item.thumbnail)){
     const url=new URL(item.thumbnail);
     if(url.protocol==='https:'&&(url.hostname==='canva.com'||url.hostname.endsWith('.canva.com'))){
      const img=document.createElement('img');img.src=url.href;img.alt='';img.loading='lazy';img.referrerPolicy='no-referrer';
      img.addEventListener('error',()=>img.remove(),{once:true});link.prepend(img);
     }
    }
    cards.append(link);
   }else{
    for(const doc of host.id==='overview-docs'?[item]:[item,...(item.links||[])]){
     const link=connectedCard(doc,'Nootion document');
     if(link&&!Array.from(cards.querySelectorAll('a')).some(existing=>existing.href===link.href))cards.append(link);
    }
   }
  }
  if(canva){
   const settings=document.createElement('details'),label=document.createElement('summary'),link=document.createElement('a');
   settings.className='canva-settings';
   settings.open=!data.connected;
   label.textContent='Canva settings';
   link.className='ui-button secondary';
   link.href='/api/canva/connect';
   link.textContent=data.connected?'Reconnect Canva':'Connect your Canva account';
   settings.append(label,link);
   host.append(settings);
  }
 }catch(error){host.textContent=error.message;}
}
function connectedCard(item,label){
 if(!URL.canParse(item.url))return null;
 const url=new URL(item.url);
 if(!['http:','https:'].includes(url.protocol)||url.username||url.password)return null;
 const link=document.createElement('a');link.className='connected-card';link.href=url.href;link.target='_blank';link.rel='noopener noreferrer';
 const caption=document.createElement('div'),type=document.createElement('small'),title=document.createElement('strong');
 type.textContent=label;title.textContent=item.title;caption.append(type,title);link.append(caption);return link;
}
async function loadMarketingDeadlines(){
 const host=$('#marketing-deadlines');host.textContent='Loading Kaneo tasks…';
 try{
  const [{configured,tasks,error},dashboard]=await Promise.all([api('/api/marketing-workspace'),api('/api/dashboard')]);
  const records=[...(tasks||[]),...(dashboard.upcoming||[]).map(event=>({title:event.title,project:'Public calendar',assignees:[],dueDate:event.date}))].sort((a,b)=>(a.dueDate||'9999').localeCompare(b.dueDate||'9999'));
  const today=new Intl.DateTimeFormat('sv-SE',{timeZone:'America/Los_Angeles'}).format(new Date());
  host.innerHTML=(error||!configured?`<p class="muted">${esc(error||'Connect Kaneo in Settings to see campaign tasks.')}</p>`:'')+records.slice(0,8).map(task=>{
   const due=task.dueDate?.slice(0,10),late=due&&due<today;
   const tag=task.url?'a':'div',link=task.url?`href="${esc(task.url)}" target="_blank" rel="noopener noreferrer"`:'';
   return `<${tag} class="overview-preview-row" ${link}><span><strong>${esc(task.title)}</strong><small>${esc([task.project,...task.assignees].join(' · '))}</small></span><span class="overview-chip ${late?'overview-overdue':''}">${due?esc((late?'Overdue · ':'')+date(due)):'No due date'}</span></${tag}>`;
  }).join('')+(!records.length?'<p class="muted">No open campaign tasks or upcoming events.</p>':'');
 }catch(error){host.textContent=error.message;}
}
async function loadMarketingPerformance(){
 const requests=await Promise.allSettled([api('/api/insights?days=30&platform=all'),api('/api/marketing-traffic')]);
 const [social,traffic]=requests.map(request=>request.status==='fulfilled'?request.value:null);
 const number=value=>value==null?'—':Number(value).toLocaleString();
 const kpi=(value,label)=>`<strong class="marketing-kpi-value">${number(value)}</strong><small>${esc(label)}</small>`;
 const comparison=(current,previous)=>{
  if(current==null||previous==null)return '';
  const delta=Number(current)-Number(previous);
  if(!Number.isFinite(delta))return '';
  const cls=delta>0?'marketing-up':delta<0?'marketing-down':'';
  const amount=previous>0?`${Math.abs(delta/previous*100).toFixed(1)}%`:number(Math.abs(delta));
  return `<small class="${cls}">${delta>0?'+':delta<0?'−':''}${amount} vs. prior 30 days</small>`;
 };
 for(const platform of ['Facebook','Instagram']){
  const summary=social?.data?.platforms?.[platform],totals=summary?.totals,prior=summary?.previous?.totals;
  const metric=[['followers','Followers'],['followercount','Followers'],['follows','New follows'],['newfollows','New follows'],['reach','Reach']].find(([key])=>totals?.[key]!=null);
  $('#marketing-'+platform.toLowerCase()).innerHTML=metric?kpi(totals[metric[0]],metric[1]+' · Last 30 days')+comparison(totals[metric[0]],prior?.[metric[0]]):kpi(null,social?.configured?'Metric unavailable':'Connect Buffer for social analytics');
 }
 $('#marketing-pageviews').innerHTML=kpi(traffic?.pageviews,'Last 30 days');
 $('#marketing-traffic').innerHTML=kpi(traffic?.visitors,traffic?.error||(!traffic?.configured?'Connect Umami for website analytics':'Unique visitors · Last 30 days'));
 $('#marketing-traffic').insertAdjacentHTML('beforeend',comparison(traffic?.visitors,traffic?.previousVisitors));
 if(traffic?.warning){
  const warning=document.createElement('small');warning.textContent=traffic.warning;
  $('#marketing-traffic').append(warning);
 }
 const points=(traffic?.trend||[]).filter(point=>point.date&&point.views!=null);
 renderTrafficChart($('#marketing-trend'),points,traffic?.pageviews);
 const topPosts=[...(social?.data?.current?.posts||[])].sort((a,b)=>b.derivedEngagements-a.derivedEngagements).slice(0,4).map(post=>({title:String(post.text||'Social post').slice(0,100),label:`${post.platform||'Social'} · ${number(post.derivedEngagements)} engagements`,url:post.externalLink}));
 const site='https://ragefordemocracy.com';
 const topPages=(traffic?.top||[]).filter(page=>/^\/(?!\/)/.test(page.path)&&URL.canParse(page.path,site)&&new URL(page.path,site).origin===site).map(page=>({title:page.path,label:`Website · ${number(page.views)} pageviews`,url:new URL(page.path,site).href}));
 const host=$('#marketing-top');host.replaceChildren();
 for(const item of [...topPages,...topPosts]){const card=connectedCard(item,item.label);if(card)host.append(card);}
 if(!host.children.length)host.textContent='Top pages and posts appear when analytics are available.';
}
function renderTrafficChart(host,points,total){
 if(!points.length){host.innerHTML='<p class="muted">No website traffic trend is available yet.</p>';return;}
 const fmt=value=>Number(value).toLocaleString();
 const day=value=>new Date(value+'T12:00:00').toLocaleDateString(undefined,{month:'short',day:'numeric'});
 const peak=points.reduce((highest,point)=>point.views>highest.views?point:highest);
 const roughStep=Math.max(1,peak.views/4),unit=10**Math.floor(Math.log10(roughStep));
 const step=([1,2,2.5,5,10].find(value=>value*unit>=roughStep)||10)*unit;
 const ceiling=step*4;
 const shownTotal=total??points.reduce((sum,point)=>sum+point.views,0);
 host.innerHTML=`<div class="traffic-summary"><span><strong>${fmt(shownTotal)}</strong> pageviews</span><span><strong>${fmt(Math.round(points.reduce((sum,point)=>sum+point.views,0)/points.length))}</strong> daily average</span><span><strong>${fmt(peak.views)}</strong> peak on ${esc(day(peak.date))}</span></div>
 <div class="traffic-chart"><div class="traffic-y" aria-hidden="true">${[4,3,2,1,0].map(i=>`<span>${fmt(i*step)}</span>`).join('')}</div>
 <div class="traffic-plot" role="group" aria-label="Daily pageviews">${points.map((point,i)=>`<button type="button" class="traffic-day" data-day="${i}" aria-label="${esc(day(point.date))}, ${fmt(point.views)} pageviews" aria-pressed="false"><span aria-hidden="true"></span></button>`).join('')}</div>
 <div class="traffic-x" aria-hidden="true">${[...new Set([0,Math.round((points.length-1)/3),Math.round((points.length-1)*2/3),points.length-1])].map(i=>`<span>${esc(day(points[i].date))}</span>`).join('')}</div></div>
 <p class="traffic-readout muted" role="status"></p>`;
 const buttons=[...host.querySelectorAll('.traffic-day')],readout=host.querySelector('.traffic-readout');
 const select=button=>{
  const point=points[Number(button.dataset.day)];
  buttons.forEach(item=>item.setAttribute('aria-pressed',String(item===button)));
  readout.textContent=`${day(point.date)} · ${fmt(point.views)} pageviews`;
 };
 buttons.forEach((button,index)=>{
  const height=Math.max(.7,points[index].views/ceiling*100);
  button.firstElementChild.style.height=`${height}%`;
  button.addEventListener('mouseenter',()=>select(button));
  button.addEventListener('focus',()=>select(button));
  button.addEventListener('click',()=>select(button));
  button.addEventListener('keydown',event=>{
   const offset=event.key==='ArrowLeft'?-1:event.key==='ArrowRight'?1:0;
   if(offset){event.preventDefault();buttons[index+offset]?.focus();}
  });
 });
 select(buttons[points.indexOf(peak)]);
}
const metric=(label,value)=>`<div class="metric"><span>${label}</span><b>${value}</b></div>`;
const transactionFees=item=>Array.isArray(item.fees)?item.fees.filter(x=>Number(x.amount)>0):(Number(item.processingFee)>0?[{provider:item.processor||'Other',type:'Processing fee',amount:Number(item.processingFee)}]:[]),feeTotal=item=>transactionFees(item).reduce((sum,x)=>sum+Number(x.amount||0),0);
async function loadTransactions(){const [{items},{events}]=await Promise.all([api('/api/transactions'),api('/api/events')]);state.transactions=items;state.events=events||[];const isInKind=x=>x.type==='Income'&&x.contributionType&&x.contributionType!=='Cash',income=items.filter(x=>x.type==='Income'&&!isInKind(x)).reduce((s,x)=>s+ +x.amount,0),inKind=items.filter(isInKind).reduce((s,x)=>s+ +x.amount,0),expense=items.filter(x=>x.type==='Expense').reduce((s,x)=>s+ +x.amount,0);$('#finance-cards').innerHTML=metric('Cash income',money(income))+metric('Expenses',money(expense))+metric('In-kind support',money(inKind))+metric('Cash net',money(income-expense));$('#transactions-table').innerHTML=items.length?`<table><thead><tr><th>Date</th><th>Description</th><th>Event</th><th>Category</th><th>Form</th><th>Type</th><th>Amount / value</th><th>Fees</th><th>Receipt</th><th></th></tr></thead><tbody>${items.map(x=>`<tr><td>${date(x.date)}</td><td><b>${esc(x.description)}</b>${x.donor?`<small class="fee-summary">From ${esc(x.donor)}</small>`:''}${(x.reports||[]).length?`<small class="report-count">⚑ ${(x.reports||[]).length} report${x.reports.length===1?'':'s'}</small>`:''}</td><td>${esc(x.event||'—')}</td><td>${esc(x.category)}</td><td>${x.type==='Income'?`${esc(x.contributionType||'Cash')}${isInKind(x)&&x.inKindStatus?`<small class="fee-summary">${esc(x.inKindStatus)}</small>`:''}`:'—'}</td><td>${esc(x.type)}</td><td class="amount ${x.type}">${money(x.amount)}</td><td>${feeTotal(x)?`<b class="fee-cost">${money(feeTotal(x))}</b><small class="fee-summary">${transactionFees(x).length} charge${transactionFees(x).length===1?'':'s'}</small>`:'—'}</td><td>${x.receipt?`<a href="/api/transactions/${x.id}/receipt" target="_blank">View</a>`:'—'}</td><td><div class="row-actions">${state.session?.role==='viewer'?`<button class="report-flag" data-report-transaction="${x.id}" title="Report something that needs review" aria-label="Report ${esc(x.description)}">⚑</button>`:''}<button class="table-action" data-edit-transaction="${x.id}">Edit</button><button class="table-action danger" data-delete-transaction="${x.id}">Delete</button></div></td></tr>`).join('')}</tbody></table>`:'<div class="empty">No transactions yet. Add the first contribution or expense.</div>';$$('[data-report-transaction]').forEach(button=>button.onclick=async()=>{const item=state.transactions.find(x=>x.id===button.dataset.reportTransaction),message=await inputDialog({title:'Report this transaction',message:`Tell the finance team what looks off about “${item.description}”.`,label:'What needs review?',placeholder:'Amount, category, duplicate entry, missing receipt…',confirmLabel:'Send report'});if(!message)return;await api(`/api/transactions/${item.id}/reports`,{method:'POST',body:JSON.stringify({message})});await messageDialog({title:'Report sent',message:'The finance team can now see this transaction was flagged for review.'});await loadTransactions()});$$('[data-delete-transaction]').forEach(button=>button.onclick=async()=>{const item=state.transactions.find(x=>x.id===button.dataset.deleteTransaction);if(!item||!await confirmDialog({title:'Delete transaction?',message:`“${item.description}” will be permanently removed.`,confirmLabel:'Delete transaction',danger:true}))return;button.disabled=true;try{await api(`/api/transactions/${item.id}`,{method:'DELETE'});await loadTransactions();await loadHome()}catch(error){button.disabled=false;await messageDialog({title:'Could not delete transaction',message:error.message})}})}
async function loadMarketing(){const {items}=await api('/api/marketing');state.marketing=items;const statuses=['Planned','In progress','Done'];$('#marketing-board').innerHTML=statuses.map(s=>`<div class="column"><h3>${s}</h3>${items.filter(x=>x.status===s).map(x=>`<div class="task"><b>${esc(x.title)}</b><p>${esc(x.channel||'General')}</p><small>${esc(x.owner||'Unassigned')} · ${date(x.due)}</small></div>`).join('')||'<p class="muted">Nothing here</p>'}</div>`).join('')}
const transactionObserver=new MutationObserver(()=>{if(state.session?.role==='viewer')return;$$('#transactions-table tbody tr').forEach((row,index)=>{if(row.querySelector('[data-report-transaction],[data-report-any]'))return;const actions=row.querySelector('.row-actions'),item=state.transactions?.[index];if(actions&&item)actions.insertAdjacentHTML('afterbegin',`<button class="report-flag" data-report-any="${item.id}" title="Report something that needs review" aria-label="Report ${esc(item.description)}">⚑</button>`)})});transactionObserver.observe($('#transactions-table'),{childList:true,subtree:true});document.addEventListener('click',async event=>{const button=event.target.closest('[data-report-any]');if(!button)return;const item=state.transactions.find(x=>x.id===button.dataset.reportAny),message=await inputDialog({title:'Report this transaction',message:`Tell the finance team what looks off about “${item.description}”.`,label:'What needs review?',placeholder:'Amount, category, duplicate entry, missing receipt…',confirmLabel:'Send report'});if(!message)return;await api(`/api/transactions/${item.id}/reports`,{method:'POST',body:JSON.stringify({message})});await messageDialog({title:'Report sent',message:'The finance team can now see this transaction was flagged for review.'});await loadTransactions()});
loadMarketing=()=>Promise.all([loadMarketingDeadlines(),loadMarketingPerformance(),renderConnectedLibrary($('#marketing-canva'),'/api/canva'),renderConnectedLibrary($('#marketing-docs'),'/api/nootion')]);
async function loadNewsletters(){const {items}=await api('/api/newsletters');state.newsletters=items;$('#newsletter-list').innerHTML=items.length?items.map(x=>`<div class="issue"><div class="section-head"><div><h3>${esc(x.title)}</h3><p class="muted">Writer: ${esc(x.writer||'Unassigned')} · ${date(x.due)}</p></div><span class="pill">${esc(x.status)}</span></div><div class="issue-meta">${(x.sections||[]).map(s=>`<span class="pill">${esc(s.title)} · ${esc(s.status)}</span>`).join('')}</div></div>`).join(''):'<div class="empty">Start an issue and assign a writer.</div>'}
loadNewsletters=()=>renderNewsletterDesk({api,esc,date});
async function loadService(name){if(name==='living'){const legacy=$('#living-content');legacy.innerHTML='';legacy.hidden=true;await renderEventRegistrations({api,esc,date,openCommandCenter:async()=>{legacy.hidden=false;$('#event-signups-content').hidden=true;await renderLivingLoud({api,esc,money});legacy.insertAdjacentHTML('afterbegin','<button class="secondary event-home-back" type="button">← All events</button>');legacy.querySelector('.event-home-back').onclick=()=>loadService('living')}});return}const el=$(`#${name}-content`);el.innerHTML='<div class="service-state">Connecting…</div>';const r=await api('/api/insights');if(!r.configured)return el.innerHTML='<div class="service-state"><b>Connector not configured</b><p>Add Buffer in Settings.</p></div>';if(r.error)return el.innerHTML=`<div class="service-state"><b>Could not connect</b><p>${esc(r.error)}</p></div>`;const d=r.data,c=d.current||d;el.innerHTML=`<div class="cards">${metric('Posts',c.total_posts??c.post_count??0)}${metric('Engagements',c.total_engagements??0)}${metric('Engagement rate',`${c.engagement_rate??0}%`)}${metric('Cadence',c.posts_per_week??'—')}</div><article><h3>Top content</h3>${(c.posts||[]).slice(0,8).map(x=>`<div class="attention-row"><b>${esc((x.text||x.title||'Post').slice(0,100))}</b><span style="float:right">${x.engagements??''}</span></div>`).join('')||'<p class="muted">No post metrics returned.</p>'}</article>`}
$("#insights-content")?.closest("details")?.addEventListener("toggle",event=>{if(event.currentTarget.open&&!$("#insights-content").children.length)void loadService("insights");});
const loadBasicService=loadService;loadService=async name=>{if(name==='insights')return renderInsightsPage(api,esc);await loadBasicService(name);if(name==='living'){const content=$('#living-content');content.innerHTML=content.innerHTML.replace('Set HAVEN_URL and HAVEN_TOKEN on the server.','Add the Kaneo server URL and API token in Settings.')}};$$('[data-refresh]').forEach(b=>b.onclick=()=>loadService(b.dataset.refresh));
$$('[data-tabs="marketing"] [data-tab]').forEach(button=>button.onclick=async()=>{$$('[data-tabs="marketing"] [data-tab]').forEach(x=>x.classList.toggle('active',x===button));$$('#page-marketing [data-pane]').forEach(x=>x.classList.toggle('active',x.dataset.pane===button.dataset.tab));if(button.dataset.tab==='insights')await loadService('insights');else if(button.dataset.tab==='donations')await renderDonationLetters({api,esc,date});else if(button.dataset.tab==='print')await renderMarketingWorkspace({api,esc,date});else await loadMarketing()});
document.addEventListener('click',event=>{if(event.target.closest('#nav button,.workspace-tabs button'))scrollTo({top:0,behavior:'instant'})},true);
const financeCategories=['Administrative','Donations','In-kind Donations','Event / Vendor Costs','Event Revenue / Ticket Sales','Fundraising','Grants','Marketing & Advertising','Processing Fees','Program Expenses','Supplies & Equipment','Other'];
const schemas={transaction:{title:'Add transaction',fields:[['date','Date','date'],['description','Description','text'],['amount','Net amount deposited / spent','number'],['type','Type','select','Income|Expense'],['category','Category','category']]},marketing:{title:'Add marketing work',fields:[['title','Work item','text'],['owner','Owner','text'],['channel','Channel','text'],['status','Status','select','Planned|In progress|Done'],['due','Due date','date']]},newsletter:{title:'Start a newsletter issue',fields:[['title','Issue title','text'],['writer','Writer','text'],['status','Status','select','Outline|Drafting|Editing|Ready|Published'],['due','Due date','date']]}};
const feeRow=(fee={})=>`<div class="fee-entry"><input data-fee="provider" list="finance-provider-list" aria-label="Company or processor" placeholder="Choose or type a company" value="${esc(fee.provider||'')}"><select data-fee="type" aria-label="Fee type">${['Platform fee','Processing fee','Payout / transfer fee','Other fee'].map(x=>`<option ${fee.type===x?'selected':''}>${x}</option>`).join('')}</select><input data-fee="amount" aria-label="Fee amount" type="number" min="0" step="0.01" placeholder="0.00" value="${fee.amount||''}"><button type="button" class="icon-button" data-remove-fee aria-label="Remove fee">×</button></div>`;
function wireFeeEditor(form){const list=form.querySelector('#fee-list');form.querySelector('#add-fee').onclick=()=>list.insertAdjacentHTML('beforeend',feeRow());list.onclick=event=>{const button=event.target.closest('[data-remove-fee]');if(button)button.closest('.fee-entry').remove()}}
$$('[data-open]').forEach(b=>b.onclick=()=>openModal(b.dataset.open));
async function openModal(kind,item=null){
 const s=schemas[kind],form=$('#modal-form');$('#modal-title').textContent=item?`Edit ${kind}`:s.title;form.dataset.kind=kind;form.dataset.itemId=item?.id||'';
 const eventNames=[...new Set((state.events||[]).map(event=>event.title).concat((state.transactions||[]).map(transaction=>transaction.event)).filter(Boolean))].sort((a,b)=>a.localeCompare(b)),categoryNames=[...new Map(financeCategories.concat((state.transactions||[]).map(transaction=>transaction.category)).filter(Boolean).map(name=>[String(name).toLocaleLowerCase(),String(name)])).values()].sort((a,b)=>a.localeCompare(b));
 let programNames=[...new Set((state.transactions||[]).map(transaction=>transaction.program).filter(Boolean))];
 if(kind==='transaction')try{const [programs,budgets]=await Promise.all([api('/api/programs'),api('/api/budgets')]);programNames=[...new Set(programNames.concat((programs.items||[]).map(program=>program.name||program.title),(budgets.items||[]).map(budget=>budget.program)).filter(Boolean))].sort((a,b)=>a.localeCompare(b))}catch{}
 $('#modal-fields').innerHTML=s.fields.map(([n,l,t,opts])=>`<label>${l}${t==='select'?`<select name="${n}">${opts.split('|').map(x=>`<option>${x}</option>`).join('')}</select>`:t==='category'?` <span class="muted">Choose or type a new category</span><input name="${n}" list="finance-category-list" required><datalist id="finance-category-list">${categoryNames.map(name=>`<option value="${esc(name)}"></option>`).join('')}</datalist>`:`<input name="${n}" type="${t}" ${n==='amount'?'step="0.01" min="0"':''} required>`}</label>`).join('')+(kind==='transaction'?`<div class="field-grid"><label>Event <span class="muted">Optional</span><input name="event" list="finance-event-list" value="${esc(item?.event||'')}"><datalist id="finance-event-list">${eventNames.map(name=>`<option value="${esc(name)}"></option>`).join('')}</datalist></label><label>Program <span class="muted">Optional · the initiative this supports</span><input name="program" list="finance-program-list" value="${esc(item?.program||'')}"><datalist id="finance-program-list">${programNames.map(name=>`<option value="${esc(name)}"></option>`).join('')}</datalist></label></div><small class="muted">Use Event for a specific event. Use Program for ongoing work such as Citizen Civics Club, Rage Clean, or Community BBQs.</small><section id="contribution-fields"><div class="field-grid"><label>Contribution form<select name="contributionType"><option>Cash</option><option>Gift card</option><option>Donated goods</option><option>Donated service</option></select></label><label>Donor or business <span class="muted">Optional</span><input name="donor" placeholder="Target, Safeway, or donor name"></label></div><label id="in-kind-status-field">Gift status<select name="inKindStatus"><option>Available</option><option>Partially used</option><option>Used</option></select></label><small class="muted">For gift cards or donated goods, enter the fair value as the amount. It counts as in-kind support, not cash income.</small></section><datalist id="finance-provider-list">${['Eventbrite','Meta','PayPal','Square','Stripe','Substack','Bank transfer','Other'].map(name=>`<option value="${name}"></option>`).join('')}</datalist><section class="fee-editor"><div class="section-head"><div><b>Payment costs</b><small>Add every company charge tied to this payment.</small></div><button type="button" class="secondary" id="add-fee">Add fee</button></div><div id="fee-list">${transactionFees(item||{}).map(feeRow).join('')}</div></section><label>Receipt or acknowledgment <span class="muted">JPG, PNG, WebP, or PDF · 8 MB max</span><input name="receipt" type="file" accept="image/jpeg,image/png,image/webp,application/pdf"></label>${item?.receipt?`<small class="muted">Current file: ${esc(item.receipt.name)}</small>`:''}`:'');
 if(item)for(const [key,value] of Object.entries(item)){const field=form.elements[key];if(field&&field.type!=='file')field.value=value??''}if(kind==='transaction'){wireFeeEditor(form);const syncContribution=()=>{const income=form.elements.type.value==='Income',inKind=income&&form.elements.contributionType.value!=='Cash';$('#contribution-fields').hidden=!income;$('#in-kind-status-field').hidden=!inKind;$('.fee-editor').hidden=inKind};form.elements.type.addEventListener('change',syncContribution);form.elements.contributionType.addEventListener('change',syncContribution);syncContribution()}$('#modal').showModal()
}
$('[data-open="newsletter"]').onclick=()=>openNewsletterEditor(null,{api,esc,date,refresh:loadNewsletters});
$('#transactions-table').addEventListener('click',event=>{const button=event.target.closest('[data-edit-transaction]');if(button)openModal('transaction',state.transactions.find(x=>x.id===button.dataset.editTransaction))});
$('#export-transactions').onclick=()=>{const quote=value=>`"${String(value??'').replaceAll('"','""')}"`,headers=['Date','Description','Event','Program','Category','Type','Contribution form','Donor or business','Gift status','Amount or fair value','Fee providers','Fee details','Total fees','Gross amount','Receipt'],rows=(state.transactions||[]).map(item=>{const net=Number(item.amount||0),fees=transactionFees(item),total=feeTotal(item),cash=!item.contributionType||item.contributionType==='Cash';return[item.date,item.description,item.event||'',item.program||'',item.category,item.type,item.contributionType||'Cash',item.donor||'',item.inKindStatus||'',net.toFixed(2),[...new Set(fees.map(x=>x.provider))].join('; '),fees.map(x=>`${x.provider}: ${x.type} $${Number(x.amount).toFixed(2)}`).join('; '),total.toFixed(2),(net+(item.type==='Income'&&cash?total:0)).toFixed(2),item.receipt?.name||'']}),csv=[headers,...rows].map(row=>row.map(quote).join(',')).join('\r\n'),blob=new Blob(['\ufeff',csv],{type:'text/csv;charset=utf-8'}),link=document.createElement('a');link.href=URL.createObjectURL(blob);link.download=`rfd-transactions-${new Date().toISOString().slice(0,10)}.csv`;link.click();setTimeout(()=>URL.revokeObjectURL(link.href),1000)};
const fileData=file=>new Promise((resolve,reject)=>{const reader=new FileReader();reader.onload=()=>resolve(reader.result);reader.onerror=()=>reject(Error('Could not read receipt'));reader.readAsDataURL(file)});
$('#modal-form').addEventListener('submit',async e=>{e.preventDefault();if(e.submitter?.value==='cancel')return $('#modal').close();const kind=e.currentTarget.dataset.kind,itemId=e.currentTarget.dataset.itemId,formData=new FormData(e.currentTarget),receipt=formData.get('receipt');formData.delete('receipt');const data=Object.fromEntries(formData);if(kind==='transaction'){const inKind=data.type==='Income'&&data.contributionType!=='Cash';data.fees=inKind?[]:$$('.fee-entry').map(row=>({provider:row.querySelector('[data-fee="provider"]').value.trim(),type:row.querySelector('[data-fee="type"]').value,amount:Number(row.querySelector('[data-fee="amount"]').value||0)})).filter(x=>x.provider&&x.amount>0);if(data.type!=='Income'){data.contributionType='Cash';data.donor='';data.inKindStatus=''}else if(!inKind)data.inKindStatus=''}if(kind==='newsletter'&&!itemId)data.sections=[{id:crypto.randomUUID(),title:'Core story',notes:'',status:'Needs input'},{id:crypto.randomUUID(),title:'Calls to action & links',notes:'',status:'Needs input'},{id:crypto.randomUUID(),title:'Images & credits',notes:'',status:'Needs input'}];try{const base=`/api/${kind==='transaction'?'transactions':kind==='newsletter'?'newsletters':'marketing'}`,saved=await api(itemId?`${base}/${itemId}`:base,{method:itemId?'PUT':'POST',body:JSON.stringify(data)});if(kind==='transaction'&&receipt?.size){if(receipt.size>8_000_000)throw Error('Receipt must be 8 MB or smaller');await api(`/api/transactions/${saved.id}/receipt`,{method:'POST',body:JSON.stringify({name:receipt.name,mime:receipt.type,data:await fileData(receipt)})})}$('#modal').close();await openPage(kind==='transaction'?'transactions':kind)}catch(x){$('#modal-error').textContent=x.message}});
const firstIntegration=$('#settings-form .integration');firstIntegration.insertAdjacentHTML('beforebegin','<div class="integration"><h3>Board sign-in · Keycloak</h3><p>Keeps this RFD login screen and verifies credentials against Keycloak. Enable Direct Access Grants for this client.</p><label class="check-label"><input name="keycloakEnabled" type="checkbox"> Use Keycloak for board sign-in</label><div class="field-grid"><label>Keycloak URL<input name="keycloakUrl" placeholder="https://auth.example.org"></label><label>Realm<input name="keycloakRealm"></label></div><div class="field-grid"><label>Client ID<input name="keycloakClientId" value="rfd-board-hub"></label><label>Client secret (optional)<input name="keycloakClientSecret" type="password" placeholder="For confidential clients"></label></div><small class="muted">Test in a private browser before signing out. AUTH_BYPASS=true is the recovery path.</small></div>');
firstIntegration.insertAdjacentHTML('beforebegin','<div class="integration"><h3>Square donation links</h3><p>Shown after someone signs up and chooses to donate.</p><label>One-time donation URL<input name="squareOneTimeUrl" type="url" placeholder="https://square.link/..."></label><label>Recurring donation URL<input name="squareRecurringUrl" type="url" placeholder="https://square.link/..."></label></div>');
$$('#settings-form input[type="password"]').forEach(input=>{input.autocomplete='new-password';input.setAttribute('data-1p-ignore','true');input.setAttribute('data-lpignore','true')});
$('#settings').onclick=async()=>{const {integrations:i}=await api('/api/integrations'),f=$('#settings-form').elements;f.keycloakEnabled.checked=Boolean(i.keycloak?.enabled);f.keycloakUrl.value=i.keycloak?.url||'';f.keycloakRealm.value=i.keycloak?.realm||'';f.keycloakClientId.value=i.keycloak?.clientId||'rfd-board-hub';f.keycloakClientSecret.value=i.keycloak?.clientSecret||'';f.umamiUrl.value=i.umami?.url||'';f.umamiWebsiteId.value=i.umami?.websiteId||'';f.umamiApiKey.value='';f.umamiApiKey.placeholder=i.umami?.apiKey?'Configured. Leave blank to keep it.':'Enter an Umami API key';f.nootionUrl.value=i.nootion?.url||'';f.nootionApiKey.value='';f.nootionApiKey.placeholder=i.nootion?.apiKey?'Configured. Leave blank to keep it.':'Enter a read-only token';f.nootionPageIds.value=i.nootion?.pageIds||'';f.notionUrl.value=i.donations?.notionUrl||'';f.squareOneTimeUrl.value=i.donations?.oneTimeUrl||'';f.squareRecurringUrl.value=i.donations?.recurringUrl||'';f.kaneoUrl.value=i.kaneo?.url||'';f.kaneoToken.value=i.kaneo?.token||'';f.kaneoProject.value=i.kaneo?.project||'';f.eventbriteEventId.value=i.eventbrite.eventId||'';f.eventbriteToken.value=i.eventbrite.token||'';f.bufferToken.value=i.buffer.token||'';f.facebookChannel.value=i.buffer.facebookChannel||'';f.instagramChannel.value=i.buffer.instagramChannel||'';f.resendApiKey.value=i.resend?.apiKey||'';f.resendFrom.value=i.resend?.from||'';$('#settings-modal').showModal()};
$('#settings-form').addEventListener('submit',async event=>{event.preventDefault();event.stopImmediatePropagation();if(event.submitter?.value==='cancel')return $('#settings-modal').close();const button=$('#settings-save'),f=event.currentTarget.elements,payload={integrations:{keycloak:{enabled:f.keycloakEnabled.checked,url:f.keycloakUrl.value,realm:f.keycloakRealm.value,clientId:f.keycloakClientId.value,clientSecret:f.keycloakClientSecret.value},umami:{url:f.umamiUrl.value,websiteId:f.umamiWebsiteId.value,apiKey:f.umamiApiKey.value},nootion:{url:f.nootionUrl.value,apiKey:f.nootionApiKey.value,pageIds:f.nootionPageIds.value},donations:{notionUrl:f.notionUrl.value,oneTimeUrl:f.squareOneTimeUrl.value,recurringUrl:f.squareRecurringUrl.value},kaneo:{url:f.kaneoUrl.value,token:f.kaneoToken.value,project:f.kaneoProject.value},eventbrite:{eventId:f.eventbriteEventId.value,token:f.eventbriteToken.value},buffer:{token:f.bufferToken.value,facebookChannel:f.facebookChannel.value,instagramChannel:f.instagramChannel.value},resend:{apiKey:f.resendApiKey.value,from:f.resendFrom.value}}};button.disabled=true;button.textContent='Saving…';$('#settings-error').textContent='';try{await api('/api/integrations',{method:'PUT',body:JSON.stringify(payload)});$('#settings-modal').close();if($('#page-marketing').classList.contains('active'))await loadMarketingPerformance();else await loadHome()}catch(x){$('#settings-error').textContent=x.message}finally{button.disabled=false;button.textContent='Save integrations'}},true);
function suppressCredentialPrompts(root=document){root.querySelectorAll('form:not(#login-form)').forEach(form=>{form.autocomplete='off';form.setAttribute('data-1p-ignore','true');form.querySelectorAll('input,textarea,select').forEach(field=>{field.autocomplete='off';field.setAttribute('data-1p-ignore','true');field.setAttribute('data-lpignore','true');field.setAttribute('data-form-type','other')})})}suppressCredentialPrompts();new MutationObserver(records=>records.forEach(record=>record.addedNodes.forEach(node=>{if(node.nodeType===1)suppressCredentialPrompts(node.matches?.('form')?node.parentElement:node)}))).observe(document.body,{childList:true,subtree:true});
function esc(v){return String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))}boot().catch(console.error);
