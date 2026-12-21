'use strict';
const h=React.createElement;
const labels={yes:'Oui',no:'Non',unknown:'Je ne sais pas',next:'Suite',confirm:'Confirmer',reject:'Corriger',pause:'Simuler l’appel / suspendre',resume:'Reprendre sans guidage professionnel'};
async function request(path,method='GET',body){
 const res=await fetch('/api'+path,{method,cache:'no-store',headers:body?{'Content-Type':'application/json'}:{},body:body?JSON.stringify(body):undefined});
 if(!res.ok) throw Error('HTTP '+res.status);return res.status===204?null:res.json();
}
class App extends React.Component{
 constructor(p){super(p);this.state={token:null,view:null,health:null,text:'',busy:true,error:'',history:[]};this.inflight=false;this.starting=false;this.generation=0;}
 async componentDidMount(){try{const health=await request('/health');this.setState({health});await this.start();}catch(e){this.setState({busy:false,error:'Connexion indisponible. Rechargez la page.'});}}
 async start(){if(this.inflight)return;this.inflight=true;this.starting=true;this.setState({busy:true,error:''});try{if(this.state.token)await request('/sessions/'+this.state.token,'DELETE');const v=await request('/sessions','POST');this.setState({token:v.session_id,view:v,history:[],text:''});}catch(e){this.setState({error:'Impossible de démarrer une session.'});}finally{this.inflight=false;this.starting=false;this.setState({busy:false});}}
 async send(action,text=''){
  if(this.starting||(this.inflight&&action!=='pause')||!this.state.token||this.state.view?.paused&&action==='pause')return;
  const generation=++this.generation;this.inflight=true;const {token,view}=this.state;
  const active=()=>this.generation===generation;
  this.setState({busy:true,error:'',...(action==='pause'?{view:{...view,record:null,options:[],paused:true}}:{})});
  try{
   let next;
   try{next=await request('/sessions/'+token+'/turn','POST',{revision:view.revision,action,text});}
   catch(e){
    if(action!=='pause'||e.message!=='HTTP 409'||!active())throw e;
    const current=await request('/sessions/'+token);
    if(!active())return;
    next=current.paused?current:await request('/sessions/'+token+'/turn','POST',{revision:current.revision,action:'pause',text:''});
   }
   if(active())this.setState(s=>({view:next,text:'',history:[...s.history,{user:action==='message'?text:labels[action],reply:[next.notice,next.record?`Fiche : ${next.record.node_id}`:''].filter(Boolean).join(' ')}].slice(-8)}));
  }catch(e){if(!active())return;
   if(e.message==='HTTP 409'&&action!=='pause'){try{const current=await request('/sessions/'+token);if(active())this.setState({view:current,error:'Session synchronisée. Vérifiez l’état avant de répondre.'});}catch(_){if(active())this.setState({error:'Session indisponible. Démarrez une nouvelle simulation.'});}}
   else this.setState({view:{...view,record:null,options:[],paused:true},error:'Le serveur est indisponible. Aucun geste supplémentaire ne peut être proposé. Contactez les secours.'});
  }finally{if(active()){this.inflight=false;this.setState({busy:false});}}
 }
 render(){const {view:v,busy,error,health,text,history}=this.state;const canText=v&&!v.paused&&!v.pending&&(v.node==='intake'||v.record?.kind==='question');const options=v?.options||[];return h('main',null,
 h('header',null,h('div',{className:'eyebrow'},'ÉQUIPE 18  /  SPRINT 1'),h('h1',null,'Secours IA'),h('p',{className:'subtitle'},'Assistant préhospitalier · prototype textuel')),
 h('section',{className:'warning',role:'note'},h('strong',null,'Simulation uniquement'),h('p',null,'Ne pas utiliser pour une urgence réelle. Les fiches françaises sont des brouillons à valider. En cas d’urgence réelle, contactez les secours. Ne saisissez aucune donnée personnelle.'),health?.classifier==='groq'&&h('p',null,'Mode Groq : votre texte fictif est envoyé à une API externe.')), 
 h('section',{className:'emergency'},h('h2',null,'Accès aux secours'),h('p',null,'Numéros du sujet, à vérifier avant déploiement :'),h('div',{className:'numbers'},h('span',null,'141 · SAMU'),h('span',null,'15 · Protection civile'),h('span',null,'112 · Mobile')),h('button',{className:'danger',disabled:this.starting||!v||v.paused,onClick:()=>this.send('pause')},'Simuler l’appel / suspendre'),h('small',null,'Aucun appel réel n’est lancé par ce prototype.')),
 h('section',{className:'panel','aria-label':'Conversation'},h('div',{className:'panel-head'},h('h2',null,'Session de simulation'),h('button',{className:'secondary',disabled:busy,onClick:()=>this.start()},'Nouvelle session')),
 health&&h('p',{className:'meta'},`Moteur : ${health.graph} · modèle : ${health.classifier} · fiches : ${health.repository}`),
 v?.node==='intake'&&!v.paused&&h('p',{className:'example'},'Exemple fictif : « Un adulte saigne abondamment du bras ».'),
 h('div',{className:'current','aria-live':'polite'},busy&&h('p',{className:'meta'},'Traitement…'),error?h('p',{role:'alert',className:'error'},error):h('div',null,v?.notice&&h('p',null,v.notice),v?.pending&&h('p',null,'Interprétation proposée : ',h('strong',null,labels[v.pending])),v?.record&&h('div',null,h('div',{className:'eyebrow'},v.record.kind==='instruction'?'CONSIGNE DE SIMULATION':v.record.kind==='question'?'QUESTION':'ORIENTATION'),h('p',{className:'instruction'},v.record.text),h('small',null,`${v.record.node_id} · ${v.record.version} · brouillon`)))),
 h('div',{className:'actions'},options.filter(x=>x!=='pause').map(x=>h('button',{key:x,disabled:busy||(!!error&&x!=='resume'),className:x==='resume'?'primary':'secondary',onClick:()=>this.send(x)},labels[x]))),
 canText&&h('form',{onSubmit:e=>{e.preventDefault();if(text.trim())this.send('message',text.trim());}},h('label',{htmlFor:'message'},'Message'),h('div',{className:'input-row'},h('input',{id:'message',placeholder:'Décrivez la situation fictive…',value:text,maxLength:500,disabled:busy,onChange:e=>this.setState({text:e.target.value})}),h('button',{className:'primary',type:'submit',disabled:busy||!text.trim()},'Envoyer'))),
 !v?.paused&&history.length>0&&h('details',null,h('summary',null,'Historique récent'),history.map((x,i)=>h('div',{className:'history',key:i},h('strong',null,x.user),h('p',null,x.reply))))),
 h('footer',null,'Prototype académique · Données de session temporaires · Pas de voix, GPS ni persistance au Sprint 1'));}
}
const root=document.getElementById('root');if(ReactDOM.createRoot)ReactDOM.createRoot(root).render(h(App));else ReactDOM.render(h(App),root);
if('serviceWorker' in navigator)navigator.serviceWorker.register('/sw.js').catch(()=>{});
