import { timingSafeEqual, createHash, randomBytes } from 'node:crypto';

export function createSignupTicketWorker({db,save,settings,fetchImpl=fetch,warn=console.warn}){
  let running;
  function run(){
    if(running)return running;
    running=drain().finally(()=>{running=undefined;});
    return running;
  }
  async function drain(){
    const {url,token,projectId,assigneeId,column='to-do'}=settings();
    if(!url||!token||!projectId||!assigneeId)return;
    const endpoint=new URL(url);
    if(!['https:','http:'].includes(endpoint.protocol)||endpoint.username||endpoint.password||endpoint.search||endpoint.hash)throw Error('Invalid Kaneo URL for signup tickets');
    endpoint.pathname=endpoint.pathname.replace(/\/$/,'').replace(/\/api$/,'')+'/api/task/'+encodeURIComponent(projectId);
    for(const item of db.signups.slice().reverse()){
      const job=item.substackTicket;
      if(!job||job.taskId||!item.updates||!item.consent)continue;
      try{
        const creationId=createHash('sha256').update('rfd-substack-signup:'+item.id).digest('hex').slice(0,32);
        const name=[item.firstName,item.lastName].join(' ').replace(/\s+/g,' ').trim();
        const response=await fetchImpl(endpoint,{
          method:'POST',redirect:'error',signal:AbortSignal.timeout(10000),
          headers:{Authorization:'Bearer '+token,'Content-Type':'application/json'},
          body:JSON.stringify({title:('Add to Substack — '+name).slice(0,200),
            description:'Newsletter email: '+item.email+'\nOpted into RFD email updates via the website on '+job.queuedAt.slice(0,10)+'.',
            status:column,priority:'no-priority',userId:assigneeId,creationId}),
        });
        if(!response.ok){warn('Signup ticket pending: Kaneo HTTP '+response.status);break;}
        const task=await response.json();
        if(typeof task?.id!=='string'||!task.id)throw Error('Unverified Kaneo response');
        job.taskId=task.id;
        await save();
      }catch{warn('Signup ticket could not be verified or saved. Check Kaneo.');break;}
    }
  }
  return run;
}

export function createWebsiteIntake({db,save,audit,sendWelcome=async()=>{},queueSignupTickets=false,kickSignupTickets=()=>{},token=process.env.WEBSITE_SIGNUP_TOKEN,allowedOrigins=process.env.WEBSITE_SIGNUP_ORIGINS||'https://ragefordemocracy.com,https://www.ragefordemocracy.com'}) {
  let queue=Promise.resolve();
  const origins=new Set(String(allowedOrigins).split(',').map(x=>x.trim()).filter(Boolean));
  return async function websiteIntake(req,res) {
    const origin=String(req.headers.origin||''),cors=origin&&origins.has(origin)?{'Access-Control-Allow-Origin':origin,'Access-Control-Allow-Headers':'Authorization, Content-Type','Access-Control-Allow-Methods':'POST, OPTIONS','Vary':'Origin'}:{};
    const reply=(code,data)=>{res.writeHead(code,{'Content-Type':'application/json','Cache-Control':'no-store',...cors});res.end(data===undefined?'':JSON.stringify(data));};
    if(origin&&!origins.has(origin))return reply(403,{error:'Origin not allowed'});
    if(req.method==='OPTIONS')return reply(204);
    if(req.method!=='POST')return reply(405,{error:'Method not allowed'});
    if(!token||token.length<32)return reply(503,{error:'Website signup is not configured'});
    const supplied=String(req.headers.authorization||'').replace(/^Bearer /,'');
    const digest=x=>createHash('sha256').update(x).digest();
    if(!timingSafeEqual(digest(supplied),digest(token)))return reply(401,{error:'Unauthorized'});
    let raw='';
    let b;
    try{
      for await(const chunk of req){raw+=chunk;if(Buffer.byteLength(raw)>12000)return reply(413,{error:'Request too large'});}
      b=JSON.parse(raw);
    }catch{return reply(400,{error:'Invalid JSON request.'});}
    try{
      const str=(v,n)=>typeof v==='string'?v.trim().slice(0,n):'';
      const firstName=str(b.firstName,100),lastName=str(b.lastName,100),email=str(b.email,200).toLowerCase(),phone=str(b.phone,30),postalCode=str(b.postalCode,10);
      if(!firstName||!lastName||!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)||b.consent!==true||!(b.volunteer===true||b.updates===true))return reply(400,{error:'Name, email, consent, and at least one interest are required.'});
      if(phone&&(!/^[0-9()+.\-\s]+$/.test(phone)||phone.replace(/\D/g,'').length<10||phone.replace(/\D/g,'').length>15))return reply(400,{error:'Enter a valid phone number.'});
      if(postalCode&&!/^\d{5}(-\d{4})?$/.test(postalCode))return reply(400,{error:'Enter a valid ZIP code.'});
      const interests=[b.volunteer===true?'Volunteering':'',b.updates===true?'Email updates':'',str(b.interests,500)].filter(Boolean).join('; ');
      const operation=queue.then(async()=>{
        const existing=db.signups.find(x=>String(x.email||'').toLowerCase()===email);
        const consentAt=new Date().toISOString();
        const donate=b.donate===true,donationType=donate&&b.donationType==='recurring'?'Recurring':'One-time';
        const fields={firstName,lastName,email,phone,postalCode,interests,volunteer:b.volunteer===true,updates:b.updates===true,consent:b.updates===true,contactConsent:true,consentAt,source:'website',capturedBy:'RFD website',donate,donationType};
        let old;
        if(existing){old={...existing};Object.assign(existing,fields);}
        else db.signups.unshift({...fields,id:randomBytes(8).toString('hex'),createdAt:consentAt,
          ...(queueSignupTickets&&fields.updates?{substackTicket:{queuedAt:consentAt}}:{})});
        try{audit({name:'RFD website'},existing?'website signup updated':'website signup added',`${firstName} ${lastName}`);await save();}catch(error){if(existing)Object.assign(existing,old);else db.signups.shift();throw error;}
        return !existing;
      });
      queue=operation.catch(()=>{});const created=await operation;
      if(created&&queueSignupTickets&&b.updates===true)kickSignupTickets();
      let emailWarning='';
      if(created){try{await sendWelcome(db.signups.find(x=>String(x.email||'').toLowerCase()===email));}catch(error){emailWarning=error.message||'Welcome email could not be sent.';}}
      return reply(created?201:200,{ok:true,created,emailWarning,donations:b.donate===true?db.integrations?.donations||{}:{}});
    }catch(error){console.error('Website signup failed',error);return reply(500,{error:'Unable to save signup. Please try again.'});}
  };
}
