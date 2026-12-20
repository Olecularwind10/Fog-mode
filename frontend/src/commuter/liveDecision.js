// Browser implementation of the core decision model. Keep in sync with
// core/decision_engine.py; parity tests exercise the numerical and state outputs.
const clamp=(n,lo,hi)=>Math.max(lo,Math.min(hi,n));
const round=(n,d=2)=>Number(n.toFixed(d));

function normalTail(x) {
  const t=1/(1+0.2316419*Math.abs(x));
  const tail=0.3989422804014327*Math.exp(-x*x/2)*t*(0.319381530+t*(-0.356563782+t*(1.781477937+t*(-1.821255978+t*1.330274429))));
  return x>=0?tail:1-tail;
}

function velocity(points) {
  const p=points.slice(-3), n=p.length;
  if(n<2||p[n-1][0]-p[0][0]<5)return 0;
  if(n===3) {
    const a=p[1][1]-p[0][1], b=p[2][1]-p[1][1];
    if(a*b<0&&Math.min(Math.abs(a),Math.abs(b))>=3)return 0;
  }
  const mt=p.reduce((s,v)=>s+v[0],0)/n, md=p.reduce((s,v)=>s+v[1],0)/n;
  const den=p.reduce((s,v)=>s+(v[0]-mt)**2,0);
  return den<=1e-6?0:round(clamp(p.reduce((s,v)=>s+(v[0]-mt)*(v[1]-md),0)/den,-.15,.25),4);
}

export function evaluateLivePoll({now_min,sched_arr_1_min,sched_dep_2_min,mu_buf_min,
  sigma_buf_min,sigma_delay_min=6,delay_min=null,stale_min=null,is_confirmed_ping=true,
  sensitivity='balanced',prev_state={}}) {
  const s={alert_state:'WATCHING',exit_streak:0,last_alert_time_min:null,last_alert_p_miss:null,
    last_confirmed_time_min:null,last_confirmed_delay_min:0,recent_pings:[],stale_alert_sent:false,
    poll_count:0,...prev_state};
  s.recent_pings=s.recent_pings.map(p=>[...p]);
  const previous=s.alert_state;
  s.poll_count++;
  let delay=delay_min??s.last_confirmed_delay_min;
  if(is_confirmed_ping&&delay_min!==null) {
    s.last_confirmed_delay_min=delay; s.last_confirmed_time_min=now_min;
    s.recent_pings=[...s.recent_pings,[now_min,delay]].slice(-3);
  }
  const stale=Math.max(0,stale_min??(is_confirmed_ping&&delay_min!==null?0:
    s.last_confirmed_time_min===null?0:now_min-s.last_confirmed_time_min));
  if(stale<5&&is_confirmed_ping)s.stale_alert_sent=false;
  const horizon=clamp(sched_arr_1_min+delay-now_min,0,45);
  const vd=velocity(s.recent_pings);
  const drift=s.recent_pings.length>=2&&horizon>2?clamp(vd*horizon*.45,-10,25):0;
  const margin=sched_dep_2_min-(sched_arr_1_min+delay+drift)-mu_buf_min;
  const sigma=round(Math.sqrt(Math.max(.5,sigma_delay_min)**2+Math.max(.5,sigma_buf_min)**2+
    1.25**2*Math.max(0,stale-3)));
  const p=round(clamp(normalTail(margin/Math.max(.5,sigma)),0,1),4);
  const cautious=sensitivity==='cautious';
  const at=cautious?.30:.35, atExit=cautious?.16:.20;
  const critical=cautious?.63:.70, criticalExit=cautious?.45:.50;
  const toDep=sched_dep_2_min-now_min;
  const missed=(now_min>=sched_dep_2_min-1&&sched_arr_1_min+delay+drift+mu_buf_min>sched_dep_2_min)||
    (toDep<=5&&margin<=-2)||(margin<=-8&&toDep<=20&&is_confirmed_ping);
  let state=previous, escalated=false, recovered=false;
  if(previous==='MISSED'||missed) {state='MISSED';s.exit_streak=0}
  else if(previous==='WATCHING') {
    state=p>=critical?'CRITICAL':p>=at?'AT_RISK':'WATCHING';
    escalated=state!==previous; s.exit_streak=0;
  } else if(previous==='AT_RISK') {
    if(p>=critical) {state='CRITICAL';escalated=true;s.exit_streak=0}
    else if(p<=atExit) {
      if(++s.exit_streak>=2) {state='WATCHING';s.exit_streak=0;recovered=true}
    } else s.exit_streak=0;
  } else if(previous==='CRITICAL') {
    if(p<=criticalExit) {
      if(++s.exit_streak>=2) {state=p<=atExit?'WATCHING':'AT_RISK';s.exit_streak=0;recovered=state==='WATCHING'}
    } else s.exit_streak=0;
  }
  if(escalated||recovered||(state==='MISSED'&&previous!=='MISSED')) {
    s.last_alert_time_min=now_min;s.last_alert_p_miss=p;s.last_alert_state=recovered?'WATCHING':state;
  }
  s.alert_state=state;
  s.feed_stale=state!=='MISSED'&&stale>=15&&toDep<=90;
  if(s.feed_stale)s.stale_alert_sent=true;
  const next=state==='MISSED'?null:
    (state==='AT_RISK'||state==='CRITICAL'||sched_arr_1_min+delay-now_min<=30)?2:
    sched_arr_1_min+delay-now_min<=90?6:20;
  return {p_miss:p,margin_min:round(margin),sigma_eff:sigma,stale_min:round(stale,1),
    alert_state:state,feed_stale:s.feed_stale,next_poll_min:next,velocity_v_d:vd,
    projected_drift_min:round(drift),state:s};
}

export function estimatedBuffer(from,to,profile,familiar) {
  profile=({solo:'light',heavy_luggage:'luggage'})[profile]??profile;
  const [pace,offset,sigma]=({light:[1,0,1.2],luggage:[1.25,1.5,2],
    senior:[1.4,2,2.5],lift_only:[1.3,2,2.2]})[profile]??[1,0,1.2];
  const a=String(from??'').trim().toUpperCase(), b=String(to??'').trim().toUpperCase();
  const pa=Number.parseInt(a), pb=Number.parseInt(b);
  const raw=a&&a===b?2:Number.isFinite(pa)&&Number.isFinite(pb)&&Math.abs(pa-pb)<=2?5.5:9.5;
  const walk=raw*pace*1.1*1.15;
  return {mu_buf_min:round(walk+offset+(familiar?0:2.5)),
    sigma_buf_min:round(Math.sqrt((sigma*1.15)**2+(.12*walk)**2+(familiar?0:.8)**2))};
}
